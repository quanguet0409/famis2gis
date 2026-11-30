# Famis DGN to GIS — QGIS Plugin & Standalone Engine

[![QGIS](https://img.shields.io/badge/QGIS-3.16%2B-green.svg)](https://plugins.qgis.org/)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://python.org)

**Famis DGN to GIS** là công cụ chuyển đổi tự động bản đồ địa chính Việt Nam từ định dạng MicroStation Famis (`.DGN` v7/v8 và `.POL`) sang định dạng GIS (`.gpkg` GeoPackage và `.shp` Shapefile) chuẩn hệ tọa độ **VN-2000** và mã hóa tiếng Việt **UTF-8**.

---

## Tính năng nổi bật
- **Hỗ trợ DGN v8:** Đọc trực tiếp các file DGN v8 (OLE2 Compound Document) qua engine `ezdgn`, không phụ thuộc vào driver thương mại ODA Teigha của GDAL.
- **Tự động đóng vùng thửa đất (Polygonize):** Nối ranh từ Level 10 thành các MultiPolygon hoàn chỉnh, lọc bỏ chi tiết rác.
- **Phân loại nhãn thửa thông minh:** Nhận diện vạch phân số Level 13 để phân tách chính xác số thửa, diện tích pháp lý và mã loại đất (`ONT`, `LUC`, `CLN`, `DGT`...).
- **Giải mã nhị phân `.POL`:** Đọc dữ liệu từ file topology Famis `.POL`, chuyển đổi bảng mã **TCVN3 (ABC) sang Unicode UTF-8**, gán tên chủ sử dụng và địa chỉ thôn xóm vào bảng thuộc tính.
- **Hệ tọa độ VN-2000:** Tự động gán kinh tuyến trục nội bộ tỉnh (mặc định TM-3 Hưng Yên EPSG:9210 hoặc tùy chọn 63 tỉnh/thành).

---

## Cài đặt trên QGIS
1. Tải file `famis2gis.zip` từ trang [Releases](https://github.com/quanguet0409/famis2gis/releases) hoặc Chợ QGIS Plugins.
2. Mở QGIS $\rightarrow$ **Plugins** $\rightarrow$ **Manage and Install Plugins...**
3. Chọn tab **Install from ZIP** $\rightarrow$ Chọn file `famis2gis.zip` $\rightarrow$ Bấm **Install Plugin**.

---

## Cài đặt thư viện phụ trợ
Plugin yêu cầu thư viện Python `ezdgn`:
```bash
pip install ezdgn
```

---

## Sử dụng từ dòng lệnh (CLI)
```bash
python -m famis2gis.cli path/to/dc63.DGN --pol path/to/dc63.POL -o output/ --epsg 9210
```

---

## Tác giả & Bản quyền
- **Tác giả:** quanguet0409
- **Email:** quangpm.09@gmail.com
- **Giấy phép:** GNU General Public License v3.0 (GPLv3)
