"""QGIS Processing Algorithm: Check cadastral topology (lines & polygons)."""

import logging
import os
import sys

os.environ.setdefault("OPENPYXL_LXML", "False")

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
    QgsProcessingParameterFileDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterVectorLayer,
    QgsVectorLayer,
)
from shapely import wkb as shapely_wkb
from shapely.geometry import LineString

if _has_bundled_core and __package__:
    from .famis2gis.exporter import (
        export_topology_issues_to_gpkg,
        export_topology_report_excel,
        export_topology_report_html,
    )
    from .famis2gis.topology import check_line_topology, check_parcel_topology
    from .qml_style import apply_style_by_layer_name, persist_layer_style
else:
    from famis2gis.exporter import (
        export_topology_issues_to_gpkg,
        export_topology_report_excel,
        export_topology_report_html,
    )
    from famis2gis.topology import check_line_topology, check_parcel_topology
    from qgis_plugin.qml_style import apply_style_by_layer_name, persist_layer_style

logger = logging.getLogger(__name__)


def extract_epsg_from_crs(crs, default: int = 9209) -> int:
    """Extract integer EPSG code from a QgsCoordinateReferenceSystem."""
    if crs is None or not crs.isValid():
        return default
    auth_id = crs.authid() or ""
    if ":" in auth_id:
        try:
            return int(auth_id.split(":")[-1])
        except ValueError:
            return default
    return default


def qgis_layer_to_parcel_dicts(layer: QgsVectorLayer) -> list[dict]:
    """Convert any QGIS polygon layer into parcel dicts while preserving original attributes."""
    fields = layer.fields()
    field_names = {field.name() for field in fields}
    records: list[dict] = []
    for feat in layer.getFeatures():
        qgs_geom = feat.geometry()
        if qgs_geom is None or qgs_geom.isEmpty():
            continue
        try:
            shp_geom = shapely_wkb.loads(bytes(qgs_geom.asWkb()))
        except (ValueError, TypeError, RuntimeError) as err:
            logger.debug("Skipping unreadable polygon geometry fid=%s: %s", feat.id(), err)
            continue

        orig_attrs = {field.name(): feat[field.name()] for field in fields}
        rec: dict = {
            "geometry": shp_geom,
            "_orig_attrs": orig_attrs,
            "_fid": feat.id(),
        }
        for key in ("so_to", "so_thua", "loai_dat", "dien_tich_pl", "chu_su_dung", "dia_chi", "ghi_chu_qa"):
            if key in field_names:
                rec[key] = feat[key]
        records.append(rec)
    return records


def qgis_layer_to_building_dicts(layer: QgsVectorLayer | None) -> list[dict]:
    """Convert an optional QGIS building polygon layer into building dicts."""
    if layer is None or not layer.isValid():
        return []
    field_names = {field.name() for field in layer.fields()}
    buildings: list[dict] = []
    for feat in layer.getFeatures():
        qgs_geom = feat.geometry()
        if qgs_geom is None or qgs_geom.isEmpty():
            continue
        try:
            shp_geom = shapely_wkb.loads(bytes(qgs_geom.asWkb()))
        except (ValueError, TypeError, RuntimeError) as err:
            logger.debug("Skipping unreadable building geometry fid=%s: %s", feat.id(), err)
            continue
        buildings.append(
            {
                "geometry": shp_geom,
                "so_to": feat["so_to"] if "so_to" in field_names else 0,
                "so_thua": feat["so_thua"] if "so_thua" in field_names else "",
            }
        )
    return buildings


def qgis_layer_to_lines(layer: QgsVectorLayer | None) -> list[LineString]:
    """Convert an optional QGIS line layer into Shapely LineStrings."""
    if layer is None or not layer.isValid():
        return []
    lines: list[LineString] = []
    for feat in layer.getFeatures():
        qgs_geom = feat.geometry()
        if qgs_geom is None or qgs_geom.isEmpty():
            continue
        try:
            shp_geom = shapely_wkb.loads(bytes(qgs_geom.asWkb()))
        except (ValueError, TypeError, RuntimeError) as err:
            logger.debug("Skipping unreadable line geometry fid=%s: %s", feat.id(), err)
            continue
        if shp_geom.geom_type == "LineString":
            lines.append(shp_geom)
        elif shp_geom.geom_type == "MultiLineString":
            lines.extend(list(shp_geom.geoms))
    return lines


def style_and_register_topo_gpkg(
    gpkg_path: str,
    apply_style: bool,
    context: QgsProcessingContext,
    label_prefix: str = "Lỗi Topo",
) -> None:
    """Apply QML styles and register non-empty topology issue layers in QGIS."""
    if not gpkg_path or not os.path.exists(gpkg_path):
        return
    layer_specs = [
        ("topo_points", f"{label_prefix} (Điểm)"),
        ("topo_lines", f"{label_prefix} (Đường)"),
        ("topo_polygons", f"{label_prefix} (Vùng)"),
    ]
    for layer_name, display_name in layer_specs:
        uri = f"{gpkg_path}|layername={layer_name}"
        vlayer = QgsVectorLayer(uri, layer_name, "ogr")
        if not vlayer.isValid() or vlayer.featureCount() == 0:
            continue
        if apply_style and apply_style_by_layer_name(vlayer):
            persist_layer_style(vlayer)
        del vlayer
        context.addLayerToLoadOnCompletion(
            uri,
            QgsProcessingContext.LayerDetails(display_name, context.project(), layer_name),
        )


