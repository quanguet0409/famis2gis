"""QGIS Processing Algorithm: Single Famis DGN & POL sheet to GIS."""

import logging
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
    QgsProcessingContext,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterCrs,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFile,
    QgsProcessingParameterNumber,
    QgsProcessingParameterVectorDestination,
    QgsVectorLayer,
)

if _has_bundled_core and __package__:
    from .famis2gis.exporter import (
        export_dataset_to_gpkg,
        export_to_gpkg,
        export_topology_issues_to_gpkg,
        export_topology_report_excel,
        export_topology_report_html,
    )
    from .famis2gis.parcel_builder import build_cadastral_dataset
    from .famis2gis.vn2000 import get_province_labels, resolve_vn2000_epsg
else:
    from famis2gis.exporter import (
        export_dataset_to_gpkg,
        export_to_gpkg,
        export_topology_issues_to_gpkg,
        export_topology_report_excel,
        export_topology_report_html,
    )
    from famis2gis.parcel_builder import build_cadastral_dataset
    from famis2gis.vn2000 import get_province_labels, resolve_vn2000_epsg

from .famis_check_topology_alg import style_and_register_topo_gpkg
from .qml_style import (
    apply_buildings_style,
    apply_cadastral_style,
    apply_dimensions_style,
    apply_qa_style,
    persist_layer_style,
)

logger = logging.getLogger(__name__)


def _extract_epsg_from_crs(crs) -> int | None:
    if crs is None or not crs.isValid():
        return None
    auth_id = crs.authid()
    if auth_id and "EPSG:" in auth_id:
        try:
            return int(auth_id.split(":")[1])
        except ValueError as err:
            logger.debug("Could not parse EPSG from authid '%s': %s", auth_id, err)
    return None


def _style_and_register_gpkg_layers(
    gpkg_path: str,
    include_aux: bool,
    include_qa: bool,
    has_qa: bool,
    apply_style: bool,
    context: QgsProcessingContext,
    register_parcels: bool = False,
) -> None:
    if not gpkg_path.lower().endswith(".gpkg"):
        return

    qml_sidecar = os.path.splitext(gpkg_path)[0] + ".qml"
    if apply_style:
        parcels_lyr = QgsVectorLayer(f"{gpkg_path}|layername=parcels", "parcels", "ogr")
        if parcels_lyr.isValid():
            apply_cadastral_style(parcels_lyr)
            persist_layer_style(parcels_lyr, qml_path=qml_sidecar)
        del parcels_lyr

    if register_parcels:
        context.addLayerToLoadOnCompletion(
            f"{gpkg_path}|layername=parcels",
            QgsProcessingContext.LayerDetails("Thửa đất (parcels)", context.project(), "parcels"),
        )

    if include_aux:
        for sub_name, label_vi, style_fn in (
            ("buildings", "Nhà / Công trình (buildings)", apply_buildings_style),
            ("dimensions", "Kích thước cạnh (dimensions)", apply_dimensions_style),
        ):
            if apply_style:
                sub_lyr = QgsVectorLayer(f"{gpkg_path}|layername={sub_name}", sub_name, "ogr")
                if sub_lyr.isValid():
                    style_fn(sub_lyr)
                    persist_layer_style(sub_lyr)
                del sub_lyr
            context.addLayerToLoadOnCompletion(
                f"{gpkg_path}|layername={sub_name}",
                QgsProcessingContext.LayerDetails(label_vi, context.project(), sub_name),
            )

    if include_qa and has_qa:
        if apply_style:
            qa_lyr = QgsVectorLayer(f"{gpkg_path}|layername=qa_issues", "qa_issues", "ogr")
            if qa_lyr.isValid():
                apply_qa_style(qa_lyr)
                persist_layer_style(qa_lyr)
            del qa_lyr
        context.addLayerToLoadOnCompletion(
            f"{gpkg_path}|layername=qa_issues",
            QgsProcessingContext.LayerDetails("Lỗi QA/QC (qa_issues)", context.project(), "qa_issues"),
        )


