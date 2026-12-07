"""GIS exporter for cadastral parcels: exports to GeoPackage (.gpkg) and Shapefile (.shp)."""

import os
from typing import Any
from osgeo import ogr, osr

def get_vn2000_srs(epsg: int = 9210) -> osr.SpatialReference:
    """Create a SpatialReference for VN-2000."""
    srs = osr.SpatialReference()
    # Try EPSG first
    res = srs.ImportFromEPSG(epsg)
    if res != 0:
        # Fallback to PROJ string for VN-2000 TM-3 Hung Yen (105.5 E)
        proj_str = (
            "+proj=tmerc +lat_0=0 +lon_0=105.5 +k=0.9999 +x_0=500000 +y_0=0 "
            "+ellps=WGS84 +towgs84=-191.90441429,-39.30318279,-111.45032835,"
            "-0.00928836,0.01975479,-0.00427372,0.252906278 +units=m +no_defs"
        )
        srs.ImportFromProj4(proj_str)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return srs

def export_to_gpkg(
    parcels: list[dict[str, Any]],
    output_path: str,
    layer_name: str = "parcels",
    epsg: int = 9210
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
    layer = ds.CreateLayer(layer_name, srs, ogr.wkbMultiPolygon, options=["ENCODING=UTF-8"])

    # Define fields
    fields = [
        ("so_to", ogr.OFTInteger),
        ("so_thua", ogr.OFTString),
        ("dien_tich_pl", ogr.OFTReal),
        ("dien_tich_geom", ogr.OFTReal),
        ("loai_dat", ogr.OFTString),
        ("chu_su_dung", ogr.OFTString),
        ("dia_chi", ogr.OFTString),
    ]

    for name, ftype in fields:
        field_defn = ogr.FieldDefn(name, ftype)
        if ftype == ogr.OFTString:
            field_defn.SetWidth(254)
        layer.CreateField(field_defn)

    layer_defn = layer.GetLayerDefn()

    for p in parcels:
        geom = p["geometry"]
        if geom is None or geom.is_empty:
            continue

        feat = ogr.Feature(layer_defn)
        feat.SetField("so_to", int(p.get("so_to", 0)))
        feat.SetField("so_thua", str(p.get("so_thua") or ""))
        feat.SetField("dien_tich_pl", float(p.get("dien_tich_pl") or 0.0))
        feat.SetField("dien_tich_geom", float(p.get("dien_tich_geom") or 0.0))
        feat.SetField("loai_dat", str(p.get("loai_dat") or ""))
        feat.SetField("chu_su_dung", str(p.get("chu_su_dung") or ""))
        feat.SetField("dia_chi", str(p.get("dia_chi") or ""))

        # Convert shapely geometry to OGR geometry via WKB
        ogr_geom = ogr.CreateGeometryFromWkb(geom.wkb)
        if ogr_geom.GetGeometryType() == ogr.wkbPolygon:
            # Wrap as multi-polygon
            multi = ogr.Geometry(ogr.wkbMultiPolygon)
            multi.AddGeometry(ogr_geom)
            feat.SetGeometry(multi)
        else:
            feat.SetGeometry(ogr_geom)

        layer.CreateFeature(feat)
        feat = None

    ds = None
    return output_path

def export_to_shp(
    parcels: list[dict[str, Any]],
    output_path: str,
    epsg: int = 9210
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
