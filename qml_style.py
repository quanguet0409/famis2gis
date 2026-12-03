"""QML auto-styling helpers for Vietnamese cadastral layers in QGIS."""

import logging
from qgis.PyQt.QtGui import QColor, QFont
from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsFillSymbol,
    QgsLineSymbol,
    QgsMapLayer,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsRendererCategory,
    QgsSingleSymbolRenderer,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)

logger = logging.getLogger(__name__)

# Vietnamese cadastral land-use colors (TT 25/2014/TT-BTNMT & TT 08/2024/TT-BTNMT)
LAND_USE_COLORS: dict[str, tuple[str, str]] = {
    "ONT": ("#fee89a", "ONT - Đất ở tại nông thôn"),
    "ODT": ("#fc8d62", "ODT - Đất ở tại đô thị"),
    "LUC": ("#66c2a5", "LUC - Đất chuyên trồng lúa nước"),
    "LUK": ("#8dd3c7", "LUK - Đất trồng lúa nước còn lại"),
    "LUN": ("#a6d854", "LUN - Đất trồng lúa nương"),
    "CLN": ("#a6d854", "CLN - Đất trồng cây lâu năm"),
    "BHK": ("#b3de69", "BHK - Đất bằng trồng cây hàng năm khác"),
    "NHK": ("#ccebc5", "NHK - Đất nương rẫy trồng cây hàng năm khác"),
    "RSX": ("#339940", "RSX - Đất rừng sản xuất"),
    "RPH": ("#227733", "RPH - Đất rừng phòng hộ"),
    "RDD": ("#1b5e20", "RDD - Đất rừng đặc dụng"),
    "DGT": ("#ff8080", "DGT - Đất giao thông"),
    "SON": ("#44aaff", "SON - Đất sông, ngòi, kênh, rạch, suối"),
    "NTS": ("#60c0e0", "NTS - Đất nuôi trồng thủy sản"),
    "NTD": ("#b0bec5", "NTD - Đất làm nghĩa trang, nhà tang lễ"),
    "BCS": ("#e0e0e0", "BCS - Đất bằng chưa sử dụng"),
    "CSD": ("#d7ccc8", "CSD - Đất chưa sử dụng"),
    "SKC": ("#ce93d8", "SKC - Đất cơ sở sản xuất phi nông nghiệp"),
    "TMD": ("#f48fb1", "TMD - Đất thương mại, dịch vụ"),
    "DTL": ("#81d4fa", "DTL - Đất thủy lợi"),
    "DKV": ("#ffcc80", "DKV - Đất khu vui chơi, giải trí công cộng"),
    "CQP": ("#ef9a9a", "CQP - Đất quốc phòng"),
    "CAN": ("#e57373", "CAN - Đất an ninh"),
    "TIN": ("#ffe082", "TIN - Đất cơ sở tín ngưỡng"),
    "TON": ("#ffd54f", "TON - Đất cơ sở tôn giáo"),
    "MNC": ("#80deea", "MNC - Đất có mặt nước chuyên dùng"),
    "PNK": ("#d1c4e9", "PNK - Đất phi nông nghiệp khác"),
}


def _make_text_format(size_pt: float = 8.0, color_hex: str = "#1a1a1a", buffer_mm: float = 0.8) -> QgsTextFormat:
    text_format = QgsTextFormat()
    text_format.setFont(QFont("Arial", int(round(size_pt))))
    text_format.setSize(size_pt)
    text_format.setColor(QColor(color_hex))

    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(buffer_mm)
    buf.setColor(QColor("#ffffff"))
    text_format.setBuffer(buf)
    return text_format


def apply_cadastral_style(layer: QgsVectorLayer) -> bool:
    """Apply categorized land-use symbology and 2-line parcel labels."""
    if layer is None or not layer.isValid():
        return False

    categories: list[QgsRendererCategory] = []
    for code, (hex_color, label_vi) in LAND_USE_COLORS.items():
        symbol = QgsFillSymbol.createSimple(
            {
                "color": hex_color,
                "outline_color": "#333333",
                "outline_width": "0.25",
            }
        )
        categories.append(QgsRendererCategory(code, symbol, label_vi))

    default_symbol = QgsFillSymbol.createSimple(
        {
            "color": "#f2f2f2",
            "outline_color": "#555555",
            "outline_width": "0.25",
        }
    )
    categories.append(QgsRendererCategory("", default_symbol, "Khác / Chưa phân loại"))

    renderer = QgsCategorizedSymbolRenderer("loai_dat", categories)
    layer.setRenderer(renderer)
    layer.setOpacity(0.75)

    pal = QgsPalLayerSettings()
    pal.fieldName = 'concat("so_thua", \'\\n\', round("dien_tich_pl", 1), \' \', "loai_dat")'
    pal.isExpression = True
    pal.multilineAlign = QgsPalLayerSettings.MultiLineAlign.Center
    pal.placement = QgsPalLayerSettings.Placement.OverPoint
    pal.setFormat(_make_text_format(size_pt=8.0, color_hex="#111111", buffer_mm=0.8))

    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()
    return True


