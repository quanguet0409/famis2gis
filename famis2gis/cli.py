"""Command-line interface for famis2gis."""

import argparse
import os
import glob
import sys

from famis2gis.parcel_builder import build_cadastral_dataset
from famis2gis.exporter import (
    export_to_gpkg,
    export_to_shp,
    export_dataset_to_gpkg,
    export_to_excel,
    export_to_csv,
    export_to_kml_kmz,
)


def _find_matching_pol(dgn_path: str, pol_arg: str | None) -> str | None:
    if pol_arg and os.path.isdir(pol_arg):
        base = os.path.splitext(os.path.basename(dgn_path))[0]
        for ext in (".pol", ".POL"):
            cand = os.path.join(pol_arg, f"{base}{ext}")
            if os.path.exists(cand):
                return cand
    elif pol_arg and os.path.isfile(pol_arg):
        return pol_arg
    return None


def process_file(
    dgn_path: str,
    pol_path: str | None,
    output_dir: str,
    format_type: str = "gpkg",
    epsg: int = 9209,
    include_aux: bool = False,
    include_qa: bool = False,
    export_excel: bool = False,
    export_kml: bool = False,
) -> str:
    """Process a single DGN file and export to GIS format."""
    base_name = os.path.splitext(os.path.basename(dgn_path))[0]
    out_ext = ".gpkg" if format_type == "gpkg" else ".shp"
    out_path = os.path.join(output_dir, f"{base_name}{out_ext}")

    print(f"[*] Processing {dgn_path}...")
    dataset = build_cadastral_dataset(dgn_path, pol_path=pol_path)
    parcels = dataset["parcels"]
    print(f"    - Extracted {len(parcels)} parcels.")

    if format_type == "gpkg":
        if include_aux or include_qa:
            export_dataset_to_gpkg(dataset, out_path, epsg=epsg, include_aux=include_aux, include_qa=include_qa)
        else:
            export_to_gpkg(parcels, out_path, epsg=epsg)
    else:
        export_to_shp(parcels, out_path, epsg=epsg)

    if export_excel:
        export_to_excel(parcels, os.path.join(output_dir, f"{base_name}.xlsx"))
    if export_kml:
        export_to_kml_kmz(parcels, os.path.join(output_dir, f"{base_name}.kmz"), source_epsg=epsg)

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
    parser.add_argument("--epsg", type=int, default=9209, help="VN-2000 EPSG code (default: 9209 for Hung Yen)")
    parser.add_argument("--merge", action="store_true", help="Merge all DGN sheets into one GeoPackage")
    parser.add_argument("--aux", action="store_true", help="Include buildings and dimensions layers")
    parser.add_argument("--qa", action="store_true", help="Include QA/QC issues layer")
    parser.add_argument("--excel", action="store_true", help="Also export Excel (.xlsx)")
    parser.add_argument("--kml", action="store_true", help="Also export KMZ (.kmz)")

    args = parser.parse_args()
    os.makedirs(args.output, exist_ok=True)

    if os.path.isdir(args.input):
        dgn_files = glob.glob(os.path.join(args.input, "**", "*.dgn"), recursive=True)
        dgn_files += glob.glob(os.path.join(args.input, "**", "*.DGN"), recursive=True)
        dgn_files = sorted(list(set(dgn_files)))

        print(f"Found {len(dgn_files)} DGN files in {args.input}")
        if args.merge:
            merged = {"parcels": [], "buildings": [], "dimensions": [], "qa_issues": []}
            for dgn in dgn_files:
                pol_file = _find_matching_pol(dgn, args.pol)
                ds = build_cadastral_dataset(dgn, pol_path=pol_file)
                for key in merged:
                    merged[key].extend(ds[key])
            merged_gpkg = os.path.join(args.output, "toan_xa_merged.gpkg")
            export_dataset_to_gpkg(merged, merged_gpkg, epsg=args.epsg, include_aux=args.aux, include_qa=args.qa)
            if args.excel:
                export_to_excel(merged["parcels"], os.path.join(args.output, "toan_xa_merged.xlsx"))
            if args.kml:
                export_to_kml_kmz(merged["parcels"], os.path.join(args.output, "toan_xa_merged.kmz"), source_epsg=args.epsg)
            print(f"[+] Merged {len(merged['parcels'])} parcels -> {merged_gpkg}")
        else:
            for dgn in dgn_files:
                pol_file = _find_matching_pol(dgn, args.pol)
                process_file(
                    dgn,
                    pol_file,
                    args.output,
                    format_type=args.format,
                    epsg=args.epsg,
                    include_aux=args.aux,
                    include_qa=args.qa,
                    export_excel=args.excel,
                    export_kml=args.kml,
                )
    elif os.path.isfile(args.input):
        process_file(
            args.input,
            args.pol,
            args.output,
            format_type=args.format,
            epsg=args.epsg,
            include_aux=args.aux,
            include_qa=args.qa,
            export_excel=args.excel,
            export_kml=args.kml,
        )
    else:
        print(f"Error: input path not found: {args.input}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
