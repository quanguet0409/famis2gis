"""Cadastral topology checking and auto-repair engine for Famis2GIS."""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

from shapely import STRtree, get_num_coordinates, make_valid, remove_repeated_points
from shapely.errors import GEOSException
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon
from shapely.ops import nearest_points, unary_union
from shapely.validation import explain_validity


def _safe_int(val: Any, default: int = 0) -> int:
    if val is None or val == "":
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _round_pt(coord: tuple[float, ...], decimals: int = 4) -> tuple[float, float]:
    return (round(float(coord[0]), decimals), round(float(coord[1]), decimals))


def _canonical_line_key(line: LineString, decimals: int = 4) -> tuple[tuple[float, float], ...]:
    pts = [_round_pt(c, decimals) for c in line.coords]
    rev = list(reversed(pts))
    return tuple(pts if pts <= rev else rev)


def _flatten_lines(lines: list[Any]) -> list[LineString]:
    out: list[LineString] = []
    for geom in lines:
        if geom is None or geom.is_empty:
            continue
        if isinstance(geom, LineString):
            if len(geom.coords) >= 2 and geom.length > 1e-7:
                out.append(geom)
        elif isinstance(geom, MultiLineString):
            for sub in geom.geoms:
                if len(sub.coords) >= 2 and sub.length > 1e-7:
                    out.append(sub)
    return out


def _extract_noded_lines(geom: Any) -> list[LineString]:
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, LineString):
        return [geom] if len(geom.coords) >= 2 and geom.length > 1e-7 else []
    if hasattr(geom, "geoms"):
        result: list[LineString] = []
        for sub in geom.geoms:
            result.extend(_extract_noded_lines(sub))
        return result
    return []


def _build_endpoint_map(segments: list[LineString], decimals: int = 4) -> dict[tuple[float, float], list[tuple[int, int]]]:
    ep_map: dict[tuple[float, float], list[tuple[int, int]]] = {}
    for idx, seg in enumerate(segments):
        coords = list(seg.coords)
        if len(coords) < 2:
            continue
        c0 = _round_pt(coords[0], decimals)
        c1 = _round_pt(coords[-1], decimals)
        if c0 == c1:
            continue
        ep_map.setdefault(c0, []).append((idx, 0))
        ep_map.setdefault(c1, []).append((idx, -1))
    return ep_map


def _ray_segment_intersection(
    p_end: tuple[float, float],
    p_prev: tuple[float, float],
    target_seg: LineString,
    max_dist: float,
) -> tuple[float, tuple[float, float]] | None:
    """Extend ray from p_prev -> p_end up to max_dist and return intersection with target_seg if any."""
    dx = p_end[0] - p_prev[0]
    dy = p_end[1] - p_prev[1]
    seg_len = math.hypot(dx, dy)
    if seg_len <= 1e-9:
        return None
    ux, uy = dx / seg_len, dy / seg_len
    ray = LineString([p_end, (p_end[0] + ux * max_dist, p_end[1] + uy * max_dist)])
    if not ray.intersects(target_seg):
        return None
    inter = ray.intersection(target_seg)
    if inter.is_empty:
        return None
    end_pt = Point(p_end)
    if inter.geom_type == "Point":
        dist = end_pt.distance(inter)
        if 1e-6 < dist <= max_dist:
            return dist, (float(inter.x), float(inter.y))
    elif hasattr(inter, "geoms"):
        best_d = max_dist + 1.0
        best_c: tuple[float, float] | None = None
        for sub in inter.geoms:
            if sub.geom_type == "Point":
                d = end_pt.distance(sub)
                if 1e-6 < d <= max_dist and d < best_d:
                    best_d = d
                    best_c = (float(sub.x), float(sub.y))
        if best_c is not None:
            return best_d, best_c
    return None


def _find_snap_target(
    pt: Point,
    prev_coord: tuple[float, float],
    seg_idx: int,
    other_end_key: tuple[float, float],
    segments: list[LineString],
    tree: STRtree,
    snap_tolerance: float,
) -> tuple[float, tuple[float, float], bool] | None:
    """Find best snap target: returns (dist, coord, is_ray_hit) or None."""
    search_box = pt.buffer(snap_tolerance)
    cand_indices = tree.query(search_box)
    best_ray_dist = snap_tolerance + 1.0
    best_ray_coord: tuple[float, float] | None = None
    best_dist = snap_tolerance + 1.0
    best_coord: tuple[float, float] | None = None
    other_end_pt = Point(other_end_key)
    p_end = (float(pt.x), float(pt.y))

    for cand_idx in cand_indices:
        c_idx = int(cand_idx)
        if c_idx == seg_idx:
            continue
        target_seg = segments[c_idx]
        t_coords = list(target_seg.coords)
        t_c0 = _round_pt(t_coords[0])
        t_c1 = _round_pt(t_coords[-1])
        shares_other_end = other_end_key in (t_c0, t_c1)

        # Check if already connected to target_seg
        if pt.distance(target_seg) <= 1e-6:
            return None

        ray_hit = _ray_segment_intersection(p_end, prev_coord, target_seg, snap_tolerance)
        if ray_hit is not None:
            r_dist, r_coord = ray_hit
            if not (shares_other_end and Point(r_coord).distance(other_end_pt) <= 1e-4):
                if r_dist < best_ray_dist:
                    best_ray_dist = r_dist
                    best_ray_coord = r_coord

        _, proj_pt = nearest_points(pt, target_seg)
        dist = pt.distance(proj_pt)
        if dist <= 1e-6 or dist > snap_tolerance:
            continue
        if shares_other_end and proj_pt.distance(other_end_pt) <= 1e-4:
            continue

        # Prefer snapping to an existing vertex if nearly as close as projection
        chosen_coord = (float(proj_pt.x), float(proj_pt.y))
        chosen_dist = dist
        for vx, vy in ((t_coords[0][0], t_coords[0][1]), (t_coords[-1][0], t_coords[-1][1])):
            v_pt = Point(vx, vy)
            if shares_other_end and v_pt.distance(other_end_pt) <= 1e-4:
                continue
            v_dist = pt.distance(v_pt)
            if v_dist <= snap_tolerance and v_dist <= dist * 1.25 + 1e-4:
                chosen_coord = (float(vx), float(vy))
                chosen_dist = v_dist
                break

        if chosen_dist < best_dist:
            best_dist = chosen_dist
            best_coord = chosen_coord

    if best_ray_coord is not None:
        return best_ray_dist, best_ray_coord, True
    if best_coord is not None:
        return best_dist, best_coord, False
    return None


