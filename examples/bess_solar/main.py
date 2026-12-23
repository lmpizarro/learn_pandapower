import json
from bess_selector import select_victron_pylontech_bess
from solar_pv_sizing import interactive_pv_wizard
from protection_and_conductors import size_conductors_and_protections
from short_circuit_and_selectivity import run_short_circuit_audit
from report_exporter import export_to_excel, export_to_pdf


def main():
    bess = select_victron_pylontech_bess()
    if not bess:
        return

    pv = None
    if input("\nInclude Solar PV sizing? [y/n]: ").strip().lower() == "y":
        pv = interactive_pv_wizard(bess)

    dc_raw = input("\nMax one-way DC cable run in meters [default 3.0]: ").strip()
    ac_raw = input("Main AC feeder run length in meters [default 15.0]: ").strip()
    dc_len = float(dc_raw) if dc_raw else 3.0
    ac_len = float(ac_raw) if ac_raw else 15.0

    prot = size_conductors_and_protections(
        bess_config=bess,
        dc_one_way_m=dc_len,
        ac_feeder_m=ac_len,
        svg_kvar=bess.get("svg_kvar", 0),
        pv_result=pv,
    )

    sc_audit = None
    if input("\nRun Short-Circuit (Icc / Icu) & Selectivity check? [y/n]: ").strip().lower() == "y":
        sc_audit = run_short_circuit_audit(bess_config=bess, protection_config=prot)

    report = {
        "bess": bess,
        "solar_pv": pv,
        "protection_and_conductors": prot,
        "short_circuit_and_selectivity": sc_audit,
    }

    if input("\nExport JSON report? [y/n]: ").strip().lower() == "y":
        with open("bess_design_report.json", "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        print("Saved report to bess_design_report.json")

    export_choice = input("\nExport client deliverable? [1=Excel (.xlsx), 2=PDF (.pdf), 3=Both, n=Skip]: ").strip().lower()
    if export_choice in ("1", "3"):
        try:
            xlsx_path = export_to_excel(report, "bess_engineering_report.xlsx")
            print(f"Saved Excel workbook to {xlsx_path}")
        except RuntimeError as e:
            print(f"[!] Excel export skipped: {e}")

    if export_choice in ("2", "3"):
        try:
            pdf_path = export_to_pdf(report, "bess_engineering_report.pdf")
            print(f"Saved PDF report to {pdf_path}")
        except RuntimeError as e:
            print(f"[!] PDF export skipped: {e}")


if __name__ == "__main__":
    main()
