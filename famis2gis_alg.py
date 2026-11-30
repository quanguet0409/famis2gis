"""QGIS Processing Algorithm: Famis DGN & POL to GIS Parcels."""

import os
import sys

# Ensure famis2gis module is reachable
_module_dir = os.path.dirname(os.path.abspath(__file__))
if _module_dir not in sys.path:
    sys.path.insert(0, _module_dir)

from qgis.core import (
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingParameterFile,
    QgsProcessingParameterCrs,
    QgsProcessingParameterVectorDestination,
    QgsProcessingOutputString,
    QgsCoordinateReferenceSystem,
    QgsMessageLog,
    Qgis
)

from famis2gis.parcel_builder import build_cadastral_parcels
from famis2gis.exporter import export_to_gpkg

class FamisToGisAlgorithm(QgsProcessingAlgorithm):
    INPUT_DGN = 'INPUT_DGN'
    INPUT_POL = 'INPUT_POL'
    CRS = 'CRS'
    OUTPUT = 'OUTPUT'

    def tr(self, string):
        return string

    def createInstance(self):
        return FamisToGisAlgorithm()

    def name(self):
        return 'famis_to_gis'

    def displayName(self):
        return self.tr('Chuyển đổi Famis DGN/POL sang GIS (Thửa đất)')

    def group(self):
        return self.tr('Địa chính Việt Nam')

    def groupId(self):
        return 'vietnam_cadastral'

    def shortHelpString(self):
        return self.tr(
            "Thuật toán tự động đọc file bản đồ địa chính MicroStation Famis (DGN v7/v8) "
            "và file topology (.POL), đóng vùng polygon ranh thửa đất, spatial join nhãn thửa "
            "(số thửa, diện tích, loại đất), giải mã TCVN3 tên chủ sử dụng đất, và xuất ra file GeoPackage chuẩn VN-2000."
        )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFile(
                self.INPUT_DGN,
                self.tr('File bản đồ DGN (v7/v8)'),
                behavior=QgsProcessingParameterFile.File,
                fileFilter='MicroStation DGN (*.dgn *.DGN)'
            )
        )

        self.addParameter(
            QgsProcessingParameterFile(
                self.INPUT_POL,
                self.tr('File topology Famis (.POL) (tùy chọn)'),
                behavior=QgsProcessingParameterFile.File,
                fileFilter='Famis Topology (*.pol *.POL)',
                optional=True
            )
        )

        self.addParameter(
            QgsProcessingParameterCrs(
                self.CRS,
                self.tr('Hệ tọa độ VN-2000'),
                defaultValue='EPSG:9210'
            )
        )

        self.addParameter(
            QgsProcessingParameterVectorDestination(
                self.OUTPUT,
                self.tr('Lớp thửa đất đầu ra (GeoPackage)'),
                QgsProcessing.TypeVectorPolygon
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        dgn_path = self.parameterAsFile(parameters, self.INPUT_DGN, context)
        pol_path = self.parameterAsFile(parameters, self.INPUT_POL, context)
        crs = self.parameterAsCrs(parameters, self.CRS, context)
        output_path = self.parameterAsOutputLayer(parameters, self.OUTPUT, context)

        if not os.path.exists(dgn_path):
            raise RuntimeError(f"File DGN không tồn tại: {dgn_path}")

        feedback.pushInfo(f"Đang đọc và xử lý file DGN: {dgn_path}")
        if pol_path and os.path.exists(pol_path):
            feedback.pushInfo(f"Đọc dữ liệu chủ sử dụng từ POL: {pol_path}")

        # Extract EPSG number
        auth_id = crs.authid()
        epsg = 9210
        if auth_id and "EPSG:" in auth_id:
            try:
                epsg = int(auth_id.split(":")[1])
            except ValueError:
                pass

        parcels = build_cadastral_parcels(dgn_path, pol_path=pol_path)
        feedback.pushInfo(f"Đã tạo thành công {len(parcels)} thửa đất.")

        export_to_gpkg(parcels, output_path, epsg=epsg)
        feedback.pushInfo(f"Đã xuất GeoPackage: {output_path}")

        return {self.OUTPUT: output_path}
