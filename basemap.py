"""XYZ Basemap loader for cadastral verification in QGIS."""

from typing import Any
from urllib.parse import quote

from qgis.core import (
    Qgis,
    QgsCoordinateTransform,
    QgsMapLayer,
    QgsMessageLog,
    QgsProject,
    QgsRasterLayer,
)

BASEMAP_SOURCES: list[dict[str, str]] = [
    {
        "key": "google_satellite",
        "name": "Google Satellite",
        "url": "https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}",
    },
    {
        "key": "google_hybrid",
        "name": "Google Hybrid",
        "url": "https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}",
    },
    {
        "key": "google_maps",
        "name": "Google Maps",
        "url": "https://mt1.google.com/vt/lyrs=m&x={x}&y={y}&z={z}",
    },
    {
        "key": "osm",
        "name": "OpenStreetMap",
        "url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    },
    {
        "key": "esri_imagery",
        "name": "Esri World Imagery",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    },
]


def build_xyz_uri(url: str, zmin: int = 0, zmax: int = 20) -> str:
    """Build QGIS WMS/XYZ provider URI string."""
    encoded_url = quote(url, safe="")
    return f"type=xyz&url={encoded_url}&zmin={int(zmin)}&zmax={int(zmax)}"


def add_basemap(
    iface: Any,
    key: str,
    zoom_to_layer: QgsMapLayer | None = None,
) -> QgsRasterLayer | None:
    """Add an XYZ basemap layer at the bottom of the QGIS layer tree."""
    source = next((item for item in BASEMAP_SOURCES if item["key"] == key), None)
    if source is None:
        QgsMessageLog.logMessage(f"Không tìm thấy nguồn basemap: {key}", "Famis2GIS", Qgis.MessageLevel.Warning)
        return None

    uri = build_xyz_uri(source["url"], zmin=0, zmax=20)
    layer = QgsRasterLayer(uri, source["name"], "wms")
    if not layer.isValid():
        QgsMessageLog.logMessage(
            f"Không thể nạp basemap {source['name']} (kiểm tra kết nối mạng).",
            "Famis2GIS",
            Qgis.MessageLevel.Warning,
        )
        return None

    project = QgsProject.instance()
    project.addMapLayer(layer, False)
    project.layerTreeRoot().insertLayer(-1, layer)

    if zoom_to_layer is not None and iface is not None and hasattr(iface, "mapCanvas"):
        canvas = iface.mapCanvas()
        if canvas is not None:
            extent = zoom_to_layer.extent()
            if not extent.isEmpty():
                src_crs = zoom_to_layer.crs()
                dst_crs = project.crs()
                if src_crs.isValid() and dst_crs.isValid() and src_crs != dst_crs:
                    xform = QgsCoordinateTransform(src_crs, dst_crs, project)
                    extent = xform.transformBoundingBox(extent)
                canvas.setExtent(extent)
                canvas.refresh()

    return layer
