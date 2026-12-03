# Famis DGN to GIS — QGIS Plugin & Standalone Engine (v1.2.0)

[![QGIS](https://img.shields.io/badge/QGIS-3.16%20--%204.x-green.svg)](https://plugins.qgis.org/)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://python.org)

**Famis DGN to GIS** là bộ công cụ chuyển đổi, kiểm tra và tự động sửa lỗi topology bản đồ địa chính Việt Nam từ định dạng MicroStation Famis (`.DGN` v7/v8 và `.POL`) hoặc bất kỳ lớp polygon nào trong QGIS sang GIS (`.gpkg`, `.shp`), bảng kê Excel/CSV và Google Earth KML/KMZ chuẩn hệ tọa độ **VN-2000** và tiếng Việt **Unicode UTF-8**.

---

## Tính năng nổi bật (v1.2.0)
- **Đọc trực tiếp DGN v7/v8:** Sử dụng engine `ezdgn`, không phụ thuộc driver thương mại ODA Teigha của GDAL.
- **Kiểm tra & Sửa lỗi Topology địa chính 2 tầng (Line + Polygon):**
  - **Tầng Line (trước đóng vùng):** Bắt dính đầu ranh hở (`DANGLE_UNDERSHOOT`, hỗ trợ kéo dài tia & giao góc 2 cạnh cùng hụt), cắt râu thò thừa (`DANGLE_OVERSHOOT`), loại đoạn ranh trùng (`DUPLICATE_LINE`).
  - **Tầng Polygon (12 loại lỗi):** Hình học tự cắt (`LOI_HINH_HOC`), trùng hình học (`TRUNG_HINH_HOC`), chồng lấn (`CHONG_LAN`), khe hở nội bộ (`KHE_HO`), thửa mảnh (`THUA_MANH`), trùng/thiếu số thửa (`TRUNG_SO_THUA`, `THIEU_SO_THUA`), đỉnh trùng (`DINH_TRUNG`), cạnh siêu ngắn (`CANH_SIEU_NGAN`), góc nhọn (`GOC_NHON`), nhà vượt ranh (`NHA_VUOT_RANH`), chênh diện tích (`CHENH_DIEN_TICH`).
  - **Sửa an toàn theo ngưỡng & ưu tiên thuộc tính:** Giữ nguyên toàn bộ thuộc tính gốc, ưu tiên giữ thửa có `so_thua`, `chu_su_dung`, `dien_tich_pl`, `loai_dat`; hỗ trợ sửa liên tờ khi gộp toàn xã.
  - **Xuất lớp lỗi & Báo cáo đối soát Trước/Sau:** GeoPackage 3 lớp (`topo_points`, `topo_lines`, `topo_polygons`) kèm style QML trực quan + báo cáo Excel (`.xlsx`) 3 sheet & HTML (`.html`).
- **Bảng chọn VN-2000 đầy đủ:** Hỗ trợ **34 tỉnh/thành mới** (theo Thông tư `24/2025/TT-BNNMT`) và **63 tỉnh/thành cũ** cùng tùy chọn EPSG tùy chỉnh; chuẩn hóa tham số `+towgs84` khớp `proj.db`.
- **Chuyển đổi hàng loạt thư mục DGN/POL:** Tự động quét thư mục DGN, ghép file `.POL` cùng tên, hỗ trợ gộp toàn xã thành 1 GeoPackage duy nhất hoặc xuất từng tờ riêng.
- **Tách lớp phụ trợ & Kiểm lỗi QA/QC:** Lớp thửa đất (`parcels`), nhà (`buildings`, Level 14/15), kích thước cạnh (`dimensions`, Level 57), cảnh báo QA/QC (`qa_issues`).
- **Tự động tô màu & nhãn QML:** Tô màu theo mã loại đất (`ONT`, `ODT`, `LUC`, `CLN`, `DGT`, `SON`...) và nhãn 2 dòng (`số thửa / diện tích + loại đất`), lưu sẵn vào GeoPackage `layer_styles` và file `.qml`.
- **Basemap đối soát:** Menu **Địa chính Famis -> Basemap đối soát** nạp nhanh Google Satellite, Google Hybrid, Google Maps, OpenStreetMap, Esri World Imagery.
- **Xuất Excel / CSV & Google Earth:** Xuất `.xlsx`, `.csv` UTF-8 BOM, và `.kmz`/`.kml` WGS84 kèm popup thông tin thửa.

---

## Cài đặt trên QGIS
1. Tải file `famis2gis.zip` từ trang [Releases](https://github.com/quanguet0409/famis2gis/releases) hoặc QGIS Plugins Repository.
2. Mở QGIS -> **Plugins** -> **Manage and Install Plugins...** -> **Install from ZIP**.
3. Chọn `famis2gis.zip` -> **Install Plugin**.

## Thư viện phụ trợ
```bash
pip install ezdgn openpyxl shapely
```

## Sử dụng từ dòng lệnh (CLI)
```bash
python -m famis2gis.cli path/to/dgn_dir --pol path/to/pol_dir -o output/ --epsg 9209 --merge --aux --qa --fix-topo --snap-tol 0.5 --topo-report --excel --kml
```

## Tác giả & Bản quyền
- **Tác giả:** quanguet0409
- **Email:** quangpm.09@gmail.com
- **Giấy phép:** GNU General Public License v3.0 (GPLv3)
