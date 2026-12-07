# Changelog — Famis DGN to GIS

## [1.2.1] - 2026-12-03

### Sửa lỗi
- Khắc phục `AttributeError: module 'famis2gis' has no attribute 'classFactory'` và `ModuleNotFoundError: No module named 'famis2gis.exporter'` khi nạp plugin trong QGIS (đặc biệt sau khi cài đè bản cũ).
- Lõi đóng gói đổi tên từ `famis2gis` sang `famis_core`; toàn bộ thuật toán Processing dùng chung `_core_imports.py` để chọn đúng gói lõi (bundled/source), không còn `sys.path` tự chèn làm shadow package.
- Thêm test hồi quy mô phỏng thư mục plugin nằm trong `sys.path` trước khi import `classFactory`.

---

## [1.2.0] - 2026-12-03 (Experimental)

### Tính năng mới
- **Bộ kiểm tra & tự động sửa lỗi Topology địa chính 2 tầng (Line + Polygon):**
  - **Tầng Line (trước đóng vùng):** Phát hiện và sửa đầu ranh hở (`DANGLE_UNDERSHOOT` — kéo dài tia & giao góc 2 cạnh cùng hụt), cắt râu thừa (`DANGLE_OVERSHOOT`), loại đoạn ranh trùng (`DUPLICATE_LINE`), cảnh báo đầu hở xa (`DANGLE_OPEN`) và đoạn siêu ngắn (`MICRO_SEGMENT`).
  - **Tầng Polygon (12 loại lỗi):** `LOI_HINH_HOC`, `TRUNG_HINH_HOC`, `CHONG_LAN`, `KHE_HO`, `THUA_MANH`, `TRUNG_SO_THUA`, `THIEU_SO_THUA`, `DINH_TRUNG`, `CANH_SIEU_NGAN`, `GOC_NHON`, `NHA_VUOT_RANH`, `CHENH_DIEN_TICH`.
  - **Sửa an toàn theo ngưỡng & ưu tiên thuộc tính:** Giữ nguyên toàn bộ thuộc tính gốc của lớp QGIS; ưu tiên giữ thửa có `so_thua`, `chu_su_dung`, `dien_tich_pl`, `loai_dat`; chỉ cắt chồng lấn `<= max_overlap_fix_area`, lấp khe hở nội bộ `<= max_gap_area`, gộp thửa mảnh `<= max_sliver_area` (không gộp đất giao thông/sông ngòi `DGT`, `SON`, `DTL`).
- **2 công cụ Processing & nút Toolbar mới:**
  - `Kiểm tra Topology địa chính` (`famis_check_topology`) — chạy trên mọi lớp polygon trong QGIS.
  - `Sửa lỗi Topology địa chính` (`famis_fix_topology`) — sửa tự động và xuất lớp sạch + lớp lỗi + báo cáo.
- **Tích hợp vào chuyển đổi DGN/POL đơn tờ & hàng loạt:**
  - Thêm tham số `FIX_TOPOLOGY`, `SNAP_TOLERANCE`, `EXPORT_TOPO_REPORT` cho `famis_to_gis` và `famis_batch_to_gis`.
  - Hỗ trợ sửa topology liên tờ khi gộp toàn xã thành 1 GeoPackage.
- **Xuất lớp lỗi & Báo cáo đối soát Trước/Sau:**
  - GeoPackage 3 lớp (`topo_points`, `topo_lines`, `topo_polygons`) kèm QML style trực quan.
  - Báo cáo Excel (`.xlsx`) 3 sheet (`Tong hop truoc sau`, `Chi tiet loi`, `Nhat ky sua`) và HTML (`.html`).
- **CLI:** Thêm `--fix-topo`, `--snap-tol`, `--topo-report`.

### Tối ưu & Sửa lỗi
- Tối ưu `STRtree` trong `parcel_builder.py` và `topology.py`, transaction GPKG và ghi Excel $O(N)$ trong `exporter.py`.
- Xử lý an toàn `remove_repeated_points` trên thửa mảnh hẹp (`_safe_clean_vertices`) và dọn đỉnh trùng sau cắt ghép (`POST_CLEAN_VERTICES`).
- Đánh dấu `experimental=True` trong `metadata.txt` để thử nghiệm thực tế.

---

## [1.1.1] - 2026-12-03
- Khắc phục lỗi `ModuleNotFoundError: No module named 'famis2gis.exporter'` khi nạp plugin từ thư mục `plugins/famis2gis` trong QGIS.
- Chuyển toàn bộ import nội bộ sang relative import để tách biệt gói plugin và lõi `famis2gis`.

## [1.1.0] - 2026-12-03
- Thêm bộ chọn hệ tọa độ **VN-2000** cho **34 tỉnh/thành mới** (TT `24/2025/TT-BNNMT`) và **63 tỉnh/thành cũ**, chuẩn hóa dấu xoay `+towgs84`.
- Thêm chuyển đổi hàng loạt thư mục DGN/POL (`famis_batch_to_gis`) với tùy chọn gộp toàn xã.
- Thêm tự động tô màu & nhãn 2 dòng QML theo loại đất (`ONT`, `ODT`, `LUC`, `CLN`, `DGT`, `SON`...).
- Tách lớp nhà (`buildings`, Level 14/15), kích thước cạnh (`dimensions`, Level 57) và kiểm tra QA/QC (`qa_issues`).
- Thêm xuất Excel (`.xlsx`), CSV UTF-8 BOM, Google Earth KML/KMZ (`famis_export_excel`, `famis_export_kml`) và menu Basemap đối soát.
- Tương thích đầy đủ Qt6 / QGIS 4.

## [1.0.0] - 2026-11-30
- Phát hành đầu tiên: đọc DGN v7/v8 qua `ezdgn`, đóng vùng thửa đất Level 10, ghép nhãn Level 13 và file `.POL` (TCVN3 -> Unicode UTF-8), xuất GeoPackage/Shapefile.