def check_line_topology(
    lines: list[LineString],
    snap_tolerance: float = 0.5,
    overshoot_tolerance: float = 0.5,
    min_segment_len: float = 0.05,
) -> dict[str, Any]:
    """Check line topology for duplicates, micro-segments, overshoots, undershoots, and open dangles."""
    flat_lines = _flatten_lines(lines)
    if not flat_lines:
        return {"issues": [], "summary": {}}

    issues: list[dict[str, Any]] = []
    seen_keys: set[tuple[tuple[float, float], ...]] = set()
    unique_lines: list[LineString] = []

    for line in flat_lines:
        key = _canonical_line_key(line)
        if key in seen_keys:
            issues.append(
                {
                    "geometry": line,
                    "geom_type": "line",
                    "loai_loi": "DUPLICATE_LINE",
                    "muc_do": "CANH_BAO",
                    "so_to": 0,
                    "so_thua": "",
                    "gia_tri": round(line.length, 3),
                    "mo_ta": f"Đoạn ranh trùng lặp (dài {line.length:.2f} m)",
                }
            )
        else:
            seen_keys.add(key)
            unique_lines.append(line)

        coords = list(line.coords)
        for idx in range(len(coords) - 1):
            seg_len = math.hypot(coords[idx + 1][0] - coords[idx][0], coords[idx + 1][1] - coords[idx][1])
            if 0.0 < seg_len < min_segment_len:
                mid = Point(
                    (coords[idx][0] + coords[idx + 1][0]) * 0.5,
                    (coords[idx][1] + coords[idx + 1][1]) * 0.5,
                )
                issues.append(
                    {
                        "geometry": mid,
                        "geom_type": "point",
                        "loai_loi": "MICRO_SEGMENT",
                        "muc_do": "THONG_TIN",
                        "so_to": 0,
                        "so_thua": "",
                        "gia_tri": round(seg_len, 4),
                        "mo_ta": f"Đoạn thẳng siêu ngắn ({seg_len:.4f} m < {min_segment_len} m)",
                    }
                )

    noded = unary_union(unique_lines)
    segments = _extract_noded_lines(noded)
    if not segments:
        summary = dict(Counter(item["loai_loi"] for item in issues))
        return {"issues": issues, "summary": summary}

    ep_map = _build_endpoint_map(segments)
    tree = STRtree(segments)

    for seg_idx, seg in enumerate(segments):
        coords = list(seg.coords)
        c0 = _round_pt(coords[0])
        c1 = _round_pt(coords[-1])
        if c0 == c1:
            continue

        deg0 = len(ep_map.get(c0, []))
        deg1 = len(ep_map.get(c1, []))

        for end_pos, prev_pos, end_key, other_key, end_deg, other_deg in (
            (0, 1, c0, c1, deg0, deg1),
            (-1, -2, c1, c0, deg1, deg0),
        ):
            if end_deg != 1:
                continue
            end_pt = Point(coords[end_pos][0], coords[end_pos][1])
            prev_coord = (float(coords[prev_pos][0]), float(coords[prev_pos][1]))

            if other_deg >= 3 and seg.length <= overshoot_tolerance:
                issues.append(
                    {
                        "geometry": seg,
                        "geom_type": "line",
                        "loai_loi": "DANGLE_OVERSHOOT",
                        "muc_do": "CANH_BAO",
                        "so_to": 0,
                        "so_thua": "",
                        "gia_tri": round(seg.length, 3),
                        "mo_ta": f"Đoạn râu thò thừa dài {seg.length:.3f} m tại nút giao",
                    }
                )
                continue

            snap_hit = _find_snap_target(end_pt, prev_coord, seg_idx, other_key, segments, tree, snap_tolerance)
            if snap_hit is not None:
                dist, _, _ = snap_hit
                issues.append(
                    {
                        "geometry": end_pt,
                        "geom_type": "point",
                        "loai_loi": "DANGLE_UNDERSHOOT",
                        "muc_do": "LOI",
                        "so_to": 0,
                        "so_thua": "",
                        "gia_tri": round(dist, 4),
                        "mo_ta": f"Đầu ranh hở cách đường gần nhất {dist:.3f} m (<= {snap_tolerance} m)",
                    }
                )
            else:
                issues.append(
                    {
                        "geometry": end_pt,
                        "geom_type": "point",
                        "loai_loi": "DANGLE_OPEN",
                        "muc_do": "THONG_TIN",
                        "so_to": 0,
                        "so_thua": "",
                        "gia_tri": round(seg.length, 2),
                        "mo_ta": f"Đầu ranh hở tự do (đoạn dài {seg.length:.2f} m)",
                    }
                )

    summary = dict(Counter(item["loai_loi"] for item in issues))
    return {"issues": issues, "summary": summary}


