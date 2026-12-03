"""GIS exporter for cadastral parcels: exports to GeoPackage (.gpkg) and Shapefile (.shp)."""

import csv
import html
import os
import zipfile
from collections import defaultdict
from typing import Any
from osgeo import ogr, osr


def _xml_escape(text: str) -> str:
    return html.escape(str(text), quote=True)

from famis2gis.vn2000 import get_vn2000_srs


def _write_polygon_layer(
    ds: Any,
    layer_name: str,
    srs: osr.SpatialReference,
    records: list[dict[str, Any]],
    fields: list[tuple[str, int]],
) -> None:
    layer = ds.CreateLayer(layer_name, srs, ogr.wkbMultiPolygon, options=["ENCODING=UTF-8"])
    for name, ftype in fields:
        field_defn = ogr.FieldDefn(name, ftype)
        if ftype == ogr.OFTString:
            field_defn.SetWidth(254)
        layer.CreateField(field_defn)

    layer_defn = layer.GetLayerDefn()
    for rec in records:
        geom = rec.get("geometry")
        if geom is None or geom.is_empty:
            continue
        feat = ogr.Feature(layer_defn)
        for name, ftype in fields:
            val = rec.get(name)
            if ftype == ogr.OFTInteger:
                feat.SetField(name, int(val or 0))
            elif ftype == ogr.OFTReal:
                feat.SetField(name, float(val or 0.0))
            else:
                feat.SetField(name, str(val or ""))

        ogr_geom = ogr.CreateGeometryFromWkb(geom.wkb)
        if ogr_geom.GetGeometryType() == ogr.wkbPolygon:
            multi = ogr.Geometry(ogr.wkbMultiPolygon)
            multi.AddGeometry(ogr_geom)
            feat.SetGeometry(multi)
        else:
            feat.SetGeometry(ogr_geom)
        layer.CreateFeature(feat)
        feat = None


def _write_point_layer(
    ds: Any,
    layer_name: str,
    srs: osr.SpatialReference,
    records: list[dict[str, Any]],
    fields: list[tuple[str, int]],
) -> None:
    layer = ds.CreateLayer(layer_name, srs, ogr.wkbPoint, options=["ENCODING=UTF-8"])
    for name, ftype in fields:
        field_defn = ogr.FieldDefn(name, ftype)
        if ftype == ogr.OFTString:
            field_defn.SetWidth(254)
        layer.CreateField(field_defn)

    layer_defn = layer.GetLayerDefn()
    for rec in records:
        geom = rec.get("geometry")
        if geom is None or geom.is_empty:
            continue
        feat = ogr.Feature(layer_defn)
        for name, ftype in fields:
            val = rec.get(name)
            if ftype == ogr.OFTInteger:
                feat.SetField(name, int(val or 0))
            elif ftype == ogr.OFTReal:
                feat.SetField(name, float(val or 0.0))
            else:
                feat.SetField(name, str(val or ""))
        ogr_geom = ogr.CreateGeometryFromWkb(geom.wkb)
        feat.SetGeometry(ogr_geom)
        layer.CreateFeature(feat)
        feat = None


PARCEL_GPKG_FIELDS = [
    ("so_to", ogr.OFTInteger),
    ("so_thua", ogr.OFTString),
    ("dien_tich_pl", ogr.OFTReal),
    ("dien_tich_geom", ogr.OFTReal),
    ("chenh_lech_dt", ogr.OFTReal),
    ("loai_dat", ogr.OFTString),
    ("chu_su_dung", ogr.OFTString),
    ("dia_chi", ogr.OFTString),
    ("ghi_chu_qa", ogr.OFTString),
]


