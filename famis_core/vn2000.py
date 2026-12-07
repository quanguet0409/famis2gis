"""VN-2000 provincial central meridian registry and SpatialReference resolver."""

from typing import Any
from osgeo import osr

MERIDIAN_TO_EPSG: dict[float, int] = {
    102.00: 5896,
    103.00: 9205,
    104.00: 9206,
    104.50: 9207,
    104.75: 9208,
    105.00: 5897,
    105.50: 9209,
    105.75: 9210,
    106.00: 9211,
    106.25: 9212,
    106.50: 9213,
    107.00: 9214,
    107.25: 9215,
    107.50: 9216,
    107.75: 5899,
    108.00: 5898,
    108.25: 9217,
    108.50: 9218,
}

# 34 provinces/cities effective 01/07/2025 (Circular 24/2025/TT-BNNMT)
_NEW_34_RAW: list[tuple[str, str, float]] = [
    ("An Giang", "104°45'", 104.75),
    ("Bắc Ninh", "107°00'", 107.00),
    ("Cà Mau", "104°30'", 104.50),
    ("Cao Bằng", "105°45'", 105.75),
    ("Đắk Lắk", "108°30'", 108.50),
    ("Điện Biên", "103°00'", 103.00),
    ("Đồng Nai", "107°45'", 107.75),
    ("Đồng Tháp", "105°00'", 105.00),
    ("Gia Lai", "108°15'", 108.25),
    ("Hà Tĩnh", "105°30'", 105.50),
    ("Hưng Yên", "105°30'", 105.50),
    ("Khánh Hòa", "108°15'", 108.25),
    ("Lai Châu", "104°45'", 104.75),
    ("Lạng Sơn", "107°15'", 107.25),
    ("Lào Cai", "104°45'", 104.75),
    ("Lâm Đồng", "107°45'", 107.75),
    ("Nghệ An", "104°45'", 104.75),
    ("Ninh Bình", "105°00'", 105.00),
    ("Phú Thọ", "104°45'", 104.75),
    ("Quảng Ngãi", "108°00'", 108.00),
    ("Quảng Ninh", "107°45'", 107.75),
    ("Quảng Trị", "106°00'", 106.00),
    ("Sơn La", "104°00'", 104.00),
    ("Tây Ninh", "105°45'", 105.75),
    ("Thái Nguyên", "106°30'", 106.50),
    ("Thanh Hóa", "105°00'", 105.00),
    ("TP. Cần Thơ", "105°00'", 105.00),
    ("TP. Đà Nẵng", "107°45'", 107.75),
    ("TP. Hà Nội", "105°00'", 105.00),
    ("TP. Hải Phòng", "105°45'", 105.75),
    ("TP. Hồ Chí Minh", "105°45'", 105.75),
    ("TP. Huế", "107°00'", 107.00),
    ("Tuyên Quang", "106°00'", 106.00),
    ("Vĩnh Long", "105°30'", 105.50),
]