def fix_line_topology(
    lines: list[LineString],
    snap_tolerance: float = 0.5,
    overshoot_tolerance: float = 0.5,
    min_segment_len: float = 0.05,
) -> dict[str, Any]:
    """Repair duplicate lines, short overshoots, and undershoots within tolerance."""
    flat_lines = _flatten_lines(lines)
    if not flat_lines:
        return {
            "lines": [],
            "fix_actions": [],
            "summary": {
                "duplicates_removed": 0,
                "overshoots_trimmed": 0,
                "undershoots_fixed": 0,
                "micro_removed": 0,
            },
        }

    fix_actions: list[dict[str, Any]] = []
    seen_keys: set[tuple[tuple[float, float], ...]] = set()
    unique_lines: list[LineString] = []
    duplicates_removed = 0

    for line in flat_lines:
        key = _canonical_line_key(line)
        if key in seen_keys:
            duplicates_removed += 1
            continue
        seen_keys.add(key)
        unique_lines.append(line)

    if duplicates_removed:
        fix_actions.append({"action": "REMOVE_DUPLICATE_LINES", "count": duplicates_removed})

    # Step 1: Node and trim short overshoots
    noded = unary_union(unique_lines)
    segments = _extract_noded_lines(noded)
    ep_map = _build_endpoint_map(segments)

    kept_segments: list[LineString] = []
    overshoots_trimmed = 0
    micro_removed = 0

    for seg in segments:
        coords = list(seg.coords)
        c0 = _round_pt(coords[0])
        c1 = _round_pt(coords[-1])
        if c0 != c1:
            deg0 = len(ep_map.get(c0, []))
            deg1 = len(ep_map.get(c1, []))
            is_overshoot = (
                (deg0 == 1 and deg1 >= 3 and seg.length <= overshoot_tolerance)
                or (deg1 == 1 and deg0 >= 3 and seg.length <= overshoot_tolerance)
            )
            if is_overshoot:
                overshoots_trimmed += 1
                continue
            if deg0 == 1 and deg1 == 1 and seg.length < min_segment_len:
                micro_removed += 1
                continue
        kept_segments.append(seg)

    if overshoots_trimmed:
        fix_actions.append({"action": "TRIM_OVERSHOOTS", "count": overshoots_trimmed})
    if micro_removed:
        fix_actions.append({"action": "REMOVE_MICRO_SEGMENTS", "count": micro_removed})

    if not kept_segments:
        return {
            "lines": [],
            "fix_actions": fix_actions,
            "summary": {
                "duplicates_removed": duplicates_removed,
                "overshoots_trimmed": overshoots_trimmed,
                "undershoots_fixed": 0,
                "micro_removed": micro_removed,
            },
        }

    # Step 2: Re-node after trimming and snap undershoots (mutual ray corners first, then ray hits, then fallback)
    noded2 = unary_union(kept_segments)
    segments2 = _extract_noded_lines(noded2)
    ep_map2 = _build_endpoint_map(segments2)
    live_segments = list(segments2)
    undershoots_fixed = 0
    snapped_ends: set[tuple[int, int]] = set()

    # 2a. Mutual corner ray-ray intersection for pairs of degree-1 endpoints
    dangle_ends: list[tuple[int, int, tuple[float, float], tuple[float, float]]] = []
    for seg_idx, seg in enumerate(segments2):
        coords = [(float(c[0]), float(c[1])) for c in seg.coords]
        c0 = _round_pt(coords[0])
        c1 = _round_pt(coords[-1])
        if c0 == c1:
            continue
        if len(ep_map2.get(c0, [])) == 1:
            dangle_ends.append((seg_idx, 0, coords[0], coords[1]))
        if len(ep_map2.get(c1, [])) == 1:
            dangle_ends.append((seg_idx, -1, coords[-1], coords[-2]))

    if len(dangle_ends) >= 2:
        dangle_pts = [Point(item[2]) for item in dangle_ends]
        dangle_tree = STRtree(dangle_pts)
        for idx_a, (seg_a, pos_a, end_a, prev_a) in enumerate(dangle_ends):
            if (seg_a, pos_a) in snapped_ends:
                continue
            dx_a = end_a[0] - prev_a[0]
            dy_a = end_a[1] - prev_a[1]
            len_a = math.hypot(dx_a, dy_a)
            if len_a <= 1e-9:
                continue
            ray_a = LineString([end_a, (end_a[0] + dx_a / len_a * snap_tolerance, end_a[1] + dy_a / len_a * snap_tolerance)])
            for idx_b_raw in dangle_tree.query(dangle_pts[idx_a].buffer(snap_tolerance * 2.0)):
                idx_b = int(idx_b_raw)
                if idx_b <= idx_a:
                    continue
                seg_b, pos_b, end_b, prev_b = dangle_ends[idx_b]
                if seg_b == seg_a or (seg_b, pos_b) in snapped_ends:
                    continue
                dx_b = end_b[0] - prev_b[0]
                dy_b = end_b[1] - prev_b[1]
                len_b = math.hypot(dx_b, dy_b)
                if len_b <= 1e-9:
                    continue
                ray_b = LineString([end_b, (end_b[0] + dx_b / len_b * snap_tolerance, end_b[1] + dy_b / len_b * snap_tolerance)])
                if not ray_a.intersects(ray_b):
                    continue
                inter = ray_a.intersection(ray_b)
                if inter.geom_type != "Point":
                    continue
                dist_a = Point(end_a).distance(inter)
                dist_b = Point(end_b).distance(inter)
                if 1e-6 < dist_a <= snap_tolerance and 1e-6 < dist_b <= snap_tolerance:
                    corner = (float(inter.x), float(inter.y))
                    coords_a = [(float(c[0]), float(c[1])) for c in live_segments[seg_a].coords]
                    coords_b = [(float(c[0]), float(c[1])) for c in live_segments[seg_b].coords]
                    coords_a[pos_a] = corner
                    coords_b[pos_b] = corner
                    upd_a = LineString(coords_a)
                    upd_b = LineString(coords_b)
                    if upd_a.length > 1e-7 and upd_b.length > 1e-7:
                        live_segments[seg_a] = upd_a
                        live_segments[seg_b] = upd_b
                        snapped_ends.add((seg_a, pos_a))
                        snapped_ends.add((seg_b, pos_b))
                        undershoots_fixed += 2
                        break

    # 2b. Remaining single-endpoint undershoots (ray hits first, then nearest fallback)
    tree2 = STRtree(live_segments)
    candidates: list[tuple[int, int, int, tuple[float, float], tuple[float, float], bool, float]] = []
    for seg_idx, seg in enumerate(live_segments):
        coords = [(float(c[0]), float(c[1])) for c in seg.coords]
        c0 = _round_pt(coords[0])
        c1 = _round_pt(coords[-1])
        if c0 == c1:
            continue
        deg0 = len(ep_map2.get(c0, []))
        deg1 = len(ep_map2.get(c1, []))
        if deg0 == 1 and (seg_idx, 0) not in snapped_ends:
            hit0 = _find_snap_target(Point(coords[0]), coords[1], seg_idx, c1, live_segments, tree2, snap_tolerance)
            if hit0 is not None:
                candidates.append((0 if hit0[2] else 1, seg_idx, 0, c1, hit0[1], hit0[2], hit0[0]))
        if deg1 == 1 and (seg_idx, -1) not in snapped_ends:
            hit1 = _find_snap_target(Point(coords[-1]), coords[-2], seg_idx, c0, live_segments, tree2, snap_tolerance)
            if hit1 is not None:
                candidates.append((0 if hit1[2] else 1, seg_idx, -1, c0, hit1[1], hit1[2], hit1[0]))

    candidates.sort(key=lambda item: (item[0], item[6]))

    for _, seg_idx, end_pos, other_key, _, _, _ in candidates:
        if (seg_idx, end_pos) in snapped_ends:
            continue
        seg = live_segments[seg_idx]
        coords = [(float(c[0]), float(c[1])) for c in seg.coords]
        end_pt = Point(coords[end_pos])
        prev_pos = 1 if end_pos == 0 else -2
        prev_coord = coords[prev_pos]
        live_hit = _find_snap_target(end_pt, prev_coord, seg_idx, other_key, live_segments, tree2, snap_tolerance * 2.0)
        if live_hit is None or live_hit[0] > snap_tolerance:
            continue
        coords[end_pos] = live_hit[1]
        updated = LineString(coords)
        if updated.length > 1e-7:
            live_segments[seg_idx] = updated
            snapped_ends.add((seg_idx, end_pos))
            undershoots_fixed += 1

    snapped_segments = [seg for seg in live_segments if seg.length > 1e-7]

    if undershoots_fixed:
        fix_actions.append({"action": "SNAP_UNDERSHOOTS", "count": undershoots_fixed})

    final_noded = unary_union(snapped_segments) if snapped_segments else None
    final_lines = _extract_noded_lines(final_noded)

    return {
        "lines": final_lines,
        "fix_actions": fix_actions,
        "summary": {
            "duplicates_removed": duplicates_removed,
            "overshoots_trimmed": overshoots_trimmed,
            "undershoots_fixed": undershoots_fixed,
            "micro_removed": micro_removed,
        },
    }


