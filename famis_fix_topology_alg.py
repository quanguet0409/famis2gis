"""QGIS Processing Algorithm: Auto-repair cadastral polygon topology."""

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
    QgsFeature,
    QgsGeometry,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFileDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterVectorLayer,
    QgsVectorLayer,
    QgsWkbTypes,
)

if _has_bundled_core and __package__:
    from .famis2gis.exporter import (
        export_topology_issues_to_gpkg,
        export_topology_report_excel,
        export_topology_report_html,
    )
    from .famis2gis.topology import fix_parcel_topology
    from .famis_check_topology_alg import (
        extract_epsg_from_crs,
        qgis_layer_to_building_dicts,
        qgis_layer_to_parcel_dicts,
        style_and_register_topo_gpkg,
    )
    from .qml_style import apply_cadastral_style, persist_layer_style
else:
    from famis2gis.exporter import (
        export_topology_issues_to_gpkg,
        export_topology_report_excel,
        export_topology_report_html,
    )
    from famis2gis.topology import fix_parcel_topology
    from qgis_plugin.famis_check_topology_alg import (
        extract_epsg_from_crs,
        qgis_layer_to_building_dicts,
        qgis_layer_to_parcel_dicts,
        style_and_register_topo_gpkg,
    )
    from qgis_plugin.qml_style import apply_cadastral_style, persist_layer_style


