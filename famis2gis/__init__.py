"""famis2gis: DGN/Famis Vietnam Cadastral to GIS conversion toolkit."""

import os

# Avoid lxml/libxml2 DLL conflict inside QGIS Windows Python when GDAL is loaded
os.environ.setdefault("OPENPYXL_LXML", "False")

__version__ = "1.1.1"