class FamisCheckTopologyAlgorithm(QgsProcessingAlgorithm):
    INPUT_PARCELS = "INPUT_PARCELS"
    INPUT_BUILDINGS = "INPUT_BUILDINGS"
    INPUT_LINES = "INPUT_LINES"
    SNAP_TOLERANCE = "SNAP_TOLERANCE"
    OVERSHOOT_TOLERANCE = "OVERSHOOT_TOLERANCE"
    OVERLAP_TOLERANCE = "OVERLAP_TOLERANCE"
    MAX_GAP_AREA = "MAX_GAP_AREA"
    MAX_SLIVER_AREA = "MAX_SLIVER_AREA"
    MIN_SEGMENT_LEN = "MIN_SEGMENT_LEN"
    MIN_ANGLE_DEG = "MIN_ANGLE_DEG"
    CHECK_DUPLICATE_ID = "CHECK_DUPLICATE_ID"
    CHECK_BUILDING_CROSS = "CHECK_BUILDING_CROSS"
    APPLY_STYLE = "APPLY_STYLE"
    OUTPUT_ISSUES = "OUTPUT_ISSUES"
    OUTPUT_REPORT_EXCEL = "OUTPUT_REPORT_EXCEL"
    OUTPUT_REPORT_HTML = "OUTPUT_REPORT_HTML"

    def tr(self, string):
        return string

    def createInstance(self):
        return FamisCheckTopologyAlgorithm()

    def name(self):
        return "famis_check_topology"

    def displayName(self):
        return self.tr("Kiểm tra Topology địa chính (Famis / Polygon)")

    def group(self):
        return self.tr("Địa chính Việt Nam")

    def groupId(self):
        return "vietnam_cadastral"

    def shortHelpString(self):
        return self.tr(
            "Kiểm tra toàn diện lỗi topology cho lớp thửa đất (và tùy chọn lớp nhà, lớp đường ranh): "
            "hình học không hợp lệ, trùng hình học, chồng lấn, khe hở nội bộ, thửa mảnh, "
            "trùng/thiếu số thửa, đỉnh trùng, cạnh siêu ngắn, góc nhọn, nhà vượt ranh, "
            "đầu ranh hở (undershoot/overshoot). Xuất GeoPackage 3 lớp lỗi + báo cáo Excel/HTML."
        )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterVectorLayer(
                self.INPUT_PARCELS,
                self.tr("Lớp thửa đất cần kiểm tra"),
                types=[QgsProcessing.SourceType.TypeVectorPolygon],
            )
        )
        self.addParameter(
            QgsProcessingParameterVectorLayer(
                self.INPUT_BUILDINGS,
                self.tr("Lớp nhà / công trình (tùy chọn)"),
                types=[QgsProcessing.SourceType.TypeVectorPolygon],
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterVectorLayer(
                self.INPUT_LINES,
                self.tr("Lớp đường ranh giới (tùy chọn)"),
                types=[QgsProcessing.SourceType.TypeVectorLine],
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.SNAP_TOLERANCE,
                self.tr("Ngưỡng bắt dính đầu ranh hở / undershoot (m)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=0.5,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.OVERSHOOT_TOLERANCE,
                self.tr("Ngưỡng râu thò thừa / overshoot (m)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=0.5,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.OVERLAP_TOLERANCE,
                self.tr("Ngưỡng diện tích chồng lấn tối thiểu (m²)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=0.001,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.MAX_GAP_AREA,
                self.tr("Diện tích khe hở nội bộ tối đa cần báo (m²)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=10.0,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.MAX_SLIVER_AREA,
                self.tr("Diện tích thửa mảnh / rác tối đa (m²)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=1.0,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.MIN_SEGMENT_LEN,
                self.tr("Độ dài cạnh tối thiểu (m)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=0.05,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.MIN_ANGLE_DEG,
                self.tr("Góc nhọn tối thiểu (độ)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=5.0,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.CHECK_DUPLICATE_ID,
                self.tr("Kiểm tra trùng / thiếu số thửa"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.CHECK_BUILDING_CROSS,
                self.tr("Kiểm tra nhà vượt ranh thửa"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.APPLY_STYLE,
                self.tr("Tự động tô màu & gắn nhãn lớp lỗi"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterFileDestination(
                self.OUTPUT_ISSUES,
                self.tr("GeoPackage lớp lỗi Topology"),
                fileFilter="GeoPackage (*.gpkg)",
            )
        )
        self.addParameter(
            QgsProcessingParameterFileDestination(
                self.OUTPUT_REPORT_EXCEL,
                self.tr("Báo cáo Excel (.xlsx) (tùy chọn)"),
                fileFilter="Excel (*.xlsx)",
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterFileDestination(
                self.OUTPUT_REPORT_HTML,
                self.tr("Báo cáo HTML (.html) (tùy chọn)"),
                fileFilter="HTML (*.html)",
                optional=True,
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        parcel_layer = self.parameterAsVectorLayer(parameters, self.INPUT_PARCELS, context)
        if parcel_layer is None or not parcel_layer.isValid():
            raise RuntimeError("Lớp thửa đất đầu vào không hợp lệ.")

        building_layer = self.parameterAsVectorLayer(parameters, self.INPUT_BUILDINGS, context)
        line_layer = self.parameterAsVectorLayer(parameters, self.INPUT_LINES, context)

        snap_tol = self.parameterAsDouble(parameters, self.SNAP_TOLERANCE, context)
        overshoot_tol = self.parameterAsDouble(parameters, self.OVERSHOOT_TOLERANCE, context)
        overlap_tol = self.parameterAsDouble(parameters, self.OVERLAP_TOLERANCE, context)
        max_gap = self.parameterAsDouble(parameters, self.MAX_GAP_AREA, context)
        max_sliver = self.parameterAsDouble(parameters, self.MAX_SLIVER_AREA, context)
        min_seg = self.parameterAsDouble(parameters, self.MIN_SEGMENT_LEN, context)
        min_angle = self.parameterAsDouble(parameters, self.MIN_ANGLE_DEG, context)
        check_dup_id = self.parameterAsBoolean(parameters, self.CHECK_DUPLICATE_ID, context)
        check_bldg = self.parameterAsBoolean(parameters, self.CHECK_BUILDING_CROSS, context)
        apply_style = self.parameterAsBoolean(parameters, self.APPLY_STYLE, context)

        out_issues = self.parameterAsFileOutput(parameters, self.OUTPUT_ISSUES, context)
        out_excel = self.parameterAsFileOutput(parameters, self.OUTPUT_REPORT_EXCEL, context)
        out_html = self.parameterAsFileOutput(parameters, self.OUTPUT_REPORT_HTML, context)

        feedback.pushInfo("Đang đọc dữ liệu hình học từ QGIS...")
        parcels = qgis_layer_to_parcel_dicts(parcel_layer)
        buildings = qgis_layer_to_building_dicts(building_layer) if check_bldg else []
        lines = qgis_layer_to_lines(line_layer)

        all_issues: list[dict] = []
        summary: dict[str, int] = {}

        if lines:
            feedback.pushInfo(f"Kiểm tra topology {len(lines)} đoạn đường ranh...")
            line_res = check_line_topology(
                lines,
                snap_tolerance=snap_tol,
                overshoot_tolerance=overshoot_tol,
                min_segment_len=min_seg,
            )
            all_issues.extend(line_res["issues"])
            for key, val in line_res["summary"].items():
                summary[key] = summary.get(key, 0) + int(val)

        feedback.pushInfo(f"Kiểm tra topology {len(parcels)} thửa đất...")
        poly_res = check_parcel_topology(
            parcels,
            buildings=buildings if check_bldg else None,
            overlap_tolerance=overlap_tol,
            max_gap_area=max_gap,
            max_sliver_area=max_sliver,
            min_segment_len=min_seg,
            min_angle_deg=min_angle,
            check_duplicate_id=check_dup_id,
        )
        all_issues.extend(poly_res["issues"])
        for key, val in poly_res["summary"].items():
            summary[key] = summary.get(key, 0) + int(val)

        epsg = extract_epsg_from_crs(parcel_layer.crs(), default=9209)
        if out_issues:
            if not out_issues.lower().endswith(".gpkg"):
                out_issues = os.path.splitext(out_issues)[0] + ".gpkg"
            export_topology_issues_to_gpkg(all_issues, out_issues, epsg=epsg)
            style_and_register_topo_gpkg(out_issues, apply_style, context, label_prefix="Lỗi Topo")

        report = {
            "before_summary": summary,
            "after_summary": summary,
            "fix_actions": [],
            "issues": all_issues,
        }
        if out_excel:
            if not out_excel.lower().endswith(".xlsx"):
                out_excel = os.path.splitext(out_excel)[0] + ".xlsx"
            export_topology_report_excel(report, out_excel)
        if out_html:
            if not out_html.lower().endswith(".html"):
                out_html = os.path.splitext(out_html)[0] + ".html"
            export_topology_report_html(report, out_html)

        feedback.pushInfo(f"Hoàn tất kiểm tra: phát hiện {len(all_issues)} lỗi topology.")
        return {
            self.OUTPUT_ISSUES: out_issues,
            self.OUTPUT_REPORT_EXCEL: out_excel,
            self.OUTPUT_REPORT_HTML: out_html,
        }
