"""Compatibility import layer for the famis2gis core package.

Inside an installed QGIS plugin the core is bundled as ``famis_core`` so that
it can never shadow the plugin package itself (both would be named
``famis2gis``). In the source tree the core stays as ``famis2gis`` for the CLI
and standalone tests.
"""

import importlib
import os
import sys

_module_dir = os.path.dirname(os.path.abspath(__file__))

if os.path.isdir(os.path.join(_module_dir, "famis_core")):
    _core_pkg = ("." + "famis_core") if __package__ else "famis_core"
elif os.path.isdir(os.path.join(_module_dir, "famis2gis")):
    _core_pkg = ("." + "famis2gis") if __package__ else "famis2gis"
else:
    _parent_dir = os.path.dirname(_module_dir)
    if _parent_dir not in sys.path:
        sys.path.insert(0, _parent_dir)
    _core_pkg = "famis2gis"


def _load(module_name):
    if __package__ and _core_pkg.startswith("."):
        return importlib.import_module(_core_pkg + "." + module_name, __package__)
    return importlib.import_module(_core_pkg + "." + module_name)


exporter = _load("exporter")
parcel_builder = _load("parcel_builder")
vn2000 = _load("vn2000")
topology = _load("topology")

export_dataset_to_gpkg = exporter.export_dataset_to_gpkg
export_to_gpkg = exporter.export_to_gpkg
export_topology_issues_to_gpkg = exporter.export_topology_issues_to_gpkg
export_topology_report_excel = exporter.export_topology_report_excel
export_topology_report_html = exporter.export_topology_report_html
export_to_csv = exporter.export_to_csv
export_to_excel = exporter.export_to_excel
export_to_kml_kmz = exporter.export_to_kml_kmz

build_cadastral_dataset = parcel_builder.build_cadastral_dataset

get_province_labels = vn2000.get_province_labels
resolve_vn2000_epsg = vn2000.resolve_vn2000_epsg

check_line_topology = topology.check_line_topology
check_parcel_topology = topology.check_parcel_topology
fix_parcel_topology = topology.fix_parcel_topology
