"""Cadastral parcel builder: polygonizes boundary lines, associates parcel labels and POL owners."""

import os
import re
import logging
from typing import Any
from shapely.ops import polygonize, unary_union
from shapely.geometry import Polygon, MultiPolygon, Point, box
from shapely.strtree import STRtree

from .dgn_extractor import extract_dgn_elements
from .pol_reader import read_pol_file
from .topology import check_line_topology, fix_line_topology, fix_parcel_topology

logger = logging.getLogger(__name__)

# Common Vietnamese cadastral land use codes (TT 25/2014 & TT 10/2024)
LAND_USE_CODES = {
    "ONT", "ODT", "LUC", "LUK", "CLN", "BHK", "RSX", "RPH", "RDD",
    "NTS", "LMU", "NKH", "TSC", "TSN", "SKC", "SKS", "SKX", "SKN",
    "TMD", "DHT", "DGT", "DTL", "DNL", "DBV", "DXH", "DCH", "DTT",
    "DRA", "DKV", "TON", "TIN", "NTD", "SON", "MNC", "PNK", "BCS",
    "CSN", "CGC", "CAN"
}

def parse_composite_label(text: str) -> tuple[str | None, float, str]:
    """Parse labels like 'ONT 60 / 262.0' or '60 / 262.0 ONT'."""
    text = text.strip()
    so_thua, dt, loai_dat = None, 0.0, ""
    
    # Pattern: [LAND_USE] [SO_THUA] / [AREA]
    m = re.search(r"([A-Za-z]{2,4})\s+(\d+)\s*\/\s*([\d\.,]+)", text)
    if m:
        loai_dat = m.group(1).upper()
        so_thua = m.group(2)
        try:
            dt = float(m.group(3).replace(",", "."))
        except ValueError as err:
            logger.debug("Invalid composite area '%s': %s", m.group(3), err)
        return so_thua, dt, loai_dat

    # Pattern: [SO_THUA] / [AREA] [LAND_USE]
    m2 = re.search(r"(\d+)\s*\/\s*([\d\.,]+)(?:\s+([A-Za-z]{2,4}))?", text)
    if m2:
        so_thua = m2.group(1)
        try:
            dt = float(m2.group(2).replace(",", "."))
        except ValueError as err:
            logger.debug("Invalid composite area '%s': %s", m2.group(2), err)
        if m2.group(3):
            loai_dat = m2.group(3).upper()
        return so_thua, dt, loai_dat

    return so_thua, dt, loai_dat

def extract_sheet_number(filename: str) -> int:
    """Extract map sheet number from filename like dc63.DGN -> 63."""
    match = re.search(r"dc(\d+)", filename, re.IGNORECASE)
    if match:
        return int(match.group(1))
    # Fallback to any number in filename
    match_any = re.search(r"(\d+)", filename)
    if match_any:
        return int(match_any.group(1))
    return 0

BUILDING_CODES = {"g", "b", "t", "b2", "b3", "g1", "g2"}
INFRA_PREFIXES = ("đường", "sông", "mương", "ngõ", "kênh", "rãnh", "suối", "xã", "thôn", "khu")


def _resolve_pol_records(dgn_path: str, pol_path: str | None) -> list[dict[str, Any]]:
    if pol_path and os.path.exists(pol_path):
        return read_pol_file(pol_path)
    base, _ = os.path.splitext(dgn_path)
    for ext in (".pol", ".POL"):
        auto_pol = base + ext
        if os.path.exists(auto_pol):
            return read_pol_file(auto_pol)
    return []