def apply_buildings_style(layer: QgsVectorLayer) -> bool:
    """Apply building footprint symbology and structure labels."""
    if layer is None or not layer.isValid():
        return False

    symbol = QgsFillSymbol.createSimple(
        {
            "color": "#8d6e63",
            "outline_color": "#4e342e",
            "outline_width": "0.3",
        }
    )
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    layer.setOpacity(0.65)

    pal = QgsPalLayerSettings()
    pal.fieldName = "ket_cau"
    pal.isExpression = False
    pal.placement = QgsPalLayerSettings.Placement.OverPoint
    pal.setFormat(_make_text_format(size_pt=7.0, color_hex="#3e2723", buffer_mm=0.6))

    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()
    return True


def apply_dimensions_style(layer: QgsVectorLayer) -> bool:
    """Apply edge dimension label styling (Level 57)."""
    if layer is None or not layer.isValid():
        return False

    symbol = QgsMarkerSymbol.createSimple(
        {
            "name": "circle",
            "color": "0,0,0,0",
            "outline_color": "0,0,0,0",
            "size": "0.2",
        }
    )
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))

    pal = QgsPalLayerSettings()
    pal.fieldName = "nhan"
    pal.isExpression = False
    pal.placement = QgsPalLayerSettings.Placement.OverPoint
    pal.setFormat(_make_text_format(size_pt=7.0, color_hex="#1565c0", buffer_mm=0.6))

    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()
    return True


def apply_qa_style(layer: QgsVectorLayer) -> bool:
    """Apply categorized QA/QC issue marker symbology."""
    if layer is None or not layer.isValid():
        return False

    categories = [
        QgsRendererCategory(
            "LOI",
            QgsMarkerSymbol.createSimple(
                {"name": "circle", "color": "#e53935", "outline_color": "#ffffff", "size": "3.2"}
            ),
            "LOI - Lỗi nghiêm trọng",
        ),
        QgsRendererCategory(
            "CANH_BAO",
            QgsMarkerSymbol.createSimple(
                {"name": "triangle", "color": "#fb8c00", "outline_color": "#ffffff", "size": "3.0"}
            ),
            "CANH_BAO - Cảnh báo QA",
        ),
        QgsRendererCategory(
            "THONG_TIN",
            QgsMarkerSymbol.createSimple(
                {"name": "diamond", "color": "#1e88e5", "outline_color": "#ffffff", "size": "2.6"}
            ),
            "THONG_TIN - Thông tin đối soát",
        ),
        QgsRendererCategory(
            "",
            QgsMarkerSymbol.createSimple(
                {"name": "circle", "color": "#fdd835", "outline_color": "#333333", "size": "2.4"}
            ),
            "Khác",
        ),
    ]
    layer.setRenderer(QgsCategorizedSymbolRenderer("muc_do", categories))

    pal = QgsPalLayerSettings()
    pal.fieldName = 'concat("loai_loi", \': \', "so_thua")'
    pal.isExpression = True
    pal.placement = QgsPalLayerSettings.Placement.AroundPoint
    pal.setFormat(_make_text_format(size_pt=7.5, color_hex="#b71c1c", buffer_mm=0.7))

    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()
    return True


def save_layer_style_sidecar(layer: QgsVectorLayer, qml_path: str) -> bool:
    """Save layer style to a .qml sidecar file."""
    if layer is None or not layer.isValid():
        return False
    _msg, ok = layer.saveNamedStyle(qml_path)
    if not ok:
        logger.debug("Failed saving QML sidecar %s: %s", qml_path, _msg)
    return bool(ok)


def persist_layer_style(layer: QgsVectorLayer, qml_path: str | None = None) -> bool:
    """Persist style into GeoPackage layer_styles table and optional .qml sidecar."""
    if layer is None or not layer.isValid():
        return False
    saved_db = False
    try:
        res = layer.saveStyleToDatabase(layer.name(), "Famis2GIS default", True, "")
        if isinstance(res, tuple):
            saved_db = bool(res[1])
        else:
            saved_db = (res == "")
    except (RuntimeError, TypeError, AttributeError, ValueError) as err:
        logger.debug("saveStyleToDatabase skipped for %s: %s", layer.name(), err)

    saved_qml = False
    if qml_path:
        saved_qml = save_layer_style_sidecar(layer, qml_path)
    return bool(saved_db or saved_qml)


