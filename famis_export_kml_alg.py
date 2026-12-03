"""QGIS Processing Algorithm: Export parcel layer to Google Earth KML / KMZ."""

import logging
import os
import sys
from shapely import wkb as shapely_wkb

_module_dir = os.path.dirname(os.path.abspath(__file__))
_has_bundled_core = os.path.isdir(os.path.join(_module_dir, "famis2gis"))
if not _has_bundled_core:
    _parent_dir = os.path.dirname(_module_dir)
    if _parent_dir not in sys.path:
        sys.path.insert(0, _parent_dir)

from qgis.core import (
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFileDestination,
    QgsProcessingParameterVectorLayer,
)

if _has_bundled_core and __package__:
    from .famis2gis.exporter import export_to_kml_kmz
else:
    from famis2gis.exporter import export_to_kml_kmz

logger = logging.getLogger(__name__)


class FamisExportKmlAlgorithm(QgsProcessingAlgorithm):
    INPUT_LAYER = "INPUT_LAYER"
    FORMAT = "FORMAT"
    OUTPUT = "OUTPUT"

    def tr(self, string):
        return string

    def createInstance(self):
        return FamisExportKmlAlgorithm()

    def name(self):
        return "famis_export_kml"

    def displayName(self):
        return self.tr("Xuất lớp thửa đất ra Google Earth (KML / KMZ)")

    def group(self):
        return self.tr("Địa chính Việt Nam")

    def groupId(self):
        return "vietnam_cadastral"

    def shortHelpString(self):
        return self.tr(
            "Tự động chuyển hệ tọa độ từ VN-2000 sang WGS84 và xuất lớp thửa đất "
            "ra file KML hoặc KMZ kèm màu theo loại đất và popup thông tin thửa."
        )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterVectorLayer(
                self.INPUT_LAYER,
                self.tr("Lớp thửa đất đầu vào"),
                types=[QgsProcessing.SourceType.TypeVectorPolygon],
            )
        )
        self.addParameter(
            QgsProcessingParameterEnum(
                self.FORMAT,
                self.tr("Định dạng xuất"),
                options=["KMZ nén (.kmz)", "KML (.kml)"],
                defaultValue=0,
            )
        )
        self.addParameter(
            QgsProcessingParameterFileDestination(
                self.OUTPUT,
                self.tr("File KML / KMZ đầu ra"),
                fileFilter="KMZ (*.kmz);;KML (*.kml)",
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsVectorLayer(parameters, self.INPUT_LAYER, context)
        fmt_idx = self.parameterAsEnum(parameters, self.FORMAT, context)
        output_path = self.parameterAsFileOutput(parameters, self.OUTPUT, context)

        if layer is None or not layer.isValid():
            raise RuntimeError("Lớp thửa đất đầu vào không hợp lệ.")

        source_epsg = 9209
        auth_id = layer.crs().authid()
        if auth_id and "EPSG:" in auth_id:
            try:
                source_epsg = int(auth_id.split(":")[1])
            except ValueError as err:
                logger.debug("Could not parse layer EPSG '%s': %s", auth_id, err)

        field_names = {field.name() for field in layer.fields()}
        parcels: list[dict] = []
        for feat in layer.getFeatures():
            qgeom = feat.geometry()
            if qgeom is None or qgeom.isEmpty():
                continue
            sgeom = shapely_wkb.loads(bytes(qgeom.asWkb()))
            parcels.append(
                {
                    "geometry": sgeom,
                    "so_to": feat["so_to"] if "so_to" in field_names else 0,
                    "so_thua": feat["so_thua"] if "so_thua" in field_names else "",
                    "loai_dat": feat["loai_dat"] if "loai_dat" in field_names else "",
                    "dien_tich_pl": feat["dien_tich_pl"] if "dien_tich_pl" in field_names else sgeom.area,
                    "dien_tich_geom": feat["dien_tich_geom"] if "dien_tich_geom" in field_names else sgeom.area,
                    "chu_su_dung": feat["chu_su_dung"] if "chu_su_dung" in field_names else "",
                    "dia_chi": feat["dia_chi"] if "dia_chi" in field_names else "",
                }
            )

        use_kml = fmt_idx == 1 or output_path.lower().endswith(".kml")
        if use_kml:
            if not output_path.lower().endswith(".kml"):
                output_path = os.path.splitext(output_path)[0] + ".kml"
        else:
            if not output_path.lower().endswith(".kmz"):
                output_path = os.path.splitext(output_path)[0] + ".kmz"

        export_to_kml_kmz(parcels, output_path, source_epsg=source_epsg)
        feedback.pushInfo(f"Đã xuất {len(parcels)} thửa đất (EPSG:{source_epsg} -> WGS84) ra: {output_path}")
        return {self.OUTPUT: output_path}