_EXEMPT_LAND_TYPES = {"DGT", "SON", "DTL"}


def _iter_polygons(geom: Any) -> list[Polygon]:
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom] if geom.area > 0 else []
    if isinstance(geom, MultiPolygon):
        return [sub for sub in geom.geoms if sub.area > 0]
    if hasattr(geom, "geoms"):
        out: list[Polygon] = []
        for sub in geom.geoms:
            out.extend(_iter_polygons(sub))
        return out
    return []


def _extract_polygonal(geom: Any) -> Polygon | MultiPolygon | None:
    polys = _iter_polygons(geom)
    if not polys:
        return None
    if len(polys) == 1:
        return polys[0]
    return MultiPolygon(polys)


def _safe_polygonal(geom: Any) -> Polygon | MultiPolygon | None:
    if geom is None or geom.is_empty:
        return None
    if geom.is_valid:
        return _extract_polygonal(geom)
    repaired = make_valid(geom)
    return _extract_polygonal(repaired)


def _safe_clean_vertices(geom: Polygon | MultiPolygon, tolerance: float) -> tuple[Polygon | MultiPolygon, bool]:
    """Safely remove repeated/near-duplicate vertices without collapsing thin rings."""
    if geom is None or geom.is_empty or not geom.is_valid:
        return geom, False
    for tol in (tolerance, min(tolerance, 1e-4)):
        if tol <= 0:
            continue
        try:
            cleaned = remove_repeated_points(geom, tolerance=tol)
            cleaned_poly = _safe_polygonal(cleaned)
            if cleaned_poly is not None and cleaned_poly.area > 0:
                changed = get_num_coordinates(cleaned_poly) != get_num_coordinates(geom)
                return cleaned_poly, changed
        except GEOSException:
            continue
    return geom, False


def _check_ring_vertices(
    ring_coords: list[tuple[float, ...]],
    min_segment_len: float,
    min_angle_deg: float,
    so_to: int,
    so_thua: str,
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    if len(ring_coords) < 4:
        return issues
    pts = [(float(c[0]), float(c[1])) for c in ring_coords[:-1]]
    n_pts = len(pts)
    if n_pts < 3:
        return issues

    for idx in range(n_pts):
        p_curr = pts[idx]
        p_next = pts[(idx + 1) % n_pts]
        seg_len = math.hypot(p_next[0] - p_curr[0], p_next[1] - p_curr[1])
        if seg_len <= 1e-4:
            issues.append(
                {
                    "geometry": Point(p_curr),
                    "geom_type": "point",
                    "loai_loi": "DINH_TRUNG",
                    "muc_do": "THONG_TIN",
                    "so_to": so_to,
                    "so_thua": so_thua,
                    "gia_tri": round(seg_len, 6),
                    "mo_ta": f"Đỉnh trùng lặp liên tiếp tại ({p_curr[0]:.2f}, {p_curr[1]:.2f})",
                }
            )
        elif seg_len < min_segment_len:
            mid = Point((p_curr[0] + p_next[0]) * 0.5, (p_curr[1] + p_next[1]) * 0.5)
            issues.append(
                {
                    "geometry": mid,
                    "geom_type": "point",
                    "loai_loi": "CANH_SIEU_NGAN",
                    "muc_do": "THONG_TIN",
                    "so_to": so_to,
                    "so_thua": so_thua,
                    "gia_tri": round(seg_len, 4),
                    "mo_ta": f"Cạnh siêu ngắn {seg_len:.4f} m (< {min_segment_len} m)",
                }
            )

    # Check interior angles using non-duplicate adjacent vertices
    dedup_pts: list[tuple[float, float]] = []
    for pt in pts:
        if not dedup_pts or math.hypot(pt[0] - dedup_pts[-1][0], pt[1] - dedup_pts[-1][1]) > 1e-4:
            dedup_pts.append(pt)
    if len(dedup_pts) >= 2 and math.hypot(dedup_pts[0][0] - dedup_pts[-1][0], dedup_pts[0][1] - dedup_pts[-1][1]) <= 1e-4:
        dedup_pts.pop()

    m_pts = len(dedup_pts)
    if m_pts >= 3:
        for idx in range(m_pts):
            p_prev = dedup_pts[(idx - 1) % m_pts]
            p_curr = dedup_pts[idx]
            p_next = dedup_pts[(idx + 1) % m_pts]
            v1x, v1y = p_prev[0] - p_curr[0], p_prev[1] - p_curr[1]
            v2x, v2y = p_next[0] - p_curr[0], p_next[1] - p_curr[1]
            len1 = math.hypot(v1x, v1y)
            len2 = math.hypot(v2x, v2y)
            if len1 <= 1e-6 or len2 <= 1e-6:
                continue
            cos_val = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (len1 * len2)))
            angle_deg = math.degrees(math.acos(cos_val))
            if angle_deg < min_angle_deg:
                issues.append(
                    {
                        "geometry": Point(p_curr),
                        "geom_type": "point",
                        "loai_loi": "GOC_NHON",
                        "muc_do": "THONG_TIN",
                        "so_to": so_to,
                        "so_thua": so_thua,
                        "gia_tri": round(angle_deg, 2),
                        "mo_ta": f"Góc nhọn bất thường {angle_deg:.2f}° (< {min_angle_deg}°)",
                    }
                )
    return issues