def _build_buildings(
    building_lines: list[Any],
    building_labels: list[dict[str, Any]],
    parcels: list[dict[str, Any]],
    so_to: int,
) -> list[dict[str, Any]]:
    if not building_lines:
        return []
    noded_b = unary_union(building_lines)
    raw_b_polys = list(polygonize(noded_b))
    buildings: list[dict[str, Any]] = []

    b_lbl_tree = STRtree([lbl["point"] for lbl in building_labels]) if building_labels else None
    parcel_geoms = [p["geometry"] for p in parcels]
    parcel_tree = STRtree(parcel_geoms) if parcel_geoms else None

    for b_poly in raw_b_polys:
        area_b = round(b_poly.area, 2)
        if area_b < 2.0 or area_b > 50000.0:
            continue

        ket_cau = ""
        if b_lbl_tree is not None:
            for lbl_idx_raw in b_lbl_tree.query(b_poly.buffer(0.5)):
                b_lbl = building_labels[int(lbl_idx_raw)]
                if b_poly.contains(b_lbl["point"]) or b_poly.distance(b_lbl["point"]) < 0.5:
                    ket_cau = b_lbl["text"].strip()
                    break

        parent_so_thua = ""
        rep_pt = b_poly.representative_point()
        if parcel_tree is not None:
            for p_idx_raw in parcel_tree.query(rep_pt):
                p_idx = int(p_idx_raw)
                if parcel_geoms[p_idx].contains(rep_pt):
                    parent_so_thua = str(parcels[p_idx].get("so_thua") or "")
                    break

        buildings.append({
            "geometry": b_poly,
            "so_to": so_to,
            "so_thua": parent_so_thua,
            "ket_cau": ket_cau,
            "dien_tich": area_b,
        })
    return buildings