# 63 legacy provinces/cities (Circular 973/2001/TT-TCDC & 25/2014/TT-BTNMT)
_LEGACY_63_RAW: list[tuple[str, str, float]] = [
    ("An Giang", "104°45'", 104.75),
    ("Bà Rịa - Vũng Tàu", "107°45'", 107.75),
    ("Bạc Liêu", "105°00'", 105.00),
    ("Bắc Giang", "107°00'", 107.00),
    ("Bắc Kạn", "106°30'", 106.50),
    ("Bắc Ninh", "105°30'", 105.50),
    ("Bến Tre", "105°45'", 105.75),
    ("Bình Định", "108°15'", 108.25),
    ("Bình Dương", "105°45'", 105.75),
    ("Bình Phước", "106°15'", 106.25),
    ("Bình Thuận", "108°30'", 108.50),
    ("Cà Mau", "104°30'", 104.50),
    ("Cao Bằng", "105°45'", 105.75),
    ("Đắk Lắk", "108°30'", 108.50),
    ("Đắk Nông", "108°30'", 108.50),
    ("Điện Biên", "103°00'", 103.00),
    ("Đồng Nai", "107°45'", 107.75),
    ("Đồng Tháp", "105°00'", 105.00),
    ("Gia Lai", "108°30'", 108.50),
    ("Hà Giang", "105°30'", 105.50),
    ("Hà Nam", "105°00'", 105.00),
    ("Hà Tĩnh", "105°30'", 105.50),
    ("Hải Dương", "105°30'", 105.50),
    ("Hậu Giang", "105°00'", 105.00),
    ("Hòa Bình", "106°00'", 106.00),
    ("Hưng Yên", "105°30'", 105.50),
    ("Khánh Hòa", "108°15'", 108.25),
    ("Kiên Giang", "104°30'", 104.50),
    ("Kon Tum", "107°30'", 107.50),
    ("Lai Châu", "103°00'", 103.00),
    ("Lạng Sơn", "107°15'", 107.25),
    ("Lào Cai", "104°45'", 104.75),
    ("Lâm Đồng", "107°45'", 107.75),
    ("Long An", "105°45'", 105.75),
    ("Nam Định", "105°30'", 105.50),
    ("Nghệ An", "104°45'", 104.75),
    ("Ninh Bình", "105°00'", 105.00),
    ("Ninh Thuận", "108°15'", 108.25),
    ("Phú Thọ", "104°45'", 104.75),
    ("Phú Yên", "108°30'", 108.50),
    ("Quảng Bình", "106°00'", 106.00),
    ("Quảng Nam", "107°45'", 107.75),
    ("Quảng Ngãi", "108°00'", 108.00),
    ("Quảng Ninh", "107°45'", 107.75),
    ("Quảng Trị", "106°15'", 106.25),
    ("Sóc Trăng", "105°30'", 105.50),
    ("Sơn La", "104°00'", 104.00),
    ("Tây Ninh", "105°30'", 105.50),
    ("Thái Bình", "105°30'", 105.50),
    ("Thái Nguyên", "106°30'", 106.50),
    ("Thanh Hóa", "105°00'", 105.00),
    ("Thừa Thiên Huế", "107°00'", 107.00),
    ("Tiền Giang", "105°45'", 105.75),
    ("TP. Cần Thơ", "105°00'", 105.00),
    ("TP. Đà Nẵng", "107°45'", 107.75),
    ("TP. Hà Nội", "105°00'", 105.00),
    ("TP. Hải Phòng", "105°45'", 105.75),
    ("TP. Hồ Chí Minh", "105°45'", 105.75),
    ("Trà Vinh", "105°30'", 105.50),
    ("Tuyên Quang", "106°00'", 106.00),
    ("Vĩnh Long", "105°30'", 105.50),
    ("Vĩnh Phúc", "105°00'", 105.00),
    ("Yên Bái", "104°45'", 104.75),
]


def _build_province_entries() -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for name, meridian_str, lon_0 in _NEW_34_RAW:
        epsg = MERIDIAN_TO_EPSG[lon_0]
        entries.append({
            "label": f"[Mới 2025] {name} ({meridian_str} - EPSG:{epsg})",
            "name": name,
            "group": "new_34",
            "meridian_str": meridian_str,
            "lon_0": lon_0,
            "epsg": epsg,
        })
    for name, meridian_str, lon_0 in _LEGACY_63_RAW:
        epsg = MERIDIAN_TO_EPSG[lon_0]
        entries.append({
            "label": f"[Cũ 63 tỉnh] {name} ({meridian_str} - EPSG:{epsg})",
            "name": name,
            "group": "legacy_63",
            "meridian_str": meridian_str,
            "lon_0": lon_0,
            "epsg": epsg,
        })
    return entries


VN2000_PROVINCES: list[dict[str, Any]] = _build_province_entries()


def get_province_labels() -> list[str]:
    """Return dropdown labels: index 0 is custom CRS, 1..34 new provinces, 35..97 legacy."""
    return ["Tùy chỉnh theo ô Hệ tọa độ bên dưới"] + [
        entry["label"] for entry in VN2000_PROVINCES
    ]


def resolve_vn2000_epsg(province_index: int | None = None, fallback_epsg: int = 9209) -> int:
    """Resolve EPSG code from province dropdown index (0 or None uses fallback_epsg)."""
    if province_index is None or province_index <= 0:
        return fallback_epsg
    idx = province_index - 1
    if 0 <= idx < len(VN2000_PROVINCES):
        return int(VN2000_PROVINCES[idx]["epsg"])
    return fallback_epsg


def get_vn2000_srs(epsg: int = 9209, lon_0: float | None = None) -> osr.SpatialReference:
    """Create an OSR SpatialReference for VN-2000 TM-3 with traditional GIS axis order."""
    srs = osr.SpatialReference()
    res = srs.ImportFromEPSG(int(epsg))
    if res != 0:
        meridian = lon_0 if lon_0 is not None else 105.5
        proj_str = (
            f"+proj=tmerc +lat_0=0 +lon_0={meridian} +k=0.9999 +x_0=500000 +y_0=0 "
            "+ellps=WGS84 +towgs84=-191.90441429,-39.30318279,-111.45032835,"
            "0.00928836,-0.01975479,0.00427372,0.252906278 +units=m +no_defs"
        )
        srs.ImportFromProj4(proj_str)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return srs
