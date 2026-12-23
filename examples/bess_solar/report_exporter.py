"""Client-ready Excel (.xlsx) and PDF (.pdf) report generator with bilingual (EN/ES) support."""

from datetime import datetime
from pathlib import Path

from translations import get_texts


REPORT_TEXTS = {
    "en": {
        "doc_title": "BESS & Solar PV Engineering Sizing Report",
        "subtitle": "Victron Energy + Pylontech UF5000 | IEC 60364 / AEA 90364 Compliance",
        "generated_on": "Generated on",
        "sec_sys": "1. System & Battery Bank Specification",
        "sec_pv": "2. Solar PV Array Sizing",
        "sec_prot": "3. Conductor, DC Busbar & Protection Schedule (IEC / AEA 90364)",
        "sec_sc": "4. Short-Circuit Fault Current (Icc / Icu) & Selectivity Audit",
        "sec_bom": "5. Preliminary Bill of Materials (BoM)",
        "sheet_sys": "1_System_Summary",
        "sheet_bom": "2_Bill_of_Materials",
        "sheet_prot": "3_Conductors_Protection",
        "sheet_sc": "4_Short_Circuit_Icc_Icu",
        "cat_inv": "Inverter / Charger",
        "cat_bat": "Battery Storage",
        "cat_bms": "BMS & Monitoring",
        "cat_grid": "Grid Protection & Metering",
        "cat_pfc": "Reactive Compensation",
        "cat_pv": "Solar PV Generation",
        "cat_dc_bos": "DC Distribution & Protection",
        "cat_ac_bos": "AC Distribution & Protection",
        "unit_pcs": "pcs",
        "unit_set": "set",
        "unit_pair": "pair (+ / -)",
        "bom_inv_note": "Uniform model across all phases/parallel branches",
        "bom_bat_note": "{nom} kWh nominal / {use} kWh usable (95% DoD)",
        "bom_gx_note": "System controller, DVCC & VRM monitoring",
        "bom_hub_note": "Required for >16 Pylontech UF5000 modules (up to 6 groups × 16)",
        "bom_em540_note": "3-phase ESS grid meter (install CTs downstream of SVG)",
        "bom_ziehl_note": "Mandatory external anti-islanding relay + 4P contactor for grid-tied Quattro",
        "bom_svg_note": "Shunt-connected 3-phase SVG (install CTs closest to utility meter)",
        "bom_mppt_note": "{kwp} kWp DC-coupled PV array",
        "bom_bus_note": "DIN 43671 electrolytic copper busbars ({amp} A rated)",
        "bom_dc_fuse_note": "High-rupturing DC fuse per inverter ({cbl})",
        "bom_bat_fuse_note": "125 A NH00/Class-T DC fuse + 25 mm² pair per UF5000 module",
        "bom_ac_brk_note": "Dedicated AC-In / AC-Out branch breaker per inverter",
        "bom_main_brk_note": "Main AC collector MCCB (Icu >= {icu} kA)",
        "bom_rcd_note": "Upstream differential protection per IEC 62109 / AEA 90364",
        "footer_note": "Preliminary engineering sizing report — verify final short-circuit & protection settings against local utility (ENRE / AEA 90364) rules before construction.",
    },
    "es": {
        "doc_title": "Memoria Técnica de Dimensionamiento BESS y Solar FV",
        "subtitle": "Victron Energy + Pylontech UF5000 | Cumplimiento IEC 60364 / AEA 90364",
        "generated_on": "Generado el",
        "sec_sys": "1. Especificación del Sistema y Banco de Baterías",
        "sec_pv": "2. Dimensionamiento de Generación Solar FV",
        "sec_prot": "3. Planilla de Conductores, Barras CC y Protecciones (IEC / AEA 90364)",
        "sec_sc": "4. Auditoría de Cortocircuito (Icc / Icu) y Selectividad",
        "sec_bom": "5. Lista Preliminar de Materiales (BoM)",
        "sheet_sys": "1_Resumen_Sistema",
        "sheet_bom": "2_Lista_Materiales_BoM",
        "sheet_prot": "3_Conductores_Proteccion",
        "sheet_sc": "4_Cortocircuito_Icc_Icu",
        "cat_inv": "Inversor / Cargador",
        "cat_bat": "Almacenamiento Baterías",
        "cat_bms": "BMS y Monitoreo",
        "cat_grid": "Protección y Medición de Red",
        "cat_pfc": "Compensación Reactiva",
        "cat_pv": "Generación Solar FV",
        "cat_dc_bos": "Distribución y Protección CC",
        "cat_ac_bos": "Distribución y Protección CA",
        "unit_pcs": "un.",
        "unit_set": "conj.",
        "unit_pair": "par (+ / -)",
        "bom_inv_note": "Modelo idéntico en todas las fases y ramas en paralelo",
        "bom_bat_note": "{nom} kWh nominales / {use} kWh útiles (95% DoD)",
        "bom_gx_note": "Controlador del sistema, DVCC y monitoreo VRM",
        "bom_hub_note": "Requerido para >16 módulos Pylontech UF5000 (hasta 6 grupos × 16)",
        "bom_em540_note": "Medidor trifásico ESS (instalar TI aguas abajo del SVG)",
        "bom_ziehl_note": "Relé anti-isla externo obligatorio + contactor 4P para Quattro en red",
        "bom_svg_note": "SVG trifásico en paralelo (instalar TI junto al medidor de distribuidora)",
        "bom_mppt_note": "Campo FV acoplado en CC de {kwp} kWp",
        "bom_bus_note": "Barras de cobre electrolítico DIN 43671 (capacidad {amp} A)",
        "bom_dc_fuse_note": "Fusible CC de alto poder de ruptura por inversor ({cbl})",
        "bom_bat_fuse_note": "Fusible CC 125 A NH00/Clase-T + par 25 mm² por módulo UF5000",
        "bom_ac_brk_note": "Interruptor termomagnético dedicado AC-In / AC-Out por inversor",
        "bom_main_brk_note": "Interruptor general colector CA MCCB (Icu >= {icu} kA)",
        "bom_rcd_note": "Protección diferencial aguas arriba según IEC 62109 / AEA 90364",
        "footer_note": "Memoria de ingeniería preliminar — verificar corrientes de cortocircuito y ajustes finales según normativa local (ENRE / AEA 90364) antes de la ejecución.",
    },
}