def build_cadastral_dataset(
    dgn_path: str,
    pol_path: str | None = None,
    min_area: float = 1.0,
    max_area: float = 10000000.0,
    snap_tolerance: float = 0.0,
    boundary_level: int = 10,
    divider_level: int = 13,
    building_level: int = 14,
    building_label_level: int = 15,
    area_diff_threshold: float = 0.05,
    fix_topology: bool = False,
    overshoot_tolerance: float = 0.5,
    max_overlap_fix_area: float = 50.0,
    max_gap_area: float = 5.0,
    max_sliver_area: float = 1.0,
) -> dict[str, Any]:
    """
    Build full cadastral dataset: parcels, buildings, dimensions, qa_issues, and stats.
    """
    if not os.path.exists(dgn_path):
        raise FileNotFoundError(f"DGN file not found: {dgn_path}")

    so_to = extract_sheet_number(os.path.basename(dgn_path))

    elements = extract_dgn_elements(
        dgn_path,
        boundary_level=boundary_level,
        divider_level=divider_level,
        building_level=building_level,
        building_label_level=building_label_level,
    )
    boundary_lines = elements["boundary_lines"]
    divider_lines = elements["divider_lines"]
    labels = elements["labels"]
    building_lines = elements.get("building_lines", [])
    building_labels = elements.get("building_labels", [])
    raw_dimensions = elements.get("dimensions", [])

    pol_records = _resolve_pol_records(dgn_path, pol_path)

    dimensions = [
        {
            "geometry": dim["point"],
            "so_to": so_to,
            "gia_tri": float(dim.get("value") or 0.0),
            "nhan": str(dim.get("text") or ""),
        }
        for dim in raw_dimensions
    ]

    if not boundary_lines:
        return {
            "parcels": [],
            "buildings": [],
            "dimensions": dimensions,
            "qa_issues": [],
            "topo_issues": [],
            "topo_report": {},
            "stats": {
                "so_to": so_to,
                "parcels": 0,
                "buildings": 0,
                "dimensions": len(dimensions),
                "qa_issues": 0,
            },
        }

    line_chk: dict[str, Any] = {"summary": {}}
    line_fix: dict[str, Any] = {"fix_actions": []}
    if fix_topology:
        eff_snap = snap_tolerance if snap_tolerance > 0 else 0.5
        line_chk = check_line_topology(
            boundary_lines,
            snap_tolerance=eff_snap,
            overshoot_tolerance=overshoot_tolerance,
        )
        line_fix = fix_line_topology(
            boundary_lines,
            snap_tolerance=eff_snap,
            overshoot_tolerance=overshoot_tolerance,
        )
        noded = unary_union(line_fix["lines"]) if line_fix["lines"] else unary_union(boundary_lines)
    else:
        noded = unary_union(boundary_lines)
        if snap_tolerance > 0:
            try:
                import shapely
                noded = shapely.snap(noded, noded, snap_tolerance)
            except (AttributeError, ValueError, TypeError) as err:
                logger.debug("Shapely snapping skipped: %s", err)
    raw_polys = list(polygonize(noded))

    parcels: list[dict[str, Any]] = []
    qa_issues: list[dict[str, Any]] = []
    used_pol_indices: set[int] = set()
    matched_label_indices: set[int] = set()

    label_tree = STRtree([lbl["point"] for lbl in labels]) if labels else None
    divider_tree = STRtree(divider_lines) if divider_lines else None
    pol_pts = [Point(rec["centroid"]) for rec in pol_records] if pol_records else []
    pol_pt_tree = STRtree(pol_pts) if pol_pts else None
    pol_boxes: list[Any] = []
    pol_box_indices: list[int] = []
    for idx, rec in enumerate(pol_records):
        b = rec["bbox"]
        if b[2] > b[0] and b[3] > b[1]:
            pol_boxes.append(box(b[0], b[1], b[2], b[3]))
            pol_box_indices.append(idx)
    pol_box_tree = STRtree(pol_boxes) if pol_boxes else None

    for poly in raw_polys:
        area_geom = round(poly.area, 2)
        if area_geom < min_area or area_geom > max_area:
            continue

        poly_labels: list[dict[str, Any]] = []
        if label_tree is not None:
            for lbl_idx_raw in sorted(int(x) for x in label_tree.query(poly)):
                lbl = labels[lbl_idx_raw]
                if poly.contains(lbl["point"]):
                    poly_labels.append(lbl)
                    matched_label_indices.add(lbl_idx_raw)

        poly_dividers: list[Any] = []
        if divider_tree is not None:
            for div_idx_raw in sorted(int(x) for x in divider_tree.query(poly)):
                d = divider_lines[div_idx_raw]
                if poly.intersects(d):
                    poly_dividers.append(d)

        so_thua = None
        dien_tich_label = 0.0
        loai_dat = ""

        for lbl in poly_labels:
            txt = lbl["text"].strip()
            if "/" in txt:
                c_st, c_dt, c_ld = parse_composite_label(txt)
                if c_st:
                    so_thua = c_st
                if c_dt > 0:
                    dien_tich_label = c_dt
                if c_ld:
                    loai_dat = c_ld

        if not so_thua and poly_dividers:
            div_y = poly_dividers[0].centroid.y
            above_labels = [lbl for lbl in poly_labels if lbl["point"].y >= div_y]
            below_labels = [lbl for lbl in poly_labels if lbl["point"].y < div_y]

            for lbl in above_labels:
                txt = lbl["text"].strip()
                txt_lower = txt.lower()
                if txt_lower in BUILDING_CODES:
                    continue
                if any(txt_lower.startswith(kw) for kw in INFRA_PREFIXES):
                    if not loai_dat:
                        loai_dat = "DGT" if "đường" in txt_lower or "ngõ" in txt_lower else "SON"
                    continue
                if txt.isdigit():
                    so_thua = txt
                    break
                if not so_thua:
                    so_thua = txt

            for lbl in below_labels:
                txt = lbl["text"].strip().upper()
                for part in txt.split():
                    clean_p = part.replace(",", ".")
                    try:
                        val = float(clean_p)
                        if val > 0 and dien_tich_label == 0.0:
                            dien_tich_label = val
                    except ValueError as err:
                        logger.debug("Non-numeric below-divider token '%s': %s", part, err)
                        if part in LAND_USE_CODES and not loai_dat:
                            loai_dat = part
        elif not so_thua:
            for lbl in poly_labels:
                txt = lbl["text"].strip()
                txt_lower = txt.lower()
                if txt_lower in BUILDING_CODES:
                    continue
                if any(txt_lower.startswith(kw) for kw in INFRA_PREFIXES):
                    if not loai_dat:
                        loai_dat = "DGT" if "đường" in txt_lower or "ngõ" in txt_lower else "SON"
                    continue
                if txt.isdigit() and not so_thua:
                    so_thua = txt
                else:
                    try:
                        val = float(txt.replace(",", "."))
                        if val > 0 and dien_tich_label == 0.0:
                            dien_tich_label = val
                    except ValueError as err:
                        logger.debug("Non-numeric parcel label '%s': %s", txt, err)
                        upper_txt = txt.upper()
                        if upper_txt in LAND_USE_CODES and not loai_dat:
                            loai_dat = upper_txt

        chu_su_dung = ""
        dia_chi = ""
        dien_tich_pol = 0.0

        if pol_records:
            matched_rec = None
            if pol_pt_tree is not None:
                for idx_raw in sorted(int(x) for x in pol_pt_tree.query(poly.buffer(0.5))):
                    if idx_raw in used_pol_indices:
                        continue
                    rec = pol_records[idx_raw]
                    c_pt = pol_pts[idx_raw]
                    if poly.contains(c_pt):
                        matched_rec = rec
                        used_pol_indices.add(idx_raw)
                        break
                    if poly.distance(c_pt) < 0.5 and rec["dien_tich_pl"] > 0:
                        ratio = rec["dien_tich_pl"] / area_geom
                        if 0.5 <= ratio <= 2.0:
                            matched_rec = rec
                            used_pol_indices.add(idx_raw)
                            break

            if not matched_rec and pol_box_tree is not None:
                for box_pos_raw in sorted(int(x) for x in pol_box_tree.query(poly)):
                    idx = pol_box_indices[box_pos_raw]
                    if idx in used_pol_indices:
                        continue
                    rec_box = pol_boxes[box_pos_raw]
                    if poly.intersects(rec_box):
                        inter = poly.intersection(rec_box).area
                        if inter / poly.area > 0.4:
                            matched_rec = pol_records[idx]
                            used_pol_indices.add(idx)
                            break

            if matched_rec:
                chu_su_dung = matched_rec["chu_su_dung"]
                dia_chi = matched_rec["dia_chi"]
                dien_tich_pol = matched_rec["dien_tich_pl"]

        final_dien_tich_pl = dien_tich_pol if dien_tich_pol > 0 else dien_tich_label
        chenh_lech_dt = 0.0
        parcel_notes: list[str] = []
        rep_pt = poly.representative_point()

        if not so_thua and loai_dat not in ("DGT", "SON", "DTL"):
            msg = f"Thửa khép kín diện tích {area_geom} m² thiếu số thửa"
            parcel_notes.append("THIEU_SO_THUA")
            qa_issues.append({
                "geometry": rep_pt,
                "so_to": so_to,
                "so_thua": "",
                "loai_loi": "THIEU_SO_THUA",
                "muc_do": "CANH_BAO",
                "mo_ta": msg,
            })

        if final_dien_tich_pl > 0 and area_geom > 0:
            diff_ratio = abs(area_geom - final_dien_tich_pl) / final_dien_tich_pl
            chenh_lech_dt = round(diff_ratio * 100.0, 2)
            if diff_ratio > area_diff_threshold:
                msg = (
                    f"Thửa {so_thua or '?'} chênh diện tích {chenh_lech_dt}% "
                    f"(hình học {area_geom} vs pháp lý {final_dien_tich_pl})"
                )
                parcel_notes.append(f"CHENH_DT({chenh_lech_dt}%)")
                qa_issues.append({
                    "geometry": rep_pt,
                    "so_to": so_to,
                    "so_thua": str(so_thua or ""),
                    "loai_loi": "CHENH_DIEN_TICH",
                    "muc_do": "CANH_BAO",
                    "mo_ta": msg,
                })

        parcels.append({
            "geometry": poly,
            "so_to": so_to,
            "so_thua": so_thua,
            "dien_tich_pl": final_dien_tich_pl,
            "dien_tich_geom": area_geom,
            "chenh_lech_dt": chenh_lech_dt,
            "loai_dat": loai_dat,
            "chu_su_dung": chu_su_dung,
            "dia_chi": dia_chi,
            "ghi_chu_qa": "; ".join(parcel_notes),
        })

    for lbl_idx, lbl in enumerate(labels):
        if lbl_idx in matched_label_indices or lbl.get("level") != divider_level:
            continue
        txt = lbl["text"].strip()
        txt_lower = txt.lower()
        if txt_lower in BUILDING_CODES or any(txt_lower.startswith(kw) for kw in INFRA_PREFIXES):
            continue
        is_parcel_num = txt.isdigit()
        if not is_parcel_num and "/" in txt:
            c_st, _, _ = parse_composite_label(txt)
            is_parcel_num = bool(c_st)
        if is_parcel_num:
            qa_issues.append({
                "geometry": lbl["point"],
                "so_to": so_to,
                "so_thua": txt,
                "loai_loi": "NHAN_MO_COI",
                "muc_do": "CANH_BAO",
                "mo_ta": f"Nhãn số thửa '{txt}' nằm ngoài vùng khép kín (nghi ranh hở)",
            })

    for idx, rec in enumerate(pol_records):
        if idx in used_pol_indices:
            continue
        c_pt = Point(rec["centroid"])
        qa_issues.append({
            "geometry": c_pt,
            "so_to": so_to,
            "so_thua": "",
            "loai_loi": "POL_KHONG_KHOP",
            "muc_do": "THONG_TIN",
            "mo_ta": f"Bản ghi POL '{rec.get('chu_su_dung') or idx}' không khớp thửa khép kín",
        })

    buildings = _build_buildings(building_lines, building_labels, parcels, so_to)

    topo_issues: list[dict[str, Any]] = []
    topo_report: dict[str, Any] = {}
    if fix_topology:
        poly_fix = fix_parcel_topology(
            parcels,
            buildings=buildings,
            max_overlap_fix_area=max_overlap_fix_area,
            max_gap_area=max_gap_area,
            max_sliver_area=max_sliver_area,
            area_diff_threshold=area_diff_threshold,
        )
        parcels = poly_fix["parcels"]
        topo_issues = poly_fix["remaining_issues"]
        before_merged = dict(line_chk.get("summary") or {})
        for key, val in (poly_fix.get("before_summary") or {}).items():
            before_merged[key] = before_merged.get(key, 0) + int(val)
        topo_report = {
            "before_summary": before_merged,
            "after_summary": poly_fix.get("after_summary") or {},
            "fix_actions": list(line_fix.get("fix_actions") or []) + list(poly_fix.get("fix_actions") or []),
            "issues": topo_issues,
        }

    return {
        "parcels": parcels,
        "buildings": buildings,
        "dimensions": dimensions,
        "qa_issues": qa_issues,
        "topo_issues": topo_issues,
        "topo_report": topo_report,
        "stats": {
            "so_to": so_to,
            "parcels": len(parcels),
            "buildings": len(buildings),
            "dimensions": len(dimensions),
            "qa_issues": len(qa_issues),
        },
    }


def build_cadastral_parcels(
    dgn_path: str,
    pol_path: str | None = None,
    min_area: float = 1.0,
    max_area: float = 10000000.0,
    snap_tolerance: float = 0.0,
    boundary_level: int = 10,
    divider_level: int = 13,
    fix_topology: bool = False,
) -> list[dict[str, Any]]:
    """Backward-compatible wrapper returning only the parcels list."""
    dataset = build_cadastral_dataset(
        dgn_path=dgn_path,
        pol_path=pol_path,
        min_area=min_area,
        max_area=max_area,
        snap_tolerance=snap_tolerance,
        boundary_level=boundary_level,
        divider_level=divider_level,
        fix_topology=fix_topology,
    )
    return dataset["parcels"]