class FamisToGisAlgorithm(QgsProcessingAlgorithm):
    INPUT_DGN = "INPUT_DGN"
    INPUT_POL = "INPUT_POL"
    PROVINCE = "PROVINCE"
    CRS = "CRS"
    INCLUDE_AUX = "INCLUDE_AUX"
    INCLUDE_QA = "INCLUDE_QA"
    FIX_TOPOLOGY = "FIX_TOPOLOGY"
    SNAP_TOLERANCE = "SNAP_TOLERANCE"
    EXPORT_TOPO_REPORT = "EXPORT_TOPO_REPORT"
    APPLY_STYLE = "APPLY_STYLE"
    OUTPUT = "OUTPUT"

    def tr(self, string):
        return string

    def createInstance(self):
        return FamisToGisAlgorithm()

    def name(self):
        return "famis_to_gis"

    def displayName(self):
        return self.tr("Chuyển đổi Famis DGN/POL sang GIS (1 tờ)")

    def group(self):
        return self.tr("Địa chính Việt Nam")

    def groupId(self):
        return "vietnam_cadastral"

    def shortHelpString(self):
        return self.tr(
            "Đọc bản đồ địa chính MicroStation Famis (DGN v7/v8) và file topology (.POL), "
            "đóng vùng thửa đất, tách lớp nhà (Level 14/15) và kích thước (Level 57), "
            "kiểm lỗi QA/QC, giải mã TCVN3 và xuất GeoPackage chuẩn VN-2000 kèm style QML."
        )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFile(
                self.INPUT_DGN,
                self.tr("File bản đồ DGN (v7/v8)"),
                behavior=QgsProcessingParameterFile.Behavior.File,
                fileFilter="MicroStation DGN (*.dgn *.DGN)",
            )
        )
        self.addParameter(
            QgsProcessingParameterFile(
                self.INPUT_POL,
                self.tr("File topology Famis (.POL) (tùy chọn)"),
                behavior=QgsProcessingParameterFile.Behavior.File,
                fileFilter="Famis Topology (*.pol *.POL)",
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterEnum(
                self.PROVINCE,
                self.tr("Tỉnh / Thành phố (VN-2000)"),
                options=get_province_labels(),
                defaultValue=0,
            )
        )
        self.addParameter(
            QgsProcessingParameterCrs(
                self.CRS,
                self.tr("Hệ tọa độ VN-2000 tùy chỉnh (khi chọn mục đầu tiên)"),
                defaultValue="EPSG:9209",
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.INCLUDE_AUX,
                self.tr("Tách thêm lớp Nhà (Level 14/15) & Kích thước cạnh (Level 57)"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.INCLUDE_QA,
                self.tr("Kiểm lỗi QA/QC (thiếu số thửa, chênh diện tích, nhãn mồ côi)"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.FIX_TOPOLOGY,
                self.tr("Tự động kiểm tra & sửa lỗi Topology (đầu ranh hở, chồng lấn, khe hở)"),
                defaultValue=False,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.SNAP_TOLERANCE,
                self.tr("Ngưỡng bắt dính đầu ranh hở khi sửa Topology (m)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=0.5,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.EXPORT_TOPO_REPORT,
                self.tr("Xuất lớp lỗi & báo cáo đối soát Topology (GPKG/Excel/HTML)"),
                defaultValue=False,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.APPLY_STYLE,
                self.tr("Tự động tô màu loại đất & nhãn thửa (QML + GeoPackage style)"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterVectorDestination(
                self.OUTPUT,
                self.tr("Lớp thửa đất đầu ra (GeoPackage)"),
                QgsProcessing.SourceType.TypeVectorPolygon,
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        dgn_path = self.parameterAsFile(parameters, self.INPUT_DGN, context)
        pol_path = self.parameterAsFile(parameters, self.INPUT_POL, context)
        province_idx = self.parameterAsEnum(parameters, self.PROVINCE, context)
        crs = self.parameterAsCrs(parameters, self.CRS, context)
        include_aux = self.parameterAsBoolean(parameters, self.INCLUDE_AUX, context)
        include_qa = self.parameterAsBoolean(parameters, self.INCLUDE_QA, context)
        fix_topology = self.parameterAsBoolean(parameters, self.FIX_TOPOLOGY, context)
        snap_tol = self.parameterAsDouble(parameters, self.SNAP_TOLERANCE, context)
        export_topo_report = self.parameterAsBoolean(parameters, self.EXPORT_TOPO_REPORT, context)
        apply_style = self.parameterAsBoolean(parameters, self.APPLY_STYLE, context)
        output_path = self.parameterAsOutputLayer(parameters, self.OUTPUT, context)

        if not os.path.exists(dgn_path):
            raise RuntimeError(f"File DGN không tồn tại: {dgn_path}")

        custom_epsg = _extract_epsg_from_crs(crs)
        epsg = resolve_vn2000_epsg(province_idx, fallback_epsg=custom_epsg or 9209)

        feedback.pushInfo(f"Đang đọc DGN: {dgn_path} (EPSG:{epsg})")
        if pol_path and os.path.exists(pol_path):
            feedback.pushInfo(f"Đọc dữ liệu chủ sử dụng từ POL: {pol_path}")

        dataset = build_cadastral_dataset(
            dgn_path,
            pol_path=pol_path or None,
            snap_tolerance=snap_tol if fix_topology else 0.0,
            fix_topology=fix_topology,
        )
        stats = dataset["stats"]
        feedback.pushInfo(
            f"Kết quả: {stats['parcels']} thửa, {stats['buildings']} nhà, "
            f"{stats['dimensions']} kích thước, {stats['qa_issues']} cảnh báo QA."
        )

        if include_aux or include_qa:
            export_dataset_to_gpkg(
                dataset,
                output_path,
                epsg=epsg,
                include_aux=include_aux,
                include_qa=include_qa,
            )
        else:
            export_to_gpkg(dataset["parcels"], output_path, epsg=epsg)

        _style_and_register_gpkg_layers(
            output_path,
            include_aux=include_aux,
            include_qa=include_qa,
            has_qa=bool(dataset["qa_issues"]),
            apply_style=apply_style,
            context=context,
            register_parcels=False,
        )

        if fix_topology and export_topo_report and dataset.get("topo_report"):
            stem = os.path.splitext(output_path)[0]
            topo_gpkg = f"{stem}_topo_issues.gpkg"
            export_topology_issues_to_gpkg(dataset.get("topo_issues", []), topo_gpkg, epsg=epsg)
            style_and_register_topo_gpkg(topo_gpkg, apply_style, context, label_prefix="Lỗi Topo còn lại")
            export_topology_report_excel(dataset["topo_report"], f"{stem}_topo_report.xlsx")
            export_topology_report_html(dataset["topo_report"], f"{stem}_topo_report.html")

        feedback.pushInfo(f"Đã xuất GeoPackage: {output_path}")
        return {self.OUTPUT: output_path}
