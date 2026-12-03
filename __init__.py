"""QGIS Plugin entry point for famis2gis."""

import os

# Avoid lxml/libxml2 DLL conflict inside QGIS Windows Python when GDAL is loaded
os.environ.setdefault("OPENPYXL_LXML", "False")


def classFactory(iface):
    """Load Famis2GisPlugin class from plugin module."""
    from .plugin import Famis2GisPlugin

    return Famis2GisPlugin(iface)