def check_parcel_topology(
    parcels: list[dict[str, Any]],
    buildings: list[dict[str, Any]] | None = None,
    overlap_tolerance: float = 0.001,
    max_gap_area: float = 10.0,
    max_sliver_area: float = 1.0,
    min_segment_len: float = 0.05,
    min_angle_deg: float = 5.0,
    check_duplicate_id: bool = True,
    check_building_cross: bool = True,
    area_diff_threshold: float = 0.05,
) -> dict[str, Any]:
    """Check parcel polygon topology and cadastral attribute consistency."""
    if not parcels:
        return {"issues": [], "summary": {}}

    issues: list[dict[str, Any]] = []
    has_famis_id_field = any("so_thua" in p for p in parcels)

    safe_geoms: list[Polygon | MultiPolygon] = []
    safe_parcel_indices: list[int] = []
    id_groups: dict[tuple[int, str], list[int]] = {}

    for idx, parcel in enumerate(parcels):
        geom = parcel.get("geometry")
        so_to = _safe_int(parcel.get("so_to"), 0)
        so_thua = str(parcel.get("so_thua") or "").strip()
        loai_dat = str(parcel.get("loai_dat") or "").strip().upper()
        dien_tich_pl = _safe_float(parcel.get("dien_tich_pl"), 0.0)

        if geom is None or geom.is_empty:
            continue

        if not geom.is_valid:
            reason = explain_validity(geom)
            poly_for_issue = _safe_polygonal(geom)
            if poly_for_issue is not None:
                issues.append(
                    {
                        "geometry": poly_for_issue,
                        "geom_type": "polygon",
                        "loai_loi": "LOI_HINH_HOC",
                        "muc_do": "LOI",
                        "so_to": so_to,
                        "so_thua": so_thua,
                        "gia_tri": round(poly_for_issue.area, 3),
                        "mo_ta": f"Hình học không hợp lệ: {reason}",
                    }
                )
            else:
                issues.append(
                    {
                        "geometry": geom.representative_point(),
                        "geom_type": "point",
                        "loai_loi": "LOI_HINH_HOC",
                        "muc_do": "LOI",
                        "so_to": so_to,
                        "so_thua": so_thua,
                        "gia_tri": 0.0,
                        "mo_ta": f"Hình học không hợp lệ: {reason}",
                    }
                )

        safe_geom = _safe_polygonal(geom)
        if safe_geom is None or safe_geom.area <= 0:
            continue

        safe_geoms.append(safe_geom)
        safe_parcel_indices.append(idx)

        # Vertex / segment / spike checks on exterior and interior rings
        for poly in _iter_polygons(safe_geom):
            issues.extend(
                _check_ring_vertices(list(poly.exterior.coords), min_segment_len, min_angle_deg, so_to, so_thua)
            )
            for interior in poly.interiors:
                issues.extend(
                    _check_ring_vertices(list(interior.coords), min_segment_len, min_angle_deg, so_to, so_thua)
                )

        geom_area = float(safe_geom.area)
        if geom_area <= max_sliver_area and not so_thua and loai_dat not in _EXEMPT_LAND_TYPES:
            issues.append(
                {
                    "geometry": safe_geom,
                    "geom_type": "polygon",
                    "loai_loi": "THUA_MANH",
                    "muc_do": "CANH_BAO",
                    "so_to": so_to,
                    "so_thua": so_thua,
                    "gia_tri": round(geom_area, 4),
                    "mo_ta": f"Thửa mảnh/rác diện tích {geom_area:.4f} m² (<= {max_sliver_area} m²)",
                }
            )

        if has_famis_id_field and not so_thua and loai_dat not in _EXEMPT_LAND_TYPES:
            issues.append(
                {
                    "geometry": safe_geom.representative_point(),
                    "geom_type": "point",
                    "loai_loi": "THIEU_SO_THUA",
                    "muc_do": "CANH_BAO",
                    "so_to": so_to,
                    "so_thua": "",
                    "gia_tri": round(geom_area, 2),
                    "mo_ta": f"Thửa thiếu số thửa (diện tích {geom_area:.2f} m²)",
                }
            )

        if dien_tich_pl > 0:
            diff_ratio = abs(geom_area - dien_tich_pl) / dien_tich_pl
            if diff_ratio > area_diff_threshold:
                issues.append(
                    {
                        "geometry": safe_geom.representative_point(),
                        "geom_type": "point",
                        "loai_loi": "CHENH_DIEN_TICH",
                        "muc_do": "CANH_BAO",
                        "so_to": so_to,
                        "so_thua": so_thua,
                        "gia_tri": round(diff_ratio * 100.0, 2),
                        "mo_ta": f"Chênh diện tích {diff_ratio * 100:.1f}% (hình học {geom_area:.2f} vs pháp lý {dien_tich_pl:.2f})",
                    }
                )

        if check_duplicate_id and so_thua:
            id_groups.setdefault((so_to, so_thua), []).append(idx)

    # Duplicate parcel IDs within same sheet
    if check_duplicate_id:
        for (so_to, so_thua), idx_list in id_groups.items():
            if len(idx_list) > 1:
                for p_idx in idx_list:
                    p_geom = _safe_polygonal(parcels[p_idx].get("geometry"))
                    if p_geom is None:
                        continue
                    issues.append(
                        {
                            "geometry": p_geom.representative_point(),
                            "geom_type": "point",
                            "loai_loi": "TRUNG_SO_THUA",
                            "muc_do": "CANH_BAO",
                            "so_to": so_to,
                            "so_thua": so_thua,
                            "gia_tri": float(len(idx_list)),
                            "mo_ta": f"Trùng số thửa {so_thua} trên tờ {so_to} ({len(idx_list)} thửa)",
                        }
                    )

    # Pairwise overlap & duplicate geometry via STRtree
    if safe_geoms:
        tree = STRtree(safe_geoms)
        for i_pos, geom_a in enumerate(safe_geoms):
            p_a = parcels[safe_parcel_indices[i_pos]]
            to_a = _safe_int(p_a.get("so_to"), 0)
            thua_a = str(p_a.get("so_thua") or "").strip()
            for j_raw in tree.query(geom_a, predicate="intersects"):
                j_pos = int(j_raw)
                if j_pos <= i_pos:
                    continue
                geom_b = safe_geoms[j_pos]
                inter_poly = _extract_polygonal(geom_a.intersection(geom_b))
                if inter_poly is None or inter_poly.area <= overlap_tolerance:
                    continue
                p_b = parcels[safe_parcel_indices[j_pos]]
                to_b = _safe_int(p_b.get("so_to"), 0)
                thua_b = str(p_b.get("so_thua") or "").strip()
                union_area = geom_a.area + geom_b.area - inter_poly.area
                iou = inter_poly.area / union_area if union_area > 0 else 0.0
                if iou >= 0.98:
                    issues.append(
                        {
                            "geometry": inter_poly,
                            "geom_type": "polygon",
                            "loai_loi": "TRUNG_HINH_HOC",
                            "muc_do": "LOI",
                            "so_to": to_a,
                            "so_thua": thua_a or thua_b,
                            "gia_tri": round(inter_poly.area, 4),
                            "mo_ta": f"Trùng hình học giữa tờ {to_a} thửa '{thua_a}' và tờ {to_b} thửa '{thua_b}' ({inter_poly.area:.2f} m²)",
                        }
                    )
                else:
                    issues.append(
                        {
                            "geometry": inter_poly,
                            "geom_type": "polygon",
                            "loai_loi": "CHONG_LAN",
                            "muc_do": "LOI",
                            "so_to": to_a,
                            "so_thua": thua_a or thua_b,
                            "gia_tri": round(inter_poly.area, 4),
                            "mo_ta": f"Chồng lấn {inter_poly.area:.4f} m² giữa tờ {to_a} thửa '{thua_a}' và tờ {to_b} thửa '{thua_b}'",
                        }
                    )

        # Internal enclosed gaps only (interiors of unary_union)
        merged = unary_union(safe_geoms)
        for poly in _iter_polygons(merged):
            for interior in poly.interiors:
                hole = Polygon(interior)
                if overlap_tolerance < hole.area <= max_gap_area:
                    issues.append(
                        {
                            "geometry": hole,
                            "geom_type": "polygon",
                            "loai_loi": "KHE_HO",
                            "muc_do": "CANH_BAO",
                            "so_to": 0,
                            "so_thua": "",
                            "gia_tri": round(hole.area, 4),
                            "mo_ta": f"Khe hở nội bộ diện tích {hole.area:.4f} m² (<= {max_gap_area} m²)",
                        }
                    )

        # Building cross-boundary check
        if check_building_cross and buildings:
            for bld in buildings:
                b_geom = _safe_polygonal(bld.get("geometry"))
                if b_geom is None or b_geom.area <= 0:
                    continue
                hit_indices = [int(k) for k in tree.query(b_geom, predicate="intersects")]
                cross_count = 0
                covered_parts: list[Polygon | MultiPolygon] = []
                for k in hit_indices:
                    inter_b = _extract_polygonal(b_geom.intersection(safe_geoms[k]))
                    if inter_b is not None and inter_b.area > 0.1:
                        cross_count += 1
                        covered_parts.append(inter_b)
                outside_area = b_geom.area
                if covered_parts:
                    outside_geom = b_geom.difference(unary_union(covered_parts))
                    outside_area = float(outside_geom.area) if not outside_geom.is_empty else 0.0
                if cross_count >= 2 or outside_area > 0.1:
                    b_to = _safe_int(bld.get("so_to"), 0)
                    b_thua = str(bld.get("so_thua") or "").strip()
                    issues.append(
                        {
                            "geometry": b_geom,
                            "geom_type": "polygon",
                            "loai_loi": "NHA_VUOT_RANH",
                            "muc_do": "CANH_BAO",
                            "so_to": b_to,
                            "so_thua": b_thua,
                            "gia_tri": round(max(outside_area, float(cross_count)), 3),
                            "mo_ta": f"Nhà giao {cross_count} thửa, phần ngoài ranh {outside_area:.2f} m²",
                        }
                    )

    summary = dict(Counter(item["loai_loi"] for item in issues))
    return {"issues": issues, "summary": summary}


