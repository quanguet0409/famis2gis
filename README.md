# Famis DGN to GIS — Stable 1.0.3

Stable QGIS plugin for converting Vietnamese cadastral MicroStation DGN v7/v8 and Famis `.POL` files to GeoPackage / Shapefile in VN-2000 coordinates with Unicode UTF-8 (TCVN3 decoding).

## 1.0.3
- Fixed plugin load failure: `AttributeError: module 'famis2gis' has no attribute 'classFactory'` / `ModuleNotFoundError: No module named 'famis2gis.exporter'`.
- Bundled core renamed to `famis_core`; all internal imports are package-safe, so the plugin no longer shadows itself when installed under `python/plugins/famis2gis`.

## Scope
- Single-sheet DGN/POL conversion (`famis_to_gis`).
- Parcel labels Level 13, boundaries Level 10, `.POL` owner/address records.
- No batch, QML, topology or export extras — use the `1.2.x` line for those features.

Author: quanguet0409 — quangpm.09@gmail.com
License: GPL v3
