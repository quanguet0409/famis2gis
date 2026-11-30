"""Famis .POL binary file reader to extract parcel owners, legal areas, and bounding boxes."""

import os
import struct
import re
import logging
from typing import Any
from famis2gis.tcvn3 import decode_tcvn3

logger = logging.getLogger(__name__)

POL_PATTERN = re.compile(rb'<\x00\x00\x00\x01\x00\x00\x00....')
POL_MARKER_LEN = 12

def read_pol_file(pol_path: str) -> list[dict[str, Any]]:
    """
    Parse Famis .POL binary file and extract parcel records.
    Returns list of dicts:
        {
            'index': int,
            'chu_su_dung': str,
            'dia_chi': str,
            'dien_tich_pl': float,
            'bbox': (min_x, min_y, max_x, max_y),
            'centroid': (center_x, center_y)
        }
    """
    if not os.path.exists(pol_path):
        return []

    try:
        with open(pol_path, "rb") as f:
            buf = f.read()
    except (OSError, IOError) as err:
        logger.debug("Cannot read POL file %s: %s", pol_path, err)
        return []

    matches = list(POL_PATTERN.finditer(buf))
    records = []

    for i, m in enumerate(matches):
        pos = m.start()
        
        # Bounding box & area are in the 64 bytes immediately preceding the marker
        dien_tich_pl = 0.0
        min_x = min_y = max_x = max_y = 0.0
        
        if pos >= 64:
            prefix = buf[pos-64:pos]
            try:
                # Layout: 4 ints (c1, c2, c3, c4) then double area (8 bytes), then padding
                c1, c2, c3, c4 = struct.unpack("<4i", prefix[0:16])
                area_val = struct.unpack("<d", prefix[16:24])[0]
                if 0 < area_val < 1000000:
                    dien_tich_pl = round(area_val, 2)
                
                # Check coords: in VN-2000, X is ~500k-600k (50m-60m cm), Y is ~2m-2.4m (200m-240m cm)
                coords_x = [c / 100.0 for c in (c1, c3)]
                coords_y = [c / 100.0 for c in (c2, c4)]
                min_x = min(coords_x)
                max_x = max(coords_x)
                min_y = min(coords_y)
                max_y = max(coords_y)
            except (struct.error, ValueError, TypeError) as err:
                logger.debug("Failed unpacking prefix at pos %d: %s", pos, err)

        # 2. Extract name (up to 50 bytes)
        start_name = pos + POL_MARKER_LEN
        name_raw = buf[start_name:start_name+50].split(b'\x00')[0]
        name = decode_tcvn3(name_raw)

        # 3. Extract address (up to 50 bytes after name)
        addr_raw = buf[start_name+50:start_name+100].split(b'\x00')[0]
        addr = decode_tcvn3(addr_raw)

        center_x = (min_x + max_x) / 2.0 if max_x > min_x else min_x
        center_y = (min_y + max_y) / 2.0 if max_y > min_y else min_y

        records.append({
            'index': i + 1,
            'chu_su_dung': name,
            'dia_chi': addr,
            'dien_tich_pl': dien_tich_pl,
            'bbox': (min_x, min_y, max_x, max_y),
            'centroid': (center_x, center_y)
        })

    return records
