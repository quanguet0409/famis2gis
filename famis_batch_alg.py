"""QGIS Processing Algorithm: Batch convert folder of Famis DGN & POL files."""

import glob
import os
import sys

_module_dir = os.path.dirname(os.path.abspath(__file__))
_has_bundled_core = os.path.isdir(os.path.join(_module_dir, "famis2gis"))
if not _has_bundled_core:
    _parent_dir = os.path.dirname(_module_dir)
    if _parent_dir not in sys.path:
        sys.path.insert(0, _parent_dir)

from qgis.core import (
    QgsProcessingAlgorithm,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterCrs,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFile,
    QgsProcessingParameterFolderDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterString,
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
    from .famis2gis.topology import fix_parcel_topology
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
    from famis2gis.topology import fix_parcel_topology
    from famis2gis.vn2000 import get_province_labels, resolve_vn2000_epsg

from .famis2gis_alg import _extract_epsg_from_crs, _style_and_register_gpkg_layers
from .famis_check_topology_alg import style_and_register_topo_gpkg


def _collect_dgn_files(dgn_dir: str) -> list[str]:
    found: dict[str, str] = {}
    for pattern in ("*.dgn", "*.DGN"):
        for path in glob.glob(os.path.join(dgn_dir, "**", pattern), recursive=True):
            found[os.path.normcase(os.path.abspath(path))] = os.path.abspath(path)
    return sorted(found.values())


def _build_pol_index(pol_dir: str | None) -> dict[str, str]:
    index: dict[str, str] = {}
    if not pol_dir or not os.path.isdir(pol_dir):
        return index
    for pattern in ("*.pol", "*.POL"):
        for path in glob.glob(os.path.join(pol_dir, "**", pattern), recursive=True):
            stem = os.path.splitext(os.path.basename(path))[0].lower()
            index.setdefault(stem, os.path.abspath(path))
    return index


class FamisBatchToGisAlgorithm(QgsProcessingAlgorithm):
    INPUT_DGN_DIR = "INPUT_DGN_DIR"
    INPUT_POL_DIR = "INPUT_POL_DIR"
    PROVINCE = "PROVINCE"
    CRS = "CRS"
    MERGE_OUTPUT = "MERGE_OUTPUT"
    MERGED_FILENAME = "MERGED_FILENAME"
    INCLUDE_AUX = "INCLUDE_AUX"
    INCLUDE_QA = "INCLUDE_QA"
    FIX_TOPOLOGY = "FIX_TOPOLOGY"
    SNAP_TOLERANCE = "SNAP_TOLERANCE"
    EXPORT_TOPO_REPORT = "EXPORT_TOPO_REPORT"
    APPLY_STYLE = "APPLY_STYLE"
    OUTPUT_DIR = "OUTPUT_DIR"

    def tr(self, string):
        return string

    def createInstance(self):
        return FamisBatchToGisAlgorithm()

    def name(self):
        return "famis_batch_to_gis"

    def displayName(self):
        return self.tr("Chuyển đổi hàng loạt thư mục DGN/POL sang GIS")

    def group(self):
        return self.tr("Địa chính Việt Nam")

    def groupId(self):
        return "vietnam_cadastral"

    def shortHelpString(self):
        return self.tr(
            "Quét toàn bộ thư mục chứa các tờ bản đồ DGN và tự động ghép file .POL cùng tên. "
            "Hỗ trợ gộp toàn xã thành 1 GeoPackage duy nhất hoặc xuất từng tờ riêng kèm style QML."
        )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFile(
                self.INPUT_DGN_DIR,
                self.tr("Thư mục chứa các file DGN"),
                behavior=QgsProcessingParameterFile.Behavior.Folder,
            )
        )
        self.addParameter(
            QgsProcessingParameterFile(
                self.INPUT_POL_DIR,
                self.tr("Thư mục chứa các file POL (tùy chọn)"),
                behavior=QgsProcessingParameterFile.Behavior.Folder,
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
                self.MERGE_OUTPUT,
                self.tr("Gộp tất cả các tờ thành 1 GeoPackage toàn xã"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterString(
                self.MERGED_FILENAME,
                self.tr("Tên file GeoPackage khi gộp"),
                defaultValue="toan_xa_merged.gpkg",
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
                self.tr("Kiểm lỗi QA/QC"),
                defaultValue=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.FIX_TOPOLOGY,
                self.tr("Tự động kiểm tra & sửa lỗi Topology (từng tờ + liên tờ khi gộp)"),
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
            QgsProcessingParameterFolderDestination(
                self.OUTPUT_DIR,
                self.tr("Thư mục lưu kết quả"),
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        dgn_dir = self.parameterAsFile(parameters, self.INPUT_DGN_DIR, context)
        pol_dir = self.parameterAsFile(parameters, self.INPUT_POL_DIR, context)
        province_idx = self.parameterAsEnum(parameters, self.PROVINCE, context)
        crs = self.parameterAsCrs(parameters, self.CRS, context)
        merge_output = self.parameterAsBoolean(parameters, self.MERGE_OUTPUT, context)
        merged_filename = self.parameterAsString(parameters, self.MERGED_FILENAME, context).strip()
        include_aux = self.parameterAsBoolean(parameters, self.INCLUDE_AUX, context)
        include_qa = self.parameterAsBoolean(parameters, self.INCLUDE_QA, context)
        fix_topology = self.parameterAsBoolean(parameters, self.FIX_TOPOLOGY, context)
        snap_tol = self.parameterAsDouble(parameters, self.SNAP_TOLERANCE, context)
        export_topo_report = self.parameterAsBoolean(parameters, self.EXPORT_TOPO_REPORT, context)
        apply_style = self.parameterAsBoolean(parameters, self.APPLY_STYLE, context)
        output_dir = self.parameterAsString(parameters, self.OUTPUT_DIR, context)

        if not os.path.isdir(dgn_dir):
            raise RuntimeError(f"Thư mục DGN không tồn tại: {dgn_dir}")

        os.makedirs(output_dir, exist_ok=True)
        dgn_files = _collect_dgn_files(dgn_dir)
        if not dgn_files:
            raise RuntimeError(f"Không tìm thấy file .DGN nào trong: {dgn_dir}")

        pol_index = _build_pol_index(pol_dir)
        epsg = resolve_vn2000_epsg(province_idx, fallback_epsg=_extract_epsg_from_crs(crs) or 9209)
        total = len(dgn_files)
        feedback.pushInfo(f"Tìm thấy {total} tờ DGN. Hệ tọa độ EPSG:{epsg}.")

        merged_dataset = {"parcels": [], "buildings": [], "dimensions": [], "qa_issues": []}
        merged_before: dict[str, int] = {}
        merged_actions: list[dict] = []
        auto_load_split = total <= 5

        for idx, dgn_path in enumerate(dgn_files):
            if feedback.isCanceled():
                break
            stem = os.path.splitext(os.path.basename(dgn_path))[0]
            pol_path = pol_index.get(stem.lower())
            feedback.pushInfo(f"[{idx + 1}/{total}] Đang xử lý {os.path.basename(dgn_path)}...")

            ds = build_cadastral_dataset(
                dgn_path,
                pol_path=pol_path,
                snap_tolerance=snap_tol if fix_topology else 0.0,
                fix_topology=fix_topology,
            )
            if merge_output:
                for key in merged_dataset:
                    merged_dataset[key].extend(ds[key])
                if fix_topology and ds.get("topo_report"):
                    for k, v in (ds["topo_report"].get("before_summary") or {}).items():
                        merged_before[k] = merged_before.get(k, 0) + int(v)
                    merged_actions.extend(ds["topo_report"].get("fix_actions") or [])
            else:
                out_gpkg = os.path.join(output_dir, f"{stem}.gpkg")
                if include_aux or include_qa:
                    export_dataset_to_gpkg(
                        ds,
                        out_gpkg,
                        epsg=epsg,
                        include_aux=include_aux,
                        include_qa=include_qa,
                    )
                else:
                    export_to_gpkg(ds["parcels"], out_gpkg, epsg=epsg)

                if apply_style or auto_load_split:
                    _style_and_register_gpkg_layers(
                        out_gpkg,
                        include_aux=include_aux if auto_load_split else False,
                        include_qa=include_qa if auto_load_split else False,
                        has_qa=bool(ds["qa_issues"]),
                        apply_style=apply_style,
                        context=context,
                        register_parcels=auto_load_split,
                    )
                if fix_topology and export_topo_report and ds.get("topo_report"):
                    topo_gpkg = os.path.join(output_dir, f"{stem}_topo_issues.gpkg")
                    export_topology_issues_to_gpkg(ds.get("topo_issues", []), topo_gpkg, epsg=epsg)
                    export_topology_report_excel(
                        ds["topo_report"],
                        os.path.join(output_dir, f"{stem}_topo_report.xlsx"),
                    )
                    export_topology_report_html(
                        ds["topo_report"],
                        os.path.join(output_dir, f"{stem}_topo_report.html"),
                    )

            feedback.setProgress(int(((idx + 1) / total) * 100))

        if merge_output and not feedback.isCanceled():
            if not merged_filename:
                merged_filename = "toan_xa_merged.gpkg"
            if not merged_filename.lower().endswith(".gpkg"):
                merged_filename += ".gpkg"
            merged_path = os.path.join(output_dir, merged_filename)

            topo_report_data: dict = {}
            if fix_topology and merged_dataset["parcels"]:
                feedback.pushInfo("Đang kiểm tra & sửa lỗi Topology liên tờ sau khi gộp...")
                cross_fix = fix_parcel_topology(
                    merged_dataset["parcels"],
                    buildings=merged_dataset["buildings"],
                )
                merged_dataset["parcels"] = cross_fix["parcels"]
                topo_report_data = {
                    "before_summary": merged_before or cross_fix["before_summary"],
                    "after_summary": cross_fix["after_summary"],
                    "fix_actions": merged_actions + cross_fix["fix_actions"],
                    "issues": cross_fix["remaining_issues"],
                }

            if include_aux or include_qa:
                export_dataset_to_gpkg(
                    merged_dataset,
                    merged_path,
                    epsg=epsg,
                    include_aux=include_aux,
                    include_qa=include_qa,
                )
            else:
                export_to_gpkg(merged_dataset["parcels"], merged_path, epsg=epsg)

            _style_and_register_gpkg_layers(
                merged_path,
                include_aux=include_aux,
                include_qa=include_qa,
                has_qa=bool(merged_dataset["qa_issues"]),
                apply_style=apply_style,
                context=context,
                register_parcels=True,
            )
            if fix_topology and export_topo_report and topo_report_data:
                merged_stem = os.path.splitext(merged_path)[0]
                topo_gpkg = f"{merged_stem}_topo_issues.gpkg"
                export_topology_issues_to_gpkg(topo_report_data.get("issues", []), topo_gpkg, epsg=epsg)
                style_and_register_topo_gpkg(topo_gpkg, apply_style, context, label_prefix="Lỗi Topo liên tờ")
                export_topology_report_excel(topo_report_data, f"{merged_stem}_topo_report.xlsx")
                export_topology_report_html(topo_report_data, f"{merged_stem}_topo_report.html")

            feedback.pushInfo(
                f"Đã gộp {len(merged_dataset['parcels'])} thửa từ {total} tờ -> {merged_path}"
            )

        return {self.OUTPUT_DIR: output_dir}