def export_to_gpkg(
    parcels: list[dict[str, Any]],
    output_path: str,
    layer_name: str = "parcels",
    epsg: int = 9209
) -> str:
    """Export parcel records to GeoPackage file."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    driver = ogr.GetDriverByName("GPKG")
    if os.path.exists(output_path):
        driver.DeleteDataSource(output_path)

    ds = driver.CreateDataSource(output_path)
    if ds is None:
        raise RuntimeError(f"Could not create GeoPackage: {output_path}")

    srs = get_vn2000_srs(epsg)
    _write_polygon_layer(ds, layer_name, srs, parcels, PARCEL_GPKG_FIELDS)
    ds = None
    return output_path


def export_dataset_to_gpkg(
    dataset: dict[str, Any],
    output_path: str,
    epsg: int = 9209,
    include_aux: bool = True,
    include_qa: bool = True,
) -> str:
    """Export full cadastral dataset (parcels, buildings, dimensions, qa_issues) to GeoPackage."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    driver = ogr.GetDriverByName("GPKG")
    if os.path.exists(output_path):
        driver.DeleteDataSource(output_path)

    ds = driver.CreateDataSource(output_path)
    if ds is None:
        raise RuntimeError(f"Could not create GeoPackage: {output_path}")

    srs = get_vn2000_srs(epsg)
    _write_polygon_layer(ds, "parcels", srs, dataset.get("parcels", []), PARCEL_GPKG_FIELDS)

    if include_aux:
        _write_polygon_layer(
            ds,
            "buildings",
            srs,
            dataset.get("buildings", []),
            [
                ("so_to", ogr.OFTInteger),
                ("so_thua", ogr.OFTString),
                ("ket_cau", ogr.OFTString),
                ("dien_tich", ogr.OFTReal),
            ],
        )
        _write_point_layer(
            ds,
            "dimensions",
            srs,
            dataset.get("dimensions", []),
            [
                ("so_to", ogr.OFTInteger),
                ("gia_tri", ogr.OFTReal),
                ("nhan", ogr.OFTString),
            ],
        )

    if include_qa:
        _write_point_layer(
            ds,
            "qa_issues",
            srs,
            dataset.get("qa_issues", []),
            [
                ("so_to", ogr.OFTInteger),
                ("so_thua", ogr.OFTString),
                ("loai_loi", ogr.OFTString),
                ("muc_do", ogr.OFTString),
                ("mo_ta", ogr.OFTString),
            ],
        )

    ds = None
    return output_path


def export_to_excel(parcels: list[dict[str, Any]], output_path: str) -> str:
    """Export parcel records to Excel (.xlsx) with detail and land-use summary sheets."""
    os.environ.setdefault("OPENPYXL_LXML", "False")
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    wb = openpyxl.Workbook()

    ws1 = wb.active
    ws1.title = "Danh sach thua dat"
    headers1 = [
        "Số tờ",
        "Số thửa",
        "Loại đất",
        "DT Pháp lý (m²)",
        "DT Hình học (m²)",
        "Chênh lệch (%)",
        "Chủ sử dụng",
        "Địa chỉ",
        "Ghi chú QA",
    ]
    ws1.append(headers1)

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    for col_idx in range(1, len(headers1) + 1):
        cell = ws1.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    summary: dict[str, dict[str, float]] = defaultdict(lambda: {"count": 0, "pl": 0.0, "geom": 0.0})

    for p in parcels:
        dt_pl = float(p.get("dien_tich_pl") or 0.0)
        dt_geom = float(p.get("dien_tich_geom") or 0.0)
        diff_pct = float(p.get("chenh_lech_dt") or 0.0)
        loai_dat = str(p.get("loai_dat") or "").strip()
        row_vals = [
            int(p.get("so_to") or 0),
            str(p.get("so_thua") or ""),
            loai_dat,
            dt_pl,
            dt_geom,
            diff_pct,
            str(p.get("chu_su_dung") or ""),
            str(p.get("dia_chi") or ""),
            str(p.get("ghi_chu_qa") or ""),
        ]
        ws1.append(row_vals)
        r_idx = ws1.max_row
        ws1.cell(row=r_idx, column=4).number_format = "#,##0.00"
        ws1.cell(row=r_idx, column=5).number_format = "#,##0.00"
        ws1.cell(row=r_idx, column=6).number_format = "0.00"

        key = loai_dat or "Chưa phân loại"
        summary[key]["count"] += 1
        summary[key]["pl"] += dt_pl
        summary[key]["geom"] += dt_geom

    ws1.freeze_panes = "A2"
    for col in ws1.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws1.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 45)

    ws2 = wb.create_sheet(title="Tong hop loai dat")
    headers2 = ["Loại đất", "Số lượng thửa", "Tổng DT Pháp lý (m²)", "Tổng DT Hình học (m²)"]
    ws2.append(headers2)
    for col_idx in range(1, len(headers2) + 1):
        cell = ws2.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    total_count = 0
    total_pl = 0.0
    total_geom = 0.0
    for key in sorted(summary.keys()):
        item = summary[key]
        cnt = int(item["count"])
        pl_sum = round(item["pl"], 2)
        geom_sum = round(item["geom"], 2)
        ws2.append([key, cnt, pl_sum, geom_sum])
        r_idx = ws2.max_row
        ws2.cell(row=r_idx, column=3).number_format = "#,##0.00"
        ws2.cell(row=r_idx, column=4).number_format = "#,##0.00"
        total_count += cnt
        total_pl += pl_sum
        total_geom += geom_sum

    ws2.append(["TỔNG CỘNG", total_count, round(total_pl, 2), round(total_geom, 2)])
    tot_row = ws2.max_row
    for col_idx in range(1, 5):
        ws2.cell(row=tot_row, column=col_idx).font = Font(bold=True)
    ws2.cell(row=tot_row, column=3).number_format = "#,##0.00"
    ws2.cell(row=tot_row, column=4).number_format = "#,##0.00"
    ws2.freeze_panes = "A2"
    for col in ws2.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=12)
        ws2.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 14), 35)

    wb.save(output_path)
    return output_path