def _get_lang_bundles(report: dict) -> tuple[str, dict, dict]:
    lang = report.get("language", "en")
    if lang not in REPORT_TEXTS:
        lang = "en"
    return lang, get_texts(lang), REPORT_TEXTS[lang]


def build_bill_of_materials(report: dict) -> list[dict]:
    """Builds a localized Bill of Materials list from the complete BESS report dictionary."""
    _, _, rt = _get_lang_bundles(report)
    bess = report["bess"]
    pv = report.get("solar_pv")
    prot = report.get("protection_and_conductors", {})
    sc = report.get("short_circuit_and_selectivity", {})

    bom = [
        {
            "category": rt["cat_inv"],
            "item": f"Victron {bess['model']}",
            "qty": bess["total_units"],
            "unit": rt["unit_pcs"],
            "notes": rt["bom_inv_note"],
        },
        {
            "category": rt["cat_bat"],
            "item": "Pylontech UF5000 (51.2V 100Ah 5.12kWh LiFePO4)",
            "qty": bess["uf5000_modules"],
            "unit": rt["unit_pcs"],
            "notes": rt["bom_bat_note"].format(nom=bess["nominal_kwh"], use=bess["usable_kwh"]),
        },
        {
            "category": rt["cat_bms"],
            "item": "Victron Cerbo GX + BMS-Can Cable Type A",
            "qty": 1,
            "unit": rt["unit_set"],
            "notes": rt["bom_gx_note"],
        },
    ]

    if bess.get("lv_hub_needed"):
        bom.append(
            {
                "category": rt["cat_bms"],
                "item": "Pylontech LV-Hub CAN Bus Concentrator",
                "qty": 1,
                "unit": rt["unit_pcs"],
                "notes": rt["bom_hub_note"],
            }
        )

    if bess.get("is_grid_tied"):
        bom.append(
            {
                "category": rt["cat_grid"],
                "item": "Victron Energy Meter EM540 (3-Phase RS485)",
                "qty": 1,
                "unit": rt["unit_pcs"],
                "notes": rt["bom_em540_note"],
            }
        )
        if bess["model"].startswith("Quattro"):
            bom.append(
                {
                    "category": rt["cat_grid"],
                    "item": "Ziehl UFR1001E Grid Protection Relay + 4P Main AC Contactor",
                    "qty": 1,
                    "unit": rt["unit_set"],
                    "notes": rt["bom_ziehl_note"],
                }
            )

    if bess.get("svg_kvar", 0) > 0:
        bom.append(
            {
                "category": rt["cat_pfc"],
                "item": f"3-Phase Static VAR Generator (SVG) — {bess['svg_kvar']} kVAr + 3× CTs",
                "qty": 1,
                "unit": rt["unit_set"],
                "notes": rt["bom_svg_note"],
            }
        )

    if pv and pv.get("mppt_rs_450_100_units", 0) > 0:
        bom.append(
            {
                "category": rt["cat_pv"],
                "item": "Victron SmartSolar MPPT RS 450/100-Tr",
                "qty": pv["mppt_rs_450_100_units"],
                "unit": rt["unit_pcs"],
                "notes": rt["bom_mppt_note"].format(kwp=pv["dc_coupled_kwp"]),
            }
        )

    if prot:
        busbar = prot.get("dc_busbar", {})
        inv_dc = prot.get("inverter_dc_feeder", {})
        ac_unit = prot.get("ac_per_inverter", {})
        ac_main = prot.get("ac_main_collector", {})
        icu_ka = sc.get("ac_short_circuit", {}).get("recommended_main_mccb_icu_ka", "-")

        bom.extend(
            [
                {
                    "category": rt["cat_dc_bos"],
                    "item": f"Copper DC Busbar Pair (+ / -): {busbar.get('busbar_spec', '')}",
                    "qty": 1,
                    "unit": rt["unit_pair"],
                    "notes": rt["bom_bus_note"].format(amp=busbar.get("rated_ampacity_a", "-")),
                },
                {
                    "category": rt["cat_dc_bos"],
                    "item": inv_dc.get("per_unit_fuse", "Inverter DC Fuse"),
                    "qty": bess["total_units"],
                    "unit": rt["unit_pcs"],
                    "notes": rt["bom_dc_fuse_note"].format(cbl=inv_dc.get("per_unit_cable", "")),
                },
                {
                    "category": rt["cat_dc_bos"],
                    "item": "Pylontech UF5000 Battery DC Fuse & 25 mm² Cable Kit",
                    "qty": bess["uf5000_modules"],
                    "unit": rt["unit_set"],
                    "notes": rt["bom_bat_fuse_note"],
                },
                {
                    "category": rt["cat_ac_bos"],
                    "item": ac_unit.get("breaker_ac_in_and_out", "Per-Inverter AC Breaker"),
                    "qty": bess["total_units"] * 2,
                    "unit": rt["unit_pcs"],
                    "notes": rt["bom_ac_brk_note"],
                },
                {
                    "category": rt["cat_ac_bos"],
                    "item": ac_main.get("breaker", "Main AC Collector Breaker"),
                    "qty": 2,
                    "unit": rt["unit_pcs"],
                    "notes": rt["bom_main_brk_note"].format(icu=icu_ka),
                },
                {
                    "category": rt["cat_ac_bos"],
                    "item": "Type B Residual Current Device (RCD 300 mA Selective)",
                    "qty": 1,
                    "unit": rt["unit_pcs"],
                    "notes": rt["bom_rcd_note"],
                },
            ]
        )

    return bom


