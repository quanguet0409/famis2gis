"""QGIS Processing Provider for famis2gis."""

import os
from qgis.PyQt.QtGui import QIcon
from qgis.core import QgsProcessingProvider

try:
    from .famis2gis_alg import FamisToGisAlgorithm
    from .famis_batch_alg import FamisBatchToGisAlgorithm
    from .famis_export_excel_alg import FamisExportExcelAlgorithm
    from .famis_export_kml_alg import FamisExportKmlAlgorithm
except ImportError:
    from famis2gis_alg import FamisToGisAlgorithm
    from famis_batch_alg import FamisBatchToGisAlgorithm
    from famis_export_excel_alg import FamisExportExcelAlgorithm
    from famis_export_kml_alg import FamisExportKmlAlgorithm


class FamisProvider(QgsProcessingProvider):
    """Processing provider registering all Vietnamese cadastral tools."""

    def loadAlgorithms(self):
        self.addAlgorithm(FamisToGisAlgorithm())
        self.addAlgorithm(FamisBatchToGisAlgorithm())
        self.addAlgorithm(FamisExportExcelAlgorithm())
        self.addAlgorithm(FamisExportKmlAlgorithm())

    def id(self):
        return "famis2gis"

    def name(self):
        return "Famis2GIS (Địa chính VN)"

    def icon(self):
        icon_path = os.path.join(os.path.dirname(__file__), "icon.png")
        if os.path.exists(icon_path):
            return QIcon(icon_path)
        return super().icon()