def _parcel_priority_score(parcel: dict[str, Any], geom: Polygon | MultiPolygon) -> tuple[int, float]:
    has_so_thua = 1 if str(parcel.get("so_thua") or "").strip() else 0
    has_chu = 1 if str(parcel.get("chu_su_dung") or "").strip() else 0
    has_dt = 1 if _safe_float(parcel.get("dien_tich_pl"), 0.0) > 0 else 0
    has_ld = 1 if str(parcel.get("loai_dat") or "").strip() else 0
    attr_score = has_so_thua * 8 + has_chu * 4 + has_dt * 2 + has_ld
    return (attr_score, -float(geom.area))


def fix_parcel_topology(
    parcels: list[dict[str, Any]],
    buildings: list[dict[str, Any]] | None = None,
    fix_invalid: bool = True,
    clean_vertices: bool = True,
    vertex_tolerance: float = 0.01,
    remove_duplicates: bool = True,
    fix_overlaps: bool = True,
    max_overlap_fix_area: float = 50.0,
    fill_gaps: bool = True,
    max_gap_area: float = 5.0,
    merge_slivers: bool = True,
    max_sliver_area: float = 1.0,
    overlap_tolerance: float = 0.001,
    min_segment_len: float = 0.05,
    min_angle_deg: float = 5.0,
    area_diff_threshold: float = 0.05,
) -> dict[str, Any]:
    """Safely repair parcel polygon topology errors within configured thresholds."""
    if not parcels:
        return {
            "parcels": [],
            "remaining_issues": [],
            "fix_actions": [],
            "before_summary": {},
            "after_summary": {},
        }

    before_res = check_parcel_topology(
        parcels,
        buildings=buildings,
        overlap_tolerance=overlap_tolerance,
        max_gap_area=max_gap_area,
        max_sliver_area=max_sliver_area,
        min_segment_len=min_segment_len,
        min_angle_deg=min_angle_deg,
        area_diff_threshold=area_diff_threshold,
    )
    before_summary = before_res["summary"]

    working: list[dict[str, Any]] = []
    fix_actions: list[dict[str, Any]] = []
    invalid_fixed = 0
    vertices_cleaned = 0

    for parcel in parcels:
        geom = parcel.get("geometry")
        if geom is None or geom.is_empty:
            continue
        item = dict(parcel)
        cur_geom = geom

        if fix_invalid and not cur_geom.is_valid:
            repaired = _safe_polygonal(cur_geom)
            if repaired is None or repaired.area <= 0:
                continue
            cur_geom = repaired
            invalid_fixed += 1
        else:
            cur_geom = _extract_polygonal(cur_geom) if cur_geom.is_valid else cur_geom

        if cur_geom is None or cur_geom.is_empty:
            continue

        if clean_vertices and cur_geom.is_valid:
            cur_geom, changed = _safe_clean_vertices(cur_geom, vertex_tolerance)
            if changed:
                vertices_cleaned += 1

        item["geometry"] = cur_geom
        working.append(item)

    if invalid_fixed:
        fix_actions.append({"action": "FIX_INVALID_GEOMETRY", "count": invalid_fixed})
    if vertices_cleaned:
        fix_actions.append({"action": "CLEAN_VERTICES", "count": vertices_cleaned})

    # Step 3: Remove duplicate geometries (IoU >= 0.98), keeping richer record
    if remove_duplicates and len(working) >= 2:
        safe_list = [_safe_polygonal(p["geometry"]) for p in working]
        valid_indices = [idx for idx, g in enumerate(safe_list) if g is not None and g.area > 0]
        valid_geoms = [safe_list[idx] for idx in valid_indices]
        if valid_geoms:
            tree = STRtree(valid_geoms)
            dropped: set[int] = set()
            for pos_a, geom_a in enumerate(valid_geoms):
                idx_a = valid_indices[pos_a]
                if idx_a in dropped:
                    continue
                for pos_b_raw in tree.query(geom_a, predicate="intersects"):
                    pos_b = int(pos_b_raw)
                    if pos_b <= pos_a:
                        continue
                    idx_b = valid_indices[pos_b]
                    if idx_b in dropped:
                        continue
                    geom_b = valid_geoms[pos_b]
                    inter_poly = _extract_polygonal(geom_a.intersection(geom_b))
                    if inter_poly is None or inter_poly.area <= overlap_tolerance:
                        continue
                    union_area = geom_a.area + geom_b.area - inter_poly.area
                    iou = inter_poly.area / union_area if union_area > 0 else 0.0
                    if iou >= 0.98:
                        score_a = _parcel_priority_score(working[idx_a], geom_a)
                        score_b = _parcel_priority_score(working[idx_b], geom_b)
                        if score_a >= score_b:
                            dropped.add(idx_b)
                        else:
                            dropped.add(idx_a)
                            break
            if dropped:
                working = [p for idx, p in enumerate(working) if idx not in dropped]
                fix_actions.append({"action": "REMOVE_DUPLICATE_PARCELS", "count": len(dropped)})

    # Step 4: Trim small overlaps (<= max_overlap_fix_area) from lower-priority parcel
    if fix_overlaps and len(working) >= 2:
        safe_list = [_safe_polygonal(p["geometry"]) for p in working]
        valid_indices = [idx for idx, g in enumerate(safe_list) if g is not None and g.area > 0]
        valid_geoms = [safe_list[idx] for idx in valid_indices]
        overlaps_trimmed = 0
        if valid_geoms:
            tree = STRtree(valid_geoms)
            pairs: list[tuple[int, int]] = []
            for pos_a, geom_a in enumerate(valid_geoms):
                for pos_b_raw in tree.query(geom_a, predicate="intersects"):
                    pos_b = int(pos_b_raw)
                    if pos_b > pos_a:
                        pairs.append((valid_indices[pos_a], valid_indices[pos_b]))

            removed_after_trim: set[int] = set()
            for idx_a, idx_b in pairs:
                if idx_a in removed_after_trim or idx_b in removed_after_trim:
                    continue
                geom_a = _safe_polygonal(working[idx_a]["geometry"])
                geom_b = _safe_polygonal(working[idx_b]["geometry"])
                if geom_a is None or geom_b is None or not geom_a.intersects(geom_b):
                    continue
                inter_poly = _extract_polygonal(geom_a.intersection(geom_b))
                if inter_poly is None or inter_poly.area <= overlap_tolerance:
                    continue
                if inter_poly.area > max_overlap_fix_area:
                    continue

                score_a = _parcel_priority_score(working[idx_a], geom_a)
                score_b = _parcel_priority_score(working[idx_b], geom_b)
                if score_a >= score_b:
                    keeper_geom, victim_idx, victim_geom = geom_a, idx_b, geom_b
                else:
                    keeper_geom, victim_idx, victim_geom = geom_b, idx_a, geom_a

                trimmed = _safe_polygonal(victim_geom.difference(keeper_geom))
                overlaps_trimmed += 1
                if trimmed is None or trimmed.area <= overlap_tolerance:
                    removed_after_trim.add(victim_idx)
                else:
                    working[victim_idx]["geometry"] = trimmed

            if removed_after_trim:
                working = [p for idx, p in enumerate(working) if idx not in removed_after_trim]
            if overlaps_trimmed:
                fix_actions.append({"action": "TRIM_OVERLAPS", "count": overlaps_trimmed})

    # Step 5: Fill internal enclosed gaps (interiors of unary_union) <= max_gap_area
    if fill_gaps and working:
        safe_list = [_safe_polygonal(p["geometry"]) for p in working]
        valid_indices = [idx for idx, g in enumerate(safe_list) if g is not None and g.area > 0]
        valid_geoms = [safe_list[idx] for idx in valid_indices]
        gaps_filled = 0
        if valid_geoms:
            merged = unary_union(valid_geoms)
            holes: list[Polygon] = []
            for poly in _iter_polygons(merged):
                for interior in poly.interiors:
                    hole = Polygon(interior)
                    if overlap_tolerance < hole.area <= max_gap_area:
                        holes.append(hole)
            if holes:
                tree = STRtree(valid_geoms)
                for hole in holes:
                    best_idx: int | None = None
                    best_shared = -1.0
                    for pos_raw in tree.query(hole.buffer(0.05)):
                        p_idx = valid_indices[int(pos_raw)]
                        cand_geom = _safe_polygonal(working[p_idx]["geometry"])
                        if cand_geom is None:
                            continue
                        shared_len = float(hole.boundary.intersection(cand_geom.boundary).length)
                        if shared_len <= 0:
                            shared_len = float(hole.buffer(0.01).intersection(cand_geom).area)
                        if shared_len > best_shared:
                            best_shared = shared_len
                            best_idx = p_idx
                    if best_idx is not None and best_shared > 0:
                        merged_parcel = _safe_polygonal(unary_union([working[best_idx]["geometry"], hole]))
                        if merged_parcel is not None and merged_parcel.area > 0:
                            working[best_idx]["geometry"] = merged_parcel
                            gaps_filled += 1
        if gaps_filled:
            fix_actions.append({"action": "FILL_INTERNAL_GAPS", "count": gaps_filled})

    # Step 6: Merge unlabeled sliver parcels (<= max_sliver_area) into adjacent parcel
    if merge_slivers and len(working) >= 2:
        sliver_indices: set[int] = set()
        non_sliver_indices: list[int] = []
        non_sliver_geoms: list[Polygon | MultiPolygon] = []

        for idx, parcel in enumerate(working):
            geom = _safe_polygonal(parcel["geometry"])
            if geom is None or geom.area <= 0:
                sliver_indices.add(idx)
                continue
            so_thua = str(parcel.get("so_thua") or "").strip()
            loai_dat = str(parcel.get("loai_dat") or "").strip().upper()
            if geom.area <= max_sliver_area and not so_thua and loai_dat not in _EXEMPT_LAND_TYPES:
                sliver_indices.add(idx)
            else:
                non_sliver_indices.append(idx)
                non_sliver_geoms.append(geom)

        slivers_merged = 0
        merged_sliver_ids: set[int] = set()
        if sliver_indices and non_sliver_geoms:
            tree = STRtree(non_sliver_geoms)
            for s_idx in sorted(sliver_indices):
                s_geom = _safe_polygonal(working[s_idx]["geometry"])
                if s_geom is None:
                    merged_sliver_ids.add(s_idx)
                    continue
                best_target: int | None = None
                best_shared = -1.0
                for pos_raw in tree.query(s_geom.buffer(0.05)):
                    t_idx = non_sliver_indices[int(pos_raw)]
                    t_geom = _safe_polygonal(working[t_idx]["geometry"])
                    if t_geom is None:
                        continue
                    shared_len = float(s_geom.boundary.intersection(t_geom.boundary).length)
                    if shared_len <= 0:
                        shared_len = float(s_geom.buffer(0.01).intersection(t_geom).area)
                    if shared_len > best_shared:
                        best_shared = shared_len
                        best_target = t_idx
                if best_target is not None and best_shared > 0:
                    combined = _safe_polygonal(unary_union([working[best_target]["geometry"], s_geom]))
                    if combined is not None and combined.area > 0:
                        working[best_target]["geometry"] = combined
                        merged_sliver_ids.add(s_idx)
                        slivers_merged += 1

        if merged_sliver_ids:
            working = [p for idx, p in enumerate(working) if idx not in merged_sliver_ids]
        if slivers_merged:
            fix_actions.append({"action": "MERGE_SLIVERS", "count": slivers_merged})

    # Step 6b: Post-repair duplicate-vertex cleanup (<= 1e-4 m) without shifting shared edges
    if clean_vertices and working:
        post_tol = min(vertex_tolerance, 1e-4)
        post_cleaned = 0
        for parcel in working:
            cur_geom = parcel["geometry"]
            if cur_geom is not None and cur_geom.is_valid:
                cleaned_poly, changed = _safe_clean_vertices(cur_geom, post_tol)
                if changed:
                    post_cleaned += 1
                parcel["geometry"] = cleaned_poly
        if post_cleaned:
            fix_actions.append({"action": "POST_CLEAN_VERTICES", "count": post_cleaned})

    # Step 7: Refresh geometric area fields if present and re-check remaining issues
    for parcel in working:
        geom = parcel["geometry"]
        if "dien_tich_geom" in parcel or "so_thua" in parcel:
            geom_area = round(float(geom.area), 2)
            parcel["dien_tich_geom"] = geom_area
            dt_pl = _safe_float(parcel.get("dien_tich_pl"), 0.0)
            if dt_pl > 0:
                parcel["chenh_lech_dt"] = round(abs(geom_area - dt_pl) / dt_pl * 100.0, 2)

    after_res = check_parcel_topology(
        working,
        buildings=buildings,
        overlap_tolerance=overlap_tolerance,
        max_gap_area=max_gap_area,
        max_sliver_area=max_sliver_area,
        min_segment_len=min_segment_len,
        min_angle_deg=min_angle_deg,
        area_diff_threshold=area_diff_threshold,
    )

    return {
        "parcels": working,
        "remaining_issues": after_res["issues"],
        "fix_actions": fix_actions,
        "before_summary": before_summary,
        "after_summary": after_res["summary"],
    }
