"""DGN entity extractor using ezdgn to extract cadastral boundary lines, text labels, and dimensions."""

import os
import logging
from typing import Any
import ezdgn
from shapely.geometry import LineString, Point
from famis2gis.tcvn3 import decode_tcvn3

logger = logging.getLogger(__name__)

def extract_dgn_elements(
    dgn_path: str,
    boundary_level: int = 10,
    divider_level: int = 13,
    label_levels: tuple[int, ...] = (13, 28, 39, 48),
    dimension_level: int = 57,
) -> dict[str, Any]:
    """
    Extract lines, text labels, and dimensions from DGN v7/v8 file.
    Returns:
        {
            'boundary_lines': list[LineString],
            'divider_lines': list[LineString],
            'labels': list[dict],
            'dimensions': list[dict]
        }
    """
    if not os.path.exists(dgn_path):
        raise FileNotFoundError(f"DGN file not found: {dgn_path}")

    doc = ezdgn.open_document(dgn_path)
    if not doc.models:
        return {
            "boundary_lines": [],
            "divider_lines": [],
            "labels": [],
            "dimensions": []
        }

    model = doc.models[0]

    boundary_lines: list[LineString] = []
    divider_lines: list[LineString] = []
    labels: list[dict[str, Any]] = []
    dimensions: list[dict[str, Any]] = []

    for entity in model.entities:
        dxftype = entity.dxftype()
        level = entity.level

        # Extract lines / linestrings
        if dxftype in ("LINE", "LINE_STRING"):
            if not hasattr(entity, "data") or not hasattr(entity.data, "vertices"):
                continue
            
            verts = entity.data.vertices
            if len(verts) < 2:
                continue

            # Coordinates in master units (meters)
            pts = [(v.master[0], v.master[1]) for v in verts]
            line_geom = LineString(pts)

            if level == boundary_level:
                boundary_lines.append(line_geom)
            elif level in (divider_level, 13, 14):
                # Detect horizontal label divider line
                dx = abs(pts[-1][0] - pts[0][0])
                dy = abs(pts[-1][1] - pts[0][1])
                length = (dx**2 + dy**2)**0.5
                if 1.0 <= length <= 10.0 and dy <= 0.5:
                    divider_lines.append(line_geom)

        # Extract complex chains if any on boundary level
        elif dxftype == "COMPLEX_CHAIN" and level == boundary_level:
            if hasattr(model, "children"):
                try:
                    for comp in model.children(entity):
                        if hasattr(comp, "data") and hasattr(comp.data, "vertices"):
                            pts = [(v.master[0], v.master[1]) for v in comp.data.vertices]
                            if len(pts) >= 2:
                                boundary_lines.append(LineString(pts))
                except (AttributeError, TypeError, ValueError) as err:
                    logger.debug("Failed extracting complex chain child: %s", err)

        # Extract text labels
        elif dxftype == "TEXT":
            if not hasattr(entity, "data"):
                continue
            
            raw_text = getattr(entity.data, "text", "")
            raw_bytes = getattr(entity.data, "text_bytes", None)
            
            # Prefer raw_bytes if available for exact 1-byte TCVN3
            if raw_bytes:
                decoded_text = decode_tcvn3(raw_bytes)
            else:
                decoded_text = decode_tcvn3(raw_text)

            if not decoded_text:
                continue

            origin = getattr(entity.data, "origin", None)
            if not origin:
                continue
            
            pt = Point(origin.master[0], origin.master[1])

            if level in label_levels:
                labels.append({
                    "text": decoded_text,
                    "raw_text": raw_text,
                    "point": pt,
                    "level": level
                })
            elif level == dimension_level:
                val = 0.0
                try:
                    val = float(decoded_text.replace(",", "."))
                except ValueError:
                    pass
                dimensions.append({
                    "text": decoded_text,
                    "point": pt,
                    "value": val,
                    "level": level
                })

    return {
        "boundary_lines": boundary_lines,
        "divider_lines": divider_lines,
        "labels": labels,
        "dimensions": dimensions
    }
