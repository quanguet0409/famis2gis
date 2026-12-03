"""Main QGIS Plugin class for famis2gis."""

import os
from functools import partial

try:
    from qgis.PyQt.QtGui import QAction, QIcon
except ImportError:
    from qgis.PyQt.QtGui import QIcon
    from qgis.PyQt.QtWidgets import QAction

from qgis.PyQt.QtWidgets import QMenu
from qgis.core import QgsApplication

from .basemap import BASEMAP_SOURCES, add_basemap
from .provider import FamisProvider


class Famis2GisPlugin:
    """QGIS Plugin integrating Famis2GIS Processing tools, menu, toolbar, and basemaps."""

    MENU_NAME = "&Địa chính Famis"

    def __init__(self, iface):
        self.iface = iface
        self.provider = None
        self.actions: list[QAction] = []
        self.basemap_menu: QMenu | None = None
        self.toolbar = None

    def _icon(self) -> QIcon:
        icon_path = os.path.join(os.path.dirname(__file__), "icon.png")
        if os.path.exists(icon_path):
            return QIcon(icon_path)
        return QIcon()

    def _run_alg(self, alg_id: str) -> None:
        import processing

        processing.execAlgorithmDialog(alg_id, {})

    def _load_basemap(self, key: str) -> None:
        active = self.iface.activeLayer() if self.iface is not None else None
        add_basemap(self.iface, key, zoom_to_layer=active)

    def initProcessing(self) -> None:
        self.provider = FamisProvider()
        QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self) -> None:
        self.initProcessing()
        if self.iface is None:
            return

        icon = self._icon()
        self.toolbar = self.iface.addToolBar("Famis2GIS")
        self.toolbar.setObjectName("Famis2GISToolbar")

        alg_entries = [
            ("Chuyển đổi 1 tờ DGN/POL -> GIS", "famis2gis:famis_to_gis", True),
            ("Chuyển đổi hàng loạt thư mục DGN/POL", "famis2gis:famis_batch_to_gis", True),
            ("Kiểm tra Topology địa chính", "famis2gis:famis_check_topology", True),
            ("Sửa lỗi Topology địa chính", "famis2gis:famis_fix_topology", True),
            ("Xuất bảng kê Excel / CSV", "famis2gis:famis_export_excel", False),
            ("Xuất Google Earth (KML / KMZ)", "famis2gis:famis_export_kml", False),
        ]

        for label, alg_id, add_to_toolbar in alg_entries:
            action = QAction(icon, label, self.iface.mainWindow())
            action.triggered.connect(partial(self._run_alg, alg_id))
            self.iface.addPluginToMenu(self.MENU_NAME, action)
            if add_to_toolbar and self.toolbar is not None:
                self.toolbar.addAction(action)
            self.actions.append(action)

        self.basemap_menu = QMenu("Basemap đối soát", self.iface.mainWindow())
        for src in BASEMAP_SOURCES:
            bm_action = QAction(src["name"], self.basemap_menu)
            bm_action.triggered.connect(partial(self._load_basemap, src["key"]))
            self.basemap_menu.addAction(bm_action)

        basemap_root_action = QAction(icon, "Basemap đối soát", self.iface.mainWindow())
        basemap_root_action.setMenu(self.basemap_menu)
        self.iface.addPluginToMenu(self.MENU_NAME, basemap_root_action)
        self.actions.append(basemap_root_action)

    def unload(self) -> None:
        if self.iface is not None:
            for action in self.actions:
                self.iface.removePluginMenu(self.MENU_NAME, action)
                if self.toolbar is not None:
                    self.toolbar.removeAction(action)
            if self.toolbar is not None:
                self.toolbar.deleteLater()
                self.toolbar = None
        self.actions.clear()
        self.basemap_menu = None

        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None