def _build_structured_sections(report: dict) -> dict:
    """Builds localized rows for System, PV, Protection, Short-Circuit, and BoM tables."""
    _, t, rt = _get_lang_bundles(report)
    bess = report["bess"]
    pv = report.get("solar_pv")
    prot = report.get("protection_and_conductors", {})
    sc = report.get("short_circuit_and_selectivity", {})
    ac_sc = sc.get("ac_short_circuit", {})
    dc_sc = sc.get("dc_short_circuit", {})

    sys_rows = [
        [t["row_model"], t["row_model_val"].format(model=bess["model"])],
        [t["row_mode"], t["mode_grid"] if bess["is_grid_tied"] else t["mode_off"]],
        [t["row_topo"], t["row_topo_val"].format(phases=bess["phases"], u_phase=bess["units_per_phase"], u_total=bess["total_units"])],
        [t["row_out"], f"{bess['system_kva']} kVA / {bess['system_kw']} kW"],
        [t["row_chg"], t["row_chg_val"].format(chg=bess["max_charge_a"], disch=bess["max_discharge_a"])],
        [t["row_bat"], t["row_bat_val"].format(mod=bess["uf5000_modules"], nom=bess["nominal_kwh"], use=bess["usable_kwh"])],
        [t["row_bms"], t["bms_hub"] if bess["lv_hub_needed"] else t["bms_direct"]],
        [t["row_svg"], f"{bess['svg_kvar']} kVAr ({bess['svg_note']})" if bess.get("svg_kvar") else t["svg_not_req"]],
    ]

    pv_rows = []
    if pv:
        pv_rows = [
            [t["pv_req"], f"{pv['required_kwp']} kWp"],
            [t["pv_dc"], f"{pv['dc_coupled_kwp']} kWp ({pv['mppt_rs_450_100_units']} × SmartSolar MPPT RS 450/100)"],
            [t["pv_mppt_a"], f"{pv['mppt_max_charge_a']} A"],
            [t["pv_ac"], f"{pv['ac_coupled_kwp']} kWp"],
        ]

    prot_rows = []
    if prot:
        prot_rows = [
            [t["p_busbar"], f"{prot['dc_busbar']['busbar_spec']} ({prot['dc_busbar']['rated_ampacity_a']} A)"],
            [t["p_inv_dc_cbl"], prot["inverter_dc_feeder"]["per_unit_cable"]],
            [t["p_inv_dc_fuse"], prot["inverter_dc_feeder"]["per_unit_fuse"]],
            [t["p_bat_dc_cbl"], prot["battery_dc_feeders"]["per_module_cable"]],
            [t["p_bat_dc_fuse"], prot["battery_dc_feeders"]["per_module_fuse"]],
            [t["p_inv_ac_brk"], prot["ac_per_inverter"]["breaker_ac_in_and_out"]],
            [t["p_inv_ac_cbl"], prot["ac_per_inverter"]["cable"]],
            [t["p_main_ac_brk"], prot["ac_main_collector"]["breaker"]],
            [t["p_main_ac_cbl"], prot["ac_main_collector"]["cable"]],
            [t["p_rcd"], prot["ac_main_collector"]["rcd"]],
        ]
        if prot.get("svg_protection"):
            prot_rows.append([t["p_svg"], f"{prot['svg_protection']['breaker']} | {prot['svg_protection']['cable']}"])
        if prot.get("pv_protection"):
            for k, v in prot["pv_protection"].items():
                prot_rows.append([f"FV / PV ({k})", v])

    sc_rows = []
    if ac_sc and dc_sc:
        sc_rows = [
            [t["sc_ac_icc"], f"{ac_sc['ik_main_bus_total_ka']} kA (Grid: {ac_sc['ik_grid_contribution_ka']} kA + Inv: {ac_sc['ik_inverter_contribution_ka']} kA)"],
            [t["sc_mccb_icu"], f">= {ac_sc['recommended_main_mccb_icu_ka']} kA (IEC 60947-2)"],
            [t["sc_br_icc"], f"{ac_sc['ik_inverter_branch_ka']} kA (Icn >= {ac_sc['recommended_branch_mcb_icn_ka']} kA)"],
            [t["sc_ac_sel"], ac_sc["selectivity_assessment"]],
            [t["sc_isl"], ac_sc["islanded_protection_note"]],
            [t["sc_dc_icc"], f"{dc_sc['ik_dc_busbar_ka']} kA ({dc_sc['uf5000_modules']} × Pylontech UF5000)"],
            [t["sc_dc_fuse"], dc_sc["recommended_dc_fuse_class"]],
            [t["sc_dc_sel"], dc_sc["dc_selectivity_assessment"]],
        ]

    bom_items = build_bill_of_materials(report)
    bom_rows = [[b["category"], b["item"], b["qty"], b["unit"], b["notes"]] for b in bom_items]

    return {
        "t": t,
        "rt": rt,
        "sys_rows": sys_rows,
        "pv_rows": pv_rows,
        "prot_rows": prot_rows,
        "sc_rows": sc_rows,
        "bom_rows": bom_rows,
    }