def export_to_csv(parcels: list[dict[str, Any]], output_path: str) -> str:
    """Export parcel records to UTF-8 BOM CSV for direct Excel opening."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    fieldnames = [
        "so_to",
        "so_thua",
        "loai_dat",
        "dien_tich_pl",
        "dien_tich_geom",
        "chenh_lech_dt",
        "chu_su_dung",
        "dia_chi",
        "ghi_chu_qa",
    ]
    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fieldnames)
        for p in parcels:
            writer.writerow([
                int(p.get("so_to") or 0),
                str(p.get("so_thua") or ""),
                str(p.get("loai_dat") or ""),
                float(p.get("dien_tich_pl") or 0.0),
                float(p.get("dien_tich_geom") or 0.0),
                float(p.get("chenh_lech_dt") or 0.0),
                str(p.get("chu_su_dung") or ""),
                str(p.get("dia_chi") or ""),
                str(p.get("ghi_chu_qa") or ""),
            ])
    return output_path


# KML colors in aabbggrr format
_KML_LAND_COLORS: dict[str, str] = {
    "ONT": "809ae8fe",
    "ODT": "80628dfc",
    "LUC": "80a5c266",
    "LUK": "80a5c266",
    "CLN": "8054d8a6",
    "BHK": "8080d9a6",
    "RSX": "80409933",
    "RPH": "80338022",
    "DGT": "808080ff",
    "SON": "80ffaa44",
    "NTS": "80e0c060",
}


def _ring_to_kml_coords(ring: ogr.Geometry) -> str:
    pts = []
    for idx in range(ring.GetPointCount()):
        lon, lat, _ = ring.GetPoint(idx)
        pts.append(f"{lon:.7f},{lat:.7f},0")
    return " ".join(pts)


def _ogr_polygon_to_kml(poly: ogr.Geometry) -> str:
    ring_count = poly.GetGeometryCount()
    if ring_count == 0:
        return ""
    outer = _ring_to_kml_coords(poly.GetGeometryRef(0))
    parts = [
        "<Polygon><outerBoundaryIs><LinearRing>"
        f"<coordinates>{outer}</coordinates>"
        "</LinearRing></outerBoundaryIs>"
    ]
    for idx in range(1, ring_count):
        inner = _ring_to_kml_coords(poly.GetGeometryRef(idx))
        parts.append(
            "<innerBoundaryIs><LinearRing>"
            f"<coordinates>{inner}</coordinates>"
            "</LinearRing></innerBoundaryIs>"
        )
    parts.append("</Polygon>")
    return "".join(parts)


def _ogr_geom_to_kml(geom: ogr.Geometry) -> str:
    gtype = ogr.GT_Flatten(geom.GetGeometryType())
    if gtype == ogr.wkbPolygon:
        return _ogr_polygon_to_kml(geom)
    if gtype == ogr.wkbMultiPolygon:
        sub = [_ogr_polygon_to_kml(geom.GetGeometryRef(i)) for i in range(geom.GetGeometryCount())]
        return "<MultiGeometry>" + "".join(sub) + "</MultiGeometry>"
    return ""


def export_to_kml_kmz(
    parcels: list[dict[str, Any]],
    output_path: str,
    source_epsg: int = 9209,
) -> str:
    """Export parcels to WGS84 KML or KMZ with land-use styles and HTML popups."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    src_srs = get_vn2000_srs(source_epsg)
    dst_srs = osr.SpatialReference()
    dst_srs.ImportFromEPSG(4326)
    dst_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ct = osr.CoordinateTransformation(src_srs, dst_srs)

    styles_xml = [
        '<Style id="style_DEFAULT">'
        '<LineStyle><color>ff0000ff</color><width>1.5</width></LineStyle>'
        '<PolyStyle><color>66cccccc</color></PolyStyle>'
        '</Style>'
    ]
    for code, kml_color in _KML_LAND_COLORS.items():
        styles_xml.append(
            f'<Style id="style_{code}">'
            '<LineStyle><color>ff2222cc</color><width>1.5</width></LineStyle>'
            f'<PolyStyle><color>{kml_color}</color></PolyStyle>'
            '</Style>'
        )

    placemarks: list[str] = []
    for p in parcels:
        geom = p.get("geometry")
        if geom is None or geom.is_empty:
            continue
        ogr_geom = ogr.CreateGeometryFromWkb(geom.wkb)
        ogr_geom.Transform(ct)
        kml_geom = _ogr_geom_to_kml(ogr_geom)
        if not kml_geom:
            continue

        so_to = int(p.get("so_to") or 0)
        so_thua = str(p.get("so_thua") or "")
        loai_dat = str(p.get("loai_dat") or "").upper()
        dt_pl = float(p.get("dien_tich_pl") or 0.0)
        dt_geom = float(p.get("dien_tich_geom") or 0.0)
        chu = str(p.get("chu_su_dung") or "")
        dia_chi = str(p.get("dia_chi") or "")

        style_id = f"style_{loai_dat}" if loai_dat in _KML_LAND_COLORS else "style_DEFAULT"
        title = f"Thửa {so_thua or '?'}"
        if chu:
            title = f"{title} - {chu}"

        popup_html = (
            "<table border='1' cellpadding='4' cellspacing='0'>"
            f"<tr><td><b>Số tờ</b></td><td>{so_to}</td></tr>"
            f"<tr><td><b>Số thửa</b></td><td>{html.escape(so_thua)}</td></tr>"
            f"<tr><td><b>Loại đất</b></td><td>{html.escape(loai_dat)}</td></tr>"
            f"<tr><td><b>DT Pháp lý</b></td><td>{dt_pl:.2f} m²</td></tr>"
            f"<tr><td><b>DT Hình học</b></td><td>{dt_geom:.2f} m²</td></tr>"
            f"<tr><td><b>Chủ sử dụng</b></td><td>{html.escape(chu)}</td></tr>"
            f"<tr><td><b>Địa chỉ</b></td><td>{html.escape(dia_chi)}</td></tr>"
            "</table>"
        )

        placemarks.append(
            "<Placemark>"
            f"<name>{_xml_escape(title)}</name>"
            f"<styleUrl>#{style_id}</styleUrl>"
            f"<description>{_xml_escape(popup_html)}</description>"
            f"{kml_geom}"
            "</Placemark>"
        )

    kml_doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2">\n'
        "<Document>\n"
        "<name>Famis Cadastral Parcels</name>\n"
        + "\n".join(styles_xml)
        + "\n"
        + "\n".join(placemarks)
        + "\n</Document>\n</kml>\n"
    )

    if output_path.lower().endswith(".kmz"):
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("doc.kml", kml_doc.encode("utf-8"))
    else:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(kml_doc)

    return output_path