class FamisFixTopologyAlgorithm(QgsProcessingAlgorithm):
    INPUT_PARCELS = "INPUT_PARCELS"
    INPUT_BUILDINGS = "INPUT_BUILDINGS"
    FIX_INVALID = "FIX_INVALID"
    CLEAN_VERTICES = "CLEAN_VERTICES"
    VERTEX_TOLERANCE = "VERTEX_TOLERANCE"
    REMOVE_DUPLICATES = "REMOVE_DUPLICATES"
    FIX_OVERLAPS = "FIX_OVERLAPS"
    MAX_OVERLAP_FIX_AREA = "MAX_OVERLAP_FIX_AREA"
    FILL_GAPS = "FILL_GAPS"
    MAX_GAP_AREA = "MAX_GAP_AREA"
    MERGE_SLIVERS = "MERGE_SLIVERS"
    MAX_SLIVER_AREA = "MAX_SLIVER_AREA"
    APPLY_STYLE = "APPLY_STYLE"
    OUTPUT_PARCELS = "OUTPUT_PARCELS"
    OUTPUT_ISSUES = "OUTPUT_ISSUES"
    OUTPUT_REPORT_EXCEL = "OUTPUT_REPORT_EXCEL"
    OUTPUT_REPORT_HTML = "OUTPUT_REPORT_HTML"

    def tr(self, string):
        return string

    def createInstance(self):
        return FamisFixTopologyAlgorithm()

    def name(self):
        return "famis_fix_topology"

    def displayName(self):
        return self.tr("Sửa lỗi Topology địa chính (Famis / Polygon)")

    def group(self):
        return self.tr("Địa chính Việt Nam")

    def groupId(self):
        return "vietnam_cadastral"

    def shortHelpString(self):
        return self.tr(
            "Tự động sửa an toàn các lỗi topology trên lớp thửa đất (giữ nguyên toàn bộ thuộc tính gốc): "
            "sửa hình học tự cắt, làm sạch đỉnh trùng/cạnh siêu ngắn, xóa thửa trùng hình học, "
            "cắt chồng lấn theo ngưỡng ưu tiên thửa có số thửa/chủ sử dụng, lấp khe hở nội bộ, "
            "gộp thửa mảnh không số thửa. Xuất lớp thửa đã sửa + lớp lỗi còn lại + báo cáo Trước/Sau."
        )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterVectorLayer(
                self.INPUT_PARCELS,
                self.tr("Lớp thửa đất cần sửa"),
                types=[QgsProcessing.SourceType.TypeVectorPolygon],
            )
        )
        self.addParameter(
            QgsProcessingParameterVectorLayer(
                self.INPUT_BUILDINGS,
                self.tr("Lớp nhà / công trình để đối soát (tùy chọn)"),
                types=[QgsProcessing.SourceType.TypeVectorPolygon],
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.FIX_INVALID,
                self.tr("Sửa hình học không hợp lệ (make_valid)"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.CLEAN_VERTICES,
                self.tr("Làm sạch đỉnh trùng & cạnh siêu ngắn"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.VERTEX_TOLERANCE,
                self.tr("Ngưỡng làm sạch đỉnh trùng (m)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=0.01,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.REMOVE_DUPLICATES,
                self.tr("Xóa thửa trùng hình học"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.FIX_OVERLAPS,
                self.tr("Cắt chồng lấn theo ngưỡng diện tích"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.MAX_OVERLAP_FIX_AREA,
                self.tr("Diện tích chồng lấn tối đa tự cắt (m²)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=50.0,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.FILL_GAPS,
                self.tr("Lấp khe hở nội bộ giữa các thửa"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.MAX_GAP_AREA,
                self.tr("Diện tích khe hở nội bộ tối đa tự lấp (m²)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=5.0,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.MERGE_SLIVERS,
                self.tr("Gộp thửa mảnh / rác không số thửa"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.MAX_SLIVER_AREA,
                self.tr("Diện tích thửa mảnh tối đa tự gộp (m²)"),
                type=QgsProcessingParameterNumber.Type.Double,
                defaultValue=1.0,
                minValue=0.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.APPLY_STYLE,
                self.tr("Tự động tô màu & gắn nhãn kết quả"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT_PARCELS,
                self.tr("Lớp thửa đất sau khi sửa Topology"),
                type=QgsProcessing.SourceType.TypeVectorPolygon,
            )
        )
        self.addParameter(
            QgsProcessingParameterFileDestination(
                self.OUTPUT_ISSUES,
                self.tr("GeoPackage lỗi còn lại sau sửa (tùy chọn)"),
                fileFilter="GeoPackage (*.gpkg)",
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterFileDestination(
                self.OUTPUT_REPORT_EXCEL,
                self.tr("Báo cáo đối soát Trước/Sau Excel (.xlsx) (tùy chọn)"),
                fileFilter="Excel (*.xlsx)",
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterFileDestination(
                self.OUTPUT_REPORT_HTML,
                self.tr("Báo cáo đối soát Trước/Sau HTML (.html) (tùy chọn)"),
                fileFilter="HTML (*.html)",
                optional=True,
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        parcel_layer = self.parameterAsVectorLayer(parameters, self.INPUT_PARCELS, context)
        if parcel_layer is None or not parcel_layer.isValid():
            raise RuntimeError("Lớp thửa đất đầu vào không hợp lệ.")

        building_layer = self.parameterAsVectorLayer(parameters, self.INPUT_BUILDINGS, context)
        fix_invalid = self.parameterAsBoolean(parameters, self.FIX_INVALID, context)
        clean_vertices = self.parameterAsBoolean(parameters, self.CLEAN_VERTICES, context)
        vertex_tol = self.parameterAsDouble(parameters, self.VERTEX_TOLERANCE, context)
        remove_dups = self.parameterAsBoolean(parameters, self.REMOVE_DUPLICATES, context)
        fix_overlaps = self.parameterAsBoolean(parameters, self.FIX_OVERLAPS, context)
        max_overlap = self.parameterAsDouble(parameters, self.MAX_OVERLAP_FIX_AREA, context)
        fill_gaps = self.parameterAsBoolean(parameters, self.FILL_GAPS, context)
        max_gap = self.parameterAsDouble(parameters, self.MAX_GAP_AREA, context)
        merge_slivers = self.parameterAsBoolean(parameters, self.MERGE_SLIVERS, context)
        max_sliver = self.parameterAsDouble(parameters, self.MAX_SLIVER_AREA, context)
        apply_style = self.parameterAsBoolean(parameters, self.APPLY_STYLE, context)

        out_issues = self.parameterAsFileOutput(parameters, self.OUTPUT_ISSUES, context)
        out_excel = self.parameterAsFileOutput(parameters, self.OUTPUT_REPORT_EXCEL, context)
        out_html = self.parameterAsFileOutput(parameters, self.OUTPUT_REPORT_HTML, context)

        fields = parcel_layer.fields()
        field_names = [field.name() for field in fields]
        sink, dest_id = self.parameterAsSink(
            parameters,
            self.OUTPUT_PARCELS,
            context,
            fields,
            QgsWkbTypes.Type.MultiPolygon,
            parcel_layer.crs(),
        )
        if sink is None:
            raise RuntimeError("Không thể tạo lớp đầu ra cho thửa đất đã sửa.")

        parcels = qgis_layer_to_parcel_dicts(parcel_layer)
        buildings = qgis_layer_to_building_dicts(building_layer)

        feedback.pushInfo(f"Đang sửa topology cho {len(parcels)} thửa đất...")
        fix_res = fix_parcel_topology(
            parcels,
            buildings=buildings if buildings else None,
            fix_invalid=fix_invalid,
            clean_vertices=clean_vertices,
            vertex_tolerance=vertex_tol,
            remove_duplicates=remove_dups,
            fix_overlaps=fix_overlaps,
            max_overlap_fix_area=max_overlap,
            fill_gaps=fill_gaps,
            max_gap_area=max_gap,
            merge_slivers=merge_slivers,
            max_sliver_area=max_sliver,
        )

        for parcel in fix_res["parcels"]:
            geom = parcel.get("geometry")
            if geom is None or geom.is_empty:
                continue
            feat = QgsFeature(fields)
            qgs_geom = QgsGeometry()
            qgs_geom.fromWkb(geom.wkb)
            feat.setGeometry(qgs_geom)
            orig_attrs = parcel.get("_orig_attrs") or {}
            attrs = []
            for fname in field_names:
                if fname == "dien_tich_geom" and "dien_tich_geom" in parcel:
                    attrs.append(parcel["dien_tich_geom"])
                elif fname == "chenh_lech_dt" and "chenh_lech_dt" in parcel:
                    attrs.append(parcel["chenh_lech_dt"])
                elif fname in orig_attrs:
                    attrs.append(orig_attrs[fname])
                else:
                    attrs.append(parcel.get(fname))
            feat.setAttributes(attrs)
            sink.addFeature(feat)

        del sink

        if apply_style and isinstance(dest_id, str) and dest_id.lower().endswith(".gpkg") and os.path.exists(dest_id):
            if "loai_dat" in field_names:
                out_lyr = QgsVectorLayer(dest_id, "parcels", "ogr")
                if out_lyr.isValid() and apply_cadastral_style(out_lyr):
                    persist_layer_style(out_lyr)
                del out_lyr

        epsg = extract_epsg_from_crs(parcel_layer.crs(), default=9209)
        if out_issues:
            if not out_issues.lower().endswith(".gpkg"):
                out_issues = os.path.splitext(out_issues)[0] + ".gpkg"
            export_topology_issues_to_gpkg(fix_res["remaining_issues"], out_issues, epsg=epsg)
            style_and_register_topo_gpkg(out_issues, apply_style, context, label_prefix="Lỗi Topo còn lại")

        report = {
            "before_summary": fix_res["before_summary"],
            "after_summary": fix_res["after_summary"],
            "fix_actions": fix_res["fix_actions"],
            "issues": fix_res["remaining_issues"],
        }
        if out_excel:
            if not out_excel.lower().endswith(".xlsx"):
                out_excel = os.path.splitext(out_excel)[0] + ".xlsx"
            export_topology_report_excel(report, out_excel)
        if out_html:
            if not out_html.lower().endswith(".html"):
                out_html = os.path.splitext(out_html)[0] + ".html"
            export_topology_report_html(report, out_html)

        feedback.pushInfo(
            f"Đã sửa xong: {len(fix_res['fix_actions'])} thao tác sửa, "
            f"còn lại {len(fix_res['remaining_issues'])} lỗi cần kiểm tra thủ công."
        )
        return {
            self.OUTPUT_PARCELS: dest_id,
            self.OUTPUT_ISSUES: out_issues,
            self.OUTPUT_REPORT_EXCEL: out_excel,
            self.OUTPUT_REPORT_HTML: out_html,
        }