def export_to_excel(report: dict, output_path: str = "bess_engineering_report.xlsx") -> str:
    """Exports the complete localized engineering report to a styled multi-sheet Excel workbook."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    sec = _build_structured_sections(report)
    t, rt = sec["t"], sec["rt"]

    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="1B365D", end_color="1B365D", fill_type="solid")
    sub_fill = PatternFill(start_color="E8EEF5", end_color="E8EEF5", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    title_font = Font(color="1B365D", bold=True, size=14)
    bold_font = Font(bold=True, size=10)

    def style_table(ws, start_row: int, headers: list[str], rows: list[list]):
        for col_idx, h in enumerate(headers, start=1):
            cell = ws.cell(row=start_row, column=col_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        for r_offset, row_data in enumerate(rows, start=1):
            for c_idx, val in enumerate(row_data, start=1):
                cell = ws.cell(row=start_row + r_offset, column=c_idx, value=val)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if c_idx == 1:
                    cell.font = bold_font

    def auto_fit(ws):
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=12)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 16), 65)

    # Sheet 1: System & Solar PV Summary
    ws1 = wb.active
    ws1.title = rt["sheet_sys"]
    ws1["A1"] = rt["doc_title"]
    ws1["A1"].font = title_font
    ws1["A2"] = f"{rt['subtitle']} | {rt['generated_on']}: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    ws1["A4"] = rt["sec_sys"]
    ws1["A4"].font = bold_font
    ws1["A4"].fill = sub_fill
    style_table(ws1, 5, [t["col_param"], t["col_spec"]], sec["sys_rows"])

    if sec["pv_rows"]:
        pv_start = 5 + len(sec["sys_rows"]) + 3
        ws1.cell(row=pv_start - 1, column=1, value=rt["sec_pv"]).font = bold_font
        style_table(ws1, pv_start, [t["col_pv_param"], t["col_spec"]], sec["pv_rows"])
    auto_fit(ws1)

    # Sheet 2: Bill of Materials
    ws2 = wb.create_sheet(title=rt["sheet_bom"])
    ws2["A1"] = rt["sec_bom"]
    ws2["A1"].font = title_font
    style_table(ws2, 3, t["bom_cols"], sec["bom_rows"])
    auto_fit(ws2)

    # Sheet 3: Conductors & Protection
    ws3 = wb.create_sheet(title=rt["sheet_prot"])
    ws3["A1"] = rt["sec_prot"]
    ws3["A1"].font = title_font
    style_table(ws3, 3, [t["col_circuit"], t["col_sel_spec"]], sec["prot_rows"])
    auto_fit(ws3)

    # Sheet 4: Short-Circuit & Selectivity
    ws4 = wb.create_sheet(title=rt["sheet_sc"])
    ws4["A1"] = rt["sec_sc"]
    ws4["A1"].font = title_font
    style_table(ws4, 3, [t["col_audit"], t["col_result"]], sec["sc_rows"])
    auto_fit(ws4)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path


def export_to_pdf(report: dict, output_path: str = "bess_engineering_report.pdf") -> str:
    """Exports the complete localized engineering report to a formatted A4 PDF via WeasyPrint."""
    from weasyprint import HTML

    sec = _build_structured_sections(report)
    t, rt = sec["t"], sec["rt"]
    warnings = report.get("bess", {}).get("warnings", [])

    def html_table(headers: list[str], rows: list[list]) -> str:
        ths = "".join(f"<th>{h}</th>" for h in headers)
        trs = ""
        for r in rows:
            tds = "".join(f"<td>{c}</td>" for c in r)
            trs += f"<tr>{tds}</tr>"
        return f"<table><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>"

    pv_block = ""
    if sec["pv_rows"]:
        pv_block = f"<h2>{rt['sec_pv']}</h2>" + html_table([t["col_pv_param"], t["col_spec"]], sec["pv_rows"])

    warn_block = ""
    if warnings:
        items = "".join(f"<li>{w}</li>" for w in warnings)
        warn_block = f'<div class="warn-box"><ul>{items}</ul></div>'

    html_str = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  @page {{ size: A4; margin: 15mm 14mm; }}
  body {{ font-family: DejaVu Sans, Arial, sans-serif; font-size: 9pt; color: #1f2937; line-height: 1.38; }}
  .header {{ border-bottom: 2px solid #1b365d; padding-bottom: 8px; margin-bottom: 12px; }}
  h1 {{ font-size: 15pt; color: #1b365d; margin: 0 0 4px 0; }}
  .meta {{ font-size: 8.5pt; color: #4b5563; }}
  h2 {{ font-size: 11pt; color: #1b365d; margin: 14px 0 6px 0; border-left: 4px solid #1b365d; padding-left: 8px; break-after: avoid; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 10px; font-size: 8.5pt; }}
  thead {{ display: table-header-group; }}
  tr {{ break-inside: avoid; }}
  th {{ background-color: #1b365d; color: #ffffff; text-align: left; padding: 5px 7px; border: 1px solid #1b365d; }}
  td {{ padding: 5px 7px; border: 1px solid #d1d5db; vertical-align: top; }}
  tbody tr:nth-child(even) {{ background-color: #f9fafb; }}
  .warn-box {{ background-color: #fef3c7; border: 1px solid #f59e0b; padding: 7px 10px; margin-bottom: 10px; border-radius: 4px; font-size: 8.5pt; }}
  .warn-box ul {{ margin: 0; padding-left: 16px; }}
  .footer {{ margin-top: 14px; font-size: 7.5pt; color: #6b7280; border-top: 1px solid #d1d5db; padding-top: 6px; }}
</style>
</head>
<body>
  <div class="header">
    <h1>{rt["doc_title"]}</h1>
    <div class="meta">{rt["subtitle"]} &bull; {rt["generated_on"]}: {datetime.now().strftime("%Y-%m-%d %H:%M")}</div>
  </div>
  {warn_block}
  <h2>{rt["sec_sys"]}</h2>
  {html_table([t["col_param"], t["col_spec"]], sec["sys_rows"])}
  {pv_block}
  <h2>{rt["sec_prot"]}</h2>
  {html_table([t["col_circuit"], t["col_sel_spec"]], sec["prot_rows"])}
  <h2>{rt["sec_sc"]}</h2>
  {html_table([t["col_audit"], t["col_result"]], sec["sc_rows"])}
  <h2>{rt["sec_bom"]}</h2>
  {html_table(t["bom_cols"], sec["bom_rows"])}
  <div class="footer">{rt["footer_note"]}</div>
</body>
</html>
"""

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html_str).write_pdf(output_path)
    return output_path
