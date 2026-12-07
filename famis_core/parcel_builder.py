"""Cadastral parcel builder: polygonizes boundary lines, associates parcel labels and POL owners."""

import os
import re
import logging
from typing import Any
from shapely.ops import polygonize, unary_union
from shapely.geometry import Polygon, MultiPolygon, Point, box

from .dgn_extractor import extract_dgn_elements
from .pol_reader import read_pol_file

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
        except ValueError:
            pass
        return so_thua, dt, loai_dat

    # Pattern: [SO_THUA] / [AREA] [LAND_USE]
    m2 = re.search(r"(\d+)\s*\/\s*([\d\.,]+)(?:\s+([A-Za-z]{2,4}))?", text)
    if m2:
        so_thua = m2.group(1)
        try:
            dt = float(m2.group(2).replace(",", "."))
        except ValueError:
            pass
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

def build_cadastral_parcels(
    dgn_path: str,
    pol_path: str | None = None,
    min_area: float = 1.0,
    max_area: float = 10000000.0,
    snap_tolerance: float = 0.0,
    boundary_level: int = 10,
    divider_level: int = 13,
) -> list[dict[str, Any]]:
    """
    Polygonize boundary lines and associate labels and owner records.
    Returns list of parcel dicts:
        {
            'geometry': Polygon,
            'so_to': int,
            'so_thua': str | None,
            'dien_tich_pl': float,
            'dien_tich_geom': float,
            'loai_dat': str,
            'chu_su_dung': str,
            'dia_chi': str
        }
    """
    if not os.path.exists(dgn_path):
        raise FileNotFoundError(f"DGN file not found: {dgn_path}")

    so_to = extract_sheet_number(os.path.basename(dgn_path))

    elements = extract_dgn_elements(
        dgn_path,
        boundary_level=boundary_level,
        divider_level=divider_level
    )
    boundary_lines = elements["boundary_lines"]
    divider_lines = elements["divider_lines"]
    labels = elements["labels"]

    # Read POL records if provided or if corresponding file exists
    pol_records = []
    if pol_path and os.path.exists(pol_path):
        pol_records = read_pol_file(pol_path)
    else:
        # Check if a sibling .pol file exists
        base, _ = os.path.splitext(dgn_path)
        auto_pol = base + ".pol"
        if not os.path.exists(auto_pol):
            auto_pol = base + ".POL"
        if os.path.exists(auto_pol):
            pol_records = read_pol_file(auto_pol)

    if not boundary_lines:
        return []

    # Node lines and polygonize
    noded = unary_union(boundary_lines)
    if snap_tolerance > 0:
        try:
            import shapely
            noded = shapely.snap(noded, noded, snap_tolerance)
        except (AttributeError, ValueError, TypeError) as err:
            logger.debug("Shapely snapping skipped: %s", err)
    raw_polys = list(polygonize(noded))

    parcels = []
    used_pol_indices = set()

    for poly in raw_polys:
        area_geom = round(poly.area, 2)
        if area_geom < min_area or area_geom > max_area:
            continue

        # Spatial query labels inside polygon
        poly_labels = [lbl for lbl in labels if poly.contains(lbl["point"])]
        
        # Spatial query dividers inside polygon
        poly_dividers = [d for d in divider_lines if poly.intersects(d)]

        so_thua = None
        dien_tich_label = 0.0
        loai_dat = ""

        # Check composite labels first (e.g. ONT 60 / 262.0)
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
            # Use centroid Y of the first divider line
            div_y = poly_dividers[0].centroid.y

            above_labels = [lbl for lbl in poly_labels if lbl["point"].y >= div_y]
            below_labels = [lbl for lbl in poly_labels if lbl["point"].y < div_y]

            # Label above divider line is parcel number
            for lbl in above_labels:
                txt = lbl["text"].strip()
                txt_lower = txt.lower()
                if txt_lower in ("g", "b", "t", "b2", "b3", "g1", "g2"):
                    continue
                if any(txt_lower.startswith(kw) for kw in ("đường", "sông", "mương", "ngõ", "kênh", "rãnh", "suối", "xã", "thôn", "khu")):
                    if not loai_dat:
                        loai_dat = "DGT" if "đường" in txt_lower or "ngõ" in txt_lower else "SON"
                    continue
                if txt.isdigit():
                    so_thua = txt
                    break
                elif not so_thua:
                    so_thua = txt

            # Labels below divider line are area and/or land use
            for lbl in below_labels:
                txt = lbl["text"].strip().upper()
                parts = txt.split()
                for p in parts:
                    clean_p = p.replace(",", ".")
                    try:
                        val = float(clean_p)
                        if val > 0 and dien_tich_label == 0.0:
                            dien_tich_label = val
                    except ValueError:
                        if p in LAND_USE_CODES and not loai_dat:
                            loai_dat = p
        elif not so_thua:
            # Heuristic without divider line
            for lbl in poly_labels:
                txt = lbl["text"].strip()
                txt_lower = txt.lower()
                if txt_lower in ("g", "b", "t", "b2", "b3", "g1", "g2"):
                    continue
                if any(txt_lower.startswith(kw) for kw in ("đường", "sông", "mương", "ngõ", "kênh", "rãnh", "suối", "xã", "thôn", "khu")):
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
                    except ValueError:
                        upper_txt = txt.upper()
                        if upper_txt in LAND_USE_CODES and not loai_dat:
                            loai_dat = upper_txt

        # Match with POL records
        chu_su_dung = ""
        dia_chi = ""
        dien_tich_pol = 0.0

        if pol_records:
            # First priority: centroid inside poly
            matched_rec = None
            for idx, rec in enumerate(pol_records):
                if idx in used_pol_indices:
                    continue
                c_pt = Point(rec["centroid"])
                if poly.contains(c_pt):
                    matched_rec = rec
                    used_pol_indices.add(idx)
                    break
                elif poly.distance(c_pt) < 0.5:
                    # Guard against stealing: area must be comparable
                    if rec["dien_tich_pl"] > 0:
                        ratio = rec["dien_tich_pl"] / area_geom
                        if 0.5 <= ratio <= 2.0:
                            matched_rec = rec
                            used_pol_indices.add(idx)
                            break
            
            # Second priority: bbox intersection overlap
            if not matched_rec:
                for idx, rec in enumerate(pol_records):
                    if idx in used_pol_indices:
                        continue
                    b = rec["bbox"]
                    if b[2] > b[0] and b[3] > b[1]:
                        rec_box = box(b[0], b[1], b[2], b[3])
                        if poly.intersects(rec_box):
                            inter = poly.intersection(rec_box).area
                            if inter / poly.area > 0.4:
                                matched_rec = rec
                                used_pol_indices.add(idx)
                                break

            if matched_rec:
                chu_su_dung = matched_rec["chu_su_dung"]
                dia_chi = matched_rec["dia_chi"]
                dien_tich_pol = matched_rec["dien_tich_pl"]

        final_dien_tich_pl = dien_tich_pol if dien_tich_pol > 0 else dien_tich_label

        parcels.append({
            "geometry": poly,
            "so_to": so_to,
            "so_thua": so_thua,
            "dien_tich_pl": final_dien_tich_pl,
            "dien_tich_geom": area_geom,
            "loai_dat": loai_dat,
            "chu_su_dung": chu_su_dung,
            "dia_chi": dia_chi,
        })

    return parcels
