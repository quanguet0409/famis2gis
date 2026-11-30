"""TCVN3 (ABC) to Unicode converter for Famis cadastral text and owner records."""

# Byte mapping for TCVN3 / ABC characters to Unicode precomposed
FAMIS_TCVN3_MAP = {
    # Uppercase vowels with marks & consonants
    0xa1: 'Ă',
    0xa2: 'Â',
    0xa3: 'Ê',
    0xa4: 'Ô',
    0xa5: 'Ơ',
    0xa6: 'Ư',
    0xa7: 'Đ',
    0xae: 'đ',
    # a
    0xb5: 'à', 0xb6: 'ả', 0xb7: 'ã', 0xb8: 'á', 0xb9: 'ạ',
    # ă
    0xa8: 'ă', 0xbb: 'ằ', 0xbc: 'ẳ', 0xbd: 'ẵ', 0xbe: 'ắ', 0xc6: 'ặ',
    # â
    0xa9: 'â', 0xc7: 'ầ', 0xc8: 'ẩ', 0xc9: 'ẫ', 0xca: 'ấ', 0xcb: 'ậ',
    # e
    0xcc: 'è', 0xcd: 'ẻ', 0xce: 'ẽ', 0xcf: 'é', 0xd0: 'ẹ',
    # ê
    0xaa: 'ê', 0xd1: 'ề', 0xd2: 'ể', 0xd3: 'ể', 0xd4: 'ễ', 0xd5: 'ế', 0xd6: 'ệ',
    # i
    0xd7: 'í', 0xd8: 'ì', 0xd9: 'ỉ', 0xdc: 'ĩ', 0xdd: 'í', 0xde: 'ị',
    # o
    0xdf: 'ó', 0xe0: 'ò', 0xe1: 'ỏ', 0xe2: 'õ', 0xe3: 'ó', 0xe4: 'ọ',
    # ô
    0xab: 'ô', 0xe5: 'ồ', 0xe6: 'ổ', 0xe7: 'ỗ', 0xe8: 'ố', 0xe9: 'ộ',
    # ơ
    0xac: 'ơ', 0xea: 'ờ', 0xeb: 'ở', 0xec: 'ỡ', 0xed: 'ớ', 0xee: 'ợ',
    # u
    0xef: 'ù', 0xf0: 'ủ', 0xf1: 'ủ', 0xf2: 'ũ', 0xf3: 'ú', 0xf4: 'ụ',
    # ư
    0xad: 'ư', 0xf5: 'ừ', 0xf6: 'ử', 0xf7: 'ữ', 0xf8: 'ứ', 0xf9: 'ự',
    # y
    0xfa: 'ỳ', 0xfb: 'ỷ', 0xfc: 'ỹ', 0xfd: 'ý', 0xfe: 'ỵ',
}

def decode_tcvn3(text_or_bytes: str | bytes) -> str:
    """Decode a TCVN3 (ABC) string or bytes to standard UTF-8 Unicode string."""
    if not text_or_bytes:
        return ""
    
    if isinstance(text_or_bytes, str):
        # Treat as raw latin1 / windows-1252 bytes
        try:
            raw = text_or_bytes.encode('latin1')
        except UnicodeEncodeError:
            raw = text_or_bytes.encode('utf-8', errors='ignore')
    else:
        raw = text_or_bytes

    chars = []
    for b in raw:
        if b in FAMIS_TCVN3_MAP:
            chars.append(FAMIS_TCVN3_MAP[b])
        elif 32 <= b <= 126:
            chars.append(chr(b))
        elif b in (9, 10, 13):
            chars.append(chr(b))
        elif b == 0:
            break
        else:
            # Fallback
            pass
    return "".join(chars).strip()
