"""Command-line interface for famis2gis."""

import argparse
import os
import glob
import sys

from famis2gis.parcel_builder import build_cadastral_parcels
from famis2gis.exporter import export_to_gpkg, export_to_shp

def process_file(
    dgn_path: str,
    pol_path: str | None,
    output_dir: str,
    format_type: str = "gpkg",
    epsg: int = 9210
) -> str:
    """Process a single DGN file and export to GIS format."""
    base_name = os.path.splitext(os.path.basename(dgn_path))[0]
    out_ext = ".gpkg" if format_type == "gpkg" else ".shp"
    out_path = os.path.join(output_dir, f"{base_name}{out_ext}")

    print(f"[*] Processing {dgn_path}...")
    parcels = build_cadastral_parcels(dgn_path, pol_path=pol_path)
    print(f"    - Extracted {len(parcels)} parcels.")

    if format_type == "gpkg":
        export_to_gpkg(parcels, out_path, epsg=epsg)
    else:
        export_to_shp(parcels, out_path, epsg=epsg)

    print(f"[+] Exported to: {out_path}")
    return out_path

def main():
    parser = argparse.ArgumentParser(
        description="famis2gis: Convert Famis/MicroStation DGN & POL cadastral maps to GIS."
    )
    parser.add_argument("input", help="Path to .DGN file or directory containing .DGN files")
    parser.add_argument("--pol", help="Path to corresponding .POL file or folder", default=None)
    parser.add_argument("-o", "--output", help="Output directory", default="output")
    parser.add_argument("-f", "--format", choices=["gpkg", "shp"], default="gpkg", help="Output format")
    parser.add_argument("--epsg", type=int, default=9210, help="VN-2000 EPSG code (default: 9210 for Hung Yen)")

    args = parser.parse_args()

    os.makedirs(args.output, exist_ok=True)

    if os.path.isdir(args.input):
        dgn_files = glob.glob(os.path.join(args.input, "**", "*.dgn"), recursive=True)
        dgn_files += glob.glob(os.path.join(args.input, "**", "*.DGN"), recursive=True)
        dgn_files = sorted(list(set(dgn_files)))
        
        print(f"Found {len(dgn_files)} DGN files in {args.input}")
        for dgn in dgn_files:
            # Try to auto-match pol if pol folder was given
            pol_file = None
            if args.pol and os.path.isdir(args.pol):
                base = os.path.splitext(os.path.basename(dgn))[0]
                cand = os.path.join(args.pol, f"{base}.pol")
                if not os.path.exists(cand):
                    cand = os.path.join(args.pol, f"{base}.POL")
                if os.path.exists(cand):
                    pol_file = cand
            elif args.pol and os.path.isfile(args.pol):
                pol_file = args.pol

            process_file(dgn, pol_file, args.output, format_type=args.format, epsg=args.epsg)
    elif os.path.isfile(args.input):
        process_file(args.input, args.pol, args.output, format_type=args.format, epsg=args.epsg)
    else:
        print(f"Error: input path not found: {args.input}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
