"""QGIS Processing Algorithm: Export parcel layer to Excel (.xlsx) or CSV (UTF-8 BOM)."""

import os
import sys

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
    from .famis2gis.exporter import export_to_csv, export_to_excel
else:
    from famis2gis.exporter import export_to_csv, export_to_excel


def _layer_to_parcel_dicts(layer) -> list[dict]:
    field_names = {field.name() for field in layer.fields()}
    records: list[dict] = []
    for feat in layer.getFeatures():
        geom = feat.geometry()
        geom_area = float(geom.area()) if geom and not geom.isEmpty() else 0.0
        records.append(
            {
                "so_to": feat["so_to"] if "so_to" in field_names else 0,
                "so_thua": feat["so_thua"] if "so_thua" in field_names else "",
                "loai_dat": feat["loai_dat"] if "loai_dat" in field_names else "",
                "dien_tich_pl": feat["dien_tich_pl"] if "dien_tich_pl" in field_names else geom_area,
                "dien_tich_geom": feat["dien_tich_geom"] if "dien_tich_geom" in field_names else geom_area,
                "chenh_lech_dt": feat["chenh_lech_dt"] if "chenh_lech_dt" in field_names else 0.0,
                "chu_su_dung": feat["chu_su_dung"] if "chu_su_dung" in field_names else "",
                "dia_chi": feat["dia_chi"] if "dia_chi" in field_names else "",
                "ghi_chu_qa": feat["ghi_chu_qa"] if "ghi_chu_qa" in field_names else "",
            }
        )
    return records


class FamisExportExcelAlgorithm(QgsProcessingAlgorithm):
    INPUT_LAYER = "INPUT_LAYER"
    FORMAT = "FORMAT"
    OUTPUT = "OUTPUT"

    def tr(self, string):
        return string

    def createInstance(self):
        return FamisExportExcelAlgorithm()

    def name(self):
        return "famis_export_excel"

    def displayName(self):
        return self.tr("Xuất bảng kê thửa đất ra Excel / CSV")

    def group(self):
        return self.tr("Địa chính Việt Nam")

    def groupId(self):
        return "vietnam_cadastral"

    def shortHelpString(self):
        return self.tr(
            "Xuất lớp thửa đất địa chính ra file Excel (.xlsx) gồm 2 sheet "
            "(Danh sách thửa đất & Tổng hợp theo loại đất) hoặc CSV UTF-8 BOM."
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
                options=["Excel (.xlsx)", "CSV UTF-8 BOM (.csv)"],
                defaultValue=0,
            )
        )
        self.addParameter(
            QgsProcessingParameterFileDestination(
                self.OUTPUT,
                self.tr("File bảng kê đầu ra"),
                fileFilter="Excel (*.xlsx);;CSV (*.csv)",
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsVectorLayer(parameters, self.INPUT_LAYER, context)
        fmt_idx = self.parameterAsEnum(parameters, self.FORMAT, context)
        output_path = self.parameterAsFileOutput(parameters, self.OUTPUT, context)

        if layer is None or not layer.isValid():
            raise RuntimeError("Lớp thửa đất đầu vào không hợp lệ.")

        parcels = _layer_to_parcel_dicts(layer)
        use_csv = fmt_idx == 1 or output_path.lower().endswith(".csv")
        if use_csv:
            if not output_path.lower().endswith(".csv"):
                output_path = os.path.splitext(output_path)[0] + ".csv"
            export_to_csv(parcels, output_path)
        else:
            if not output_path.lower().endswith(".xlsx"):
                output_path = os.path.splitext(output_path)[0] + ".xlsx"
            export_to_excel(parcels, output_path)

        feedback.pushInfo(f"Đã xuất {len(parcels)} thửa đất ra: {output_path}")
        return {self.OUTPUT: output_path}
