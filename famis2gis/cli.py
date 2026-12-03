"""Command-line interface for famis2gis."""

import argparse
import os
import glob
import sys

from .parcel_builder import build_cadastral_dataset
from .topology import fix_parcel_topology
from .exporter import (
    export_to_gpkg,
    export_to_shp,
    export_dataset_to_gpkg,
    export_to_excel,
    export_to_csv,
    export_to_kml_kmz,
    export_topology_issues_to_gpkg,
    export_topology_report_excel,
    export_topology_report_html,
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
    fix_topology: bool = False,
    snap_tolerance: float = 0.5,
    topo_report: bool = False,
) -> str:
    """Process a single DGN file and export to GIS format."""
    base_name = os.path.splitext(os.path.basename(dgn_path))[0]
    out_ext = ".gpkg" if format_type == "gpkg" else ".shp"
    out_path = os.path.join(output_dir, f"{base_name}{out_ext}")

    print(f"[*] Processing {dgn_path}...")
    dataset = build_cadastral_dataset(
        dgn_path,
        pol_path=pol_path,
        snap_tolerance=snap_tolerance if fix_topology else 0.0,
        fix_topology=fix_topology,
    )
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
    if topo_report and dataset.get("topo_report"):
        export_topology_issues_to_gpkg(
            dataset.get("topo_issues", []),
            os.path.join(output_dir, f"{base_name}_topo_issues.gpkg"),
            epsg=epsg,
        )
        export_topology_report_excel(
            dataset["topo_report"],
            os.path.join(output_dir, f"{base_name}_topo_report.xlsx"),
        )
        export_topology_report_html(
            dataset["topo_report"],
            os.path.join(output_dir, f"{base_name}_topo_report.html"),
        )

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
    parser.add_argument("--fix-topo", action="store_true", help="Auto-check and repair line & parcel topology")
    parser.add_argument("--snap-tol", type=float, default=0.5, help="Line snap tolerance in meters (default: 0.5)")
    parser.add_argument("--topo-report", action="store_true", help="Export topology issues GPKG, Excel, and HTML reports")

    args = parser.parse_args()
    os.makedirs(args.output, exist_ok=True)

    if os.path.isdir(args.input):
        dgn_files = glob.glob(os.path.join(args.input, "**", "*.dgn"), recursive=True)
        dgn_files += glob.glob(os.path.join(args.input, "**", "*.DGN"), recursive=True)
        dgn_files = sorted(list(set(dgn_files)))

        print(f"Found {len(dgn_files)} DGN files in {args.input}")
        if args.merge:
            merged = {"parcels": [], "buildings": [], "dimensions": [], "qa_issues": []}
            merged_before: dict[str, int] = {}
            merged_actions: list[dict[str, object]] = []
            for dgn in dgn_files:
                pol_file = _find_matching_pol(dgn, args.pol)
                ds = build_cadastral_dataset(
                    dgn,
                    pol_path=pol_file,
                    snap_tolerance=args.snap_tol if args.fix_topo else 0.0,
                    fix_topology=args.fix_topo,
                )
                for key in merged:
                    merged[key].extend(ds[key])
                if args.fix_topo and ds.get("topo_report"):
                    for k, v in (ds["topo_report"].get("before_summary") or {}).items():
                        merged_before[k] = merged_before.get(k, 0) + int(v)
                    merged_actions.extend(ds["topo_report"].get("fix_actions") or [])

            topo_report_data: dict[str, object] = {}
            if args.fix_topo:
                cross_fix = fix_parcel_topology(merged["parcels"], buildings=merged["buildings"])
                merged["parcels"] = cross_fix["parcels"]
                topo_report_data = {
                    "before_summary": merged_before,
                    "after_summary": cross_fix["after_summary"],
                    "fix_actions": merged_actions + cross_fix["fix_actions"],
                    "issues": cross_fix["remaining_issues"],
                }

            merged_gpkg = os.path.join(args.output, "toan_xa_merged.gpkg")
            export_dataset_to_gpkg(merged, merged_gpkg, epsg=args.epsg, include_aux=args.aux, include_qa=args.qa)
            if args.excel:
                export_to_excel(merged["parcels"], os.path.join(args.output, "toan_xa_merged.xlsx"))
            if args.kml:
                export_to_kml_kmz(merged["parcels"], os.path.join(args.output, "toan_xa_merged.kmz"), source_epsg=args.epsg)
            if args.topo_report and topo_report_data:
                export_topology_issues_to_gpkg(
                    topo_report_data.get("issues", []),
                    os.path.join(args.output, "toan_xa_topo_issues.gpkg"),
                    epsg=args.epsg,
                )
                export_topology_report_excel(
                    topo_report_data,
                    os.path.join(args.output, "toan_xa_topo_report.xlsx"),
                )
                export_topology_report_html(
                    topo_report_data,
                    os.path.join(args.output, "toan_xa_topo_report.html"),
                )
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
                    fix_topology=args.fix_topo,
                    snap_tolerance=args.snap_tol,
                    topo_report=args.topo_report,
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
            fix_topology=args.fix_topo,
            snap_tolerance=args.snap_tol,
            topo_report=args.topo_report,
        )
    else:
        print(f"Error: input path not found: {args.input}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