def apply_topo_points_style(layer: QgsVectorLayer) -> bool:
    """Apply categorized symbology for point topology issues."""
    if layer is None or not layer.isValid():
        return False

    specs = [
        ("DANGLE_UNDERSHOOT", "circle", "#e53935", "3.4", "Đầu ranh hở (Undershoot)"),
        ("DANGLE_OPEN", "triangle", "#fb8c00", "3.0", "Đầu ranh hở tự do"),
        ("DINH_TRUNG", "diamond", "#8e24aa", "2.6", "Đỉnh trùng lặp"),
        ("CANH_SIEU_NGAN", "square", "#1e88e5", "2.6", "Cạnh siêu ngắn"),
        ("GOC_NHON", "cross2", "#00897b", "2.8", "Góc nhọn bất thường"),
        ("TRUNG_SO_THUA", "star", "#d81b60", "3.4", "Trùng số thửa"),
        ("THIEU_SO_THUA", "circle", "#ffb300", "2.8", "Thiếu số thửa"),
        ("CHENH_DIEN_TICH", "triangle", "#f4511e", "3.0", "Chênh diện tích"),
        ("MICRO_SEGMENT", "square", "#546e7a", "2.4", "Đoạn siêu ngắn"),
        ("", "circle", "#fdd835", "2.4", "Lỗi điểm khác"),
    ]
    categories = [
        QgsRendererCategory(
            code,
            QgsMarkerSymbol.createSimple(
                {"name": shape, "color": color, "outline_color": "#ffffff", "size": size}
            ),
            label_vi,
        )
        for code, shape, color, size, label_vi in specs
    ]
    layer.setRenderer(QgsCategorizedSymbolRenderer("loai_loi", categories))

    pal = QgsPalLayerSettings()
    pal.fieldName = 'concat("loai_loi", if("so_thua" != \'\', concat(\' (\', "so_thua", \')\'), \'\'))'
    pal.isExpression = True
    pal.placement = QgsPalLayerSettings.Placement.AroundPoint
    pal.setFormat(_make_text_format(size_pt=7.5, color_hex="#b71c1c", buffer_mm=0.7))

    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()
    return True


def apply_topo_lines_style(layer: QgsVectorLayer) -> bool:
    """Apply categorized symbology for line topology issues."""
    if layer is None or not layer.isValid():
        return False

    categories = [
        QgsRendererCategory(
            "DANGLE_OVERSHOOT",
            QgsLineSymbol.createSimple({"color": "#e53935", "width": "0.9"}),
            "Đoạn râu thò thừa (Overshoot)",
        ),
        QgsRendererCategory(
            "DUPLICATE_LINE",
            QgsLineSymbol.createSimple({"color": "#8e24aa", "width": "0.8", "line_style": "dash"}),
            "Đoạn ranh trùng lặp",
        ),
        QgsRendererCategory(
            "",
            QgsLineSymbol.createSimple({"color": "#fb8c00", "width": "0.7"}),
            "Lỗi đường khác",
        ),
    ]
    layer.setRenderer(QgsCategorizedSymbolRenderer("loai_loi", categories))

    pal = QgsPalLayerSettings()
    pal.fieldName = "loai_loi"
    pal.isExpression = False
    pal.placement = QgsPalLayerSettings.Placement.Line
    pal.setFormat(_make_text_format(size_pt=7.5, color_hex="#880e4f", buffer_mm=0.7))

    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()
    return True


def apply_topo_polygons_style(layer: QgsVectorLayer) -> bool:
    """Apply categorized symbology for polygon topology issues."""
    if layer is None or not layer.isValid():
        return False

    specs = [
        ("CHONG_LAN", "229,57,53,110", "#b71c1c", "0.5", "Chồng lấn thửa đất"),
        ("TRUNG_HINH_HOC", "216,27,96,110", "#880e4f", "0.5", "Trùng hình học"),
        ("KHE_HO", "255,179,0,120", "#e65100", "0.5", "Khe hở nội bộ"),
        ("THUA_MANH", "142,36,170,110", "#4a148c", "0.5", "Thửa mảnh / rác"),
        ("LOI_HINH_HOC", "198,40,40,120", "#7f0000", "0.6", "Hình học không hợp lệ"),
        ("NHA_VUOT_RANH", "30,136,229,110", "#0d47a1", "0.5", "Nhà vượt ranh thửa"),
        ("", "251,140,0,100", "#e65100", "0.4", "Lỗi vùng khác"),
    ]
    categories = [
        QgsRendererCategory(
            code,
            QgsFillSymbol.createSimple(
                {"color": fill_rgba, "outline_color": outline_hex, "outline_width": width}
            ),
            label_vi,
        )
        for code, fill_rgba, outline_hex, width, label_vi in specs
    ]
    layer.setRenderer(QgsCategorizedSymbolRenderer("loai_loi", categories))

    pal = QgsPalLayerSettings()
    pal.fieldName = 'concat("loai_loi", \' (\', round("gia_tri", 2), \')\')'
    pal.isExpression = True
    pal.placement = QgsPalLayerSettings.Placement.OverPoint
    pal.setFormat(_make_text_format(size_pt=7.5, color_hex="#7f0000", buffer_mm=0.7))

    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()
    return True


def apply_style_by_layer_name(layer: QgsMapLayer) -> bool:
    """Dispatch appropriate cadastral style based on layer name."""
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        return False
    lname = layer.name().lower()
    if "topo_point" in lname:
        return apply_topo_points_style(layer)
    if "topo_line" in lname:
        return apply_topo_lines_style(layer)
    if "topo_polygon" in lname:
        return apply_topo_polygons_style(layer)
    if "building" in lname:
        return apply_buildings_style(layer)
    if "dimension" in lname:
        return apply_dimensions_style(layer)
    if "qa" in lname:
        return apply_qa_style(layer)
    return apply_cadastral_style(layer)