def export_to_shp(
    parcels: list[dict[str, Any]],
    output_path: str,
    epsg: int = 9209
) -> str:
    """Export parcel records to ESRI Shapefile."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    
    driver = ogr.GetDriverByName("ESRI Shapefile")
    if os.path.exists(output_path):
        driver.DeleteDataSource(output_path)

    ds = driver.CreateDataSource(output_path)
    if ds is None:
        raise RuntimeError(f"Could not create Shapefile: {output_path}")

    srs = get_vn2000_srs(epsg)
    layer = ds.CreateLayer("parcels", srs, ogr.wkbPolygon, options=["ENCODING=UTF-8"])

    # Shapefile fields (truncated to <= 10 characters)
    fields = [
        ("so_to", ogr.OFTInteger),
        ("so_thua", ogr.OFTString),
        ("dt_phap_ly", ogr.OFTReal),
        ("dt_hinhhoc", ogr.OFTReal),
        ("loai_dat", ogr.OFTString),
        ("chu_su_dun", ogr.OFTString),
        ("dia_chi", ogr.OFTString),
    ]

    for name, ftype in fields:
        field_defn = ogr.FieldDefn(name, ftype)
        if ftype == ogr.OFTString:
            field_defn.SetWidth(100)
        layer.CreateField(field_defn)

    layer_defn = layer.GetLayerDefn()

    for p in parcels:
        geom = p["geometry"]
        if geom is None or geom.is_empty:
            continue

        feat = ogr.Feature(layer_defn)
        feat.SetField("so_to", int(p.get("so_to", 0)))
        feat.SetField("so_thua", str(p.get("so_thua") or ""))
        feat.SetField("dt_phap_ly", float(p.get("dien_tich_pl") or 0.0))
        feat.SetField("dt_hinhhoc", float(p.get("dien_tich_geom") or 0.0))
        feat.SetField("loai_dat", str(p.get("loai_dat") or ""))
        feat.SetField("chu_su_dun", str(p.get("chu_su_dung") or ""))
        feat.SetField("dia_chi", str(p.get("dia_chi") or ""))

        ogr_geom = ogr.CreateGeometryFromWkb(geom.wkb)
        feat.SetGeometry(ogr_geom)
        layer.CreateFeature(feat)
        feat = None

    ds = None
    return output_path
