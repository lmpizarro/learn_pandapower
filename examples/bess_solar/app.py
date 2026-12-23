import json
import math
import os
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from translations import get_texts
from bess_selector import select_standard_svg_kvar
from solar_pv_sizing import size_solar_pv
from protection_and_conductors import size_conductors_and_protections
from short_circuit_and_selectivity import (
    evaluate_ac_short_circuit_and_selectivity,
    evaluate_dc_short_circuit_and_selectivity,
)
from unifilar_diagram import generate_unifilar_svg, generate_unifilar_png
from report_exporter import (
    build_bill_of_materials,
    export_to_excel,
    export_to_pdf,
)


SLD_UI_TEXTS = {
    "en": {
        "tab_sld": "4. Single-Line Diagram (IEC 60617)",
        "tab_bom": "5. Bill of Materials (BoM)",
        "tab_exp": "6. Export Deliverables",
        "sub_sld": "IEC 60617 / AEA 90364 Single-Line (Unifilar) Diagram",
        "dl_svg": "📐 Download Unifilar Vector (.svg)",
        "dl_png": "🖼️ Download Unifilar Image (.png)",
        "auth_title": "🔒 Engineering Access Required",
        "auth_prompt": "Enter team password to access the BESS Sizing Tool:",
        "auth_btn": "Unlock Tool",
        "auth_err": "Incorrect password.",
    },
    "es": {
        "tab_sld": "4. Esquema Unifilar (IEC 60617)",
        "tab_bom": "5. Lista de Materiales (BoM)",
        "tab_exp": "6. Exportar Entregables",
        "sub_sld": "Esquema Unifilar Normalizado (IEC 60617 / AEA 90364)",
        "dl_svg": "📐 Descargar Unifilar Vectorial (.svg)",
        "dl_png": "🖼️ Descargar Unifilar Imagen (.png)",
        "auth_title": "🔒 Acceso Restringido de Ingeniería",
        "auth_prompt": "Ingrese la contraseña del equipo para acceder a la herramienta BESS:",
        "auth_btn": "Ingresar",
        "auth_err": "Contraseña incorrecta.",
    },
}


def check_optional_password_gate(lang: str = "en") -> bool:
    """Checks APP_PASSWORD env var or st.secrets if configured; stays open if unset."""
    expected_pw = os.environ.get("APP_PASSWORD", "")
    if not expected_pw:
        try:
            expected_pw = st.secrets.get("APP_PASSWORD", "")
        except Exception:
            expected_pw = ""

    if not expected_pw:
        return True

    if st.session_state.get("authenticated"):
        return True

    ui = SLD_UI_TEXTS[lang]
    st.subheader(ui["auth_title"])
    entered = st.text_input(ui["auth_prompt"], type="password")
    if st.button(ui["auth_btn"]):
        if entered == expected_pw:
            st.session_state["authenticated"] = True
            st.rerun()
        else:
            st.error(ui["auth_err"])
    return False


def compute_bess_configuration(
    is_grid_tied: bool,
    phases: int,
    target_kva: float,
    target_kwh: float,
    has_generator: bool,
    has_inductive: bool,
    inductive_kw: float = 0.0,
    current_pf: float = 0.80,
    target_pf: float = 0.96,
    load_dynamics: str = "fast",
    lang: str = "en",
) -> dict:
    """Pure, non-blocking BESS + SVG selection function with localized notes."""
    t = get_texts(lang)
    svg_selected_kvar = 0
    svg_raw_kvar = 0.0
    svg_note = ""

    if has_inductive and target_pf > current_pf:
        phi_1 = math.acos(current_pf)
        phi_2 = math.acos(target_pf)
        svg_raw_kvar = round(inductive_kw * (math.tan(phi_1) - math.tan(phi_2)), 1)
        svg_selected_kvar = select_standard_svg_kvar(svg_raw_kvar)
        if phases == 1:
            svg_note = t["svg_note_1ph"]
        elif load_dynamics == "slow" and svg_selected_kvar <= 30:
            svg_note = t["svg_note_slow"]
        else:
            svg_note = t["svg_note_fast"]

    catalog = [
        ("MultiPlus-II 48/5000/70-50", 5, 4.0, 70, 6, 6),
        ("MultiPlus-II 48/8000/110-100", 8, 6.4, 110, 1, 4),
        ("MultiPlus-II 48/10000/140-100", 10, 8.0, 140, 1, 4),
        ("MultiPlus-II 48/15000/200-100", 15, 12.0, 200, 1, 4),
        ("Quattro 48/5000/70-100/100", 5, 4.0, 70, 6, 6),
        ("Quattro 48/8000/110-100/100", 8, 6.4, 110, 6, 6),
        ("Quattro 48/10000/140-100/100", 10, 8.0, 140, 6, 6),
        ("Quattro 48/15000/200-100/100", 15, 12.0, 200, 6, 6),
    ]

    candidates = []
    for model, unit_kva, unit_kw, unit_chg_a, max_p_ess, max_p_off in catalog:
        is_quattro = model.startswith("Quattro")
        if has_generator and not is_quattro:
            continue

        max_per_phase = max_p_ess if is_grid_tied else max_p_off
        units_per_phase = math.ceil(target_kva / (phases * unit_kva))

        if units_per_phase <= max_per_phase:
            total_units = units_per_phase * phases
            total_kva = total_units * unit_kva
            total_kw = total_units * unit_kw
            total_chg_a = total_units * unit_chg_a
            score = (100 if is_quattro else 0) + total_units * 5 + (total_kva - target_kva)
            candidates.append(
                (score, model, units_per_phase, total_units, total_kva, total_kw, total_chg_a, is_quattro)
            )

    if not candidates:
        return {}

    candidates.sort(key=lambda x: x[0])
    _, model, u_phase, u_total, sys_kva, sys_kw, sys_chg_a, is_quattro = candidates[0]

    max_discharge_a = round((sys_kw * 1000) / (48 * 0.96))
    min_modules_power = math.ceil(max_discharge_a / 100)
    min_modules_energy = math.ceil(target_kwh / 4.864)
    modules = max(min_modules_power, min_modules_energy)

    lv_hub_needed = modules > 16
    exceeds_single_cluster = modules > 96
    nominal_kwh = round(modules * 5.12, 1)
    usable_kwh = round(modules * 4.864, 1)

    warnings = []
    if exceeds_single_cluster:
        warnings.append(t["warn_96"])
    if is_grid_tied and is_quattro:
        warnings.append(t["warn_ziehl"])
    if not is_grid_tied and not is_quattro and u_phase > 1:
        warnings.append(t["warn_s99"])
    if svg_selected_kvar > 0 and phases == 3:
        warnings.append(t["warn_ct"])

    return {
        "model": model,
        "is_grid_tied": is_grid_tied,
        "phases": phases,
        "units_per_phase": u_phase,
        "total_units": u_total,
        "system_kva": sys_kva,
        "system_kw": sys_kw,
        "max_charge_a": sys_chg_a,
        "max_discharge_a": max_discharge_a,
        "uf5000_modules": modules,
        "nominal_kwh": nominal_kwh,
        "usable_kwh": usable_kwh,
        "lv_hub_needed": lv_hub_needed,
        "svg_kvar": svg_selected_kvar,
        "svg_raw_kvar": svg_raw_kvar,
        "svg_note": svg_note,
        "warnings": warnings,
    }


def main():
    st.set_page_config(
        page_title="Victron + Pylontech UF5000 BESS Sizing Tool",
        page_icon="⚡",
        layout="wide",
    )

    with st.sidebar:
        lang_choice = st.radio(
            "🌐 Language / Idioma",
            ["English", "Español"],
            horizontal=True,
        )
        lang = "es" if lang_choice == "Español" else "en"
        t = get_texts(lang)
        ui = SLD_UI_TEXTS[lang]

    if not check_optional_password_gate(lang):
        return

    with st.sidebar:
        st.divider()
        st.header(t["sb_sec1"])
        app_label = st.radio(t["app_type"], t["app_opts"])
        is_grid_tied = app_label == t["app_opts"][0]

        phase_label = st.radio(t["phase_cfg"], t["phase_opts"])
        phases = 3 if phase_label == t["phase_opts"][0] else 1

        target_kva = st.number_input(t["target_kva"], min_value=3.0, max_value=270.0, value=90.0, step=5.0)
        target_kwh = st.number_input(t["target_kwh"], min_value=4.8, max_value=1000.0, value=120.0, step=5.0)
        has_generator = st.checkbox(t["has_gen"], value=False)

        st.divider()
        st.header(t["sb_sec2"])
        has_inductive = st.checkbox(t["has_ind"], value=True)
        inductive_kw = 60.0
        current_pf = 0.78
        target_pf = 0.96
        load_dynamics = "fast"
        if has_inductive:
            inductive_kw = st.number_input(t["ind_kw"], min_value=1.0, max_value=2000.0, value=60.0, step=5.0)
            col_pf1, col_pf2 = st.columns(2)
            current_pf = col_pf1.number_input(t["curr_pf"], min_value=0.40, max_value=0.99, value=0.78, step=0.01)
            target_pf = col_pf2.number_input(t["targ_pf"], min_value=0.85, max_value=1.00, value=0.96, step=0.01)
            dyn_label = st.selectbox(t["dyn_lbl"], t["dyn_opts"])
            load_dynamics = "fast" if dyn_label == t["dyn_opts"][0] else "slow"

        st.divider()
        st.header(t["sb_sec3"])
        include_pv = st.checkbox(t["inc_pv"], value=True)
        daily_kwh = 180.0
        psh = 4.7
        coupling = "hybrid"
        on_ac_out1 = True
        if include_pv:
            daily_kwh = st.number_input(t["daily_kwh"], min_value=5.0, max_value=5000.0, value=180.0, step=10.0)
            psh = st.number_input(t["psh"], min_value=1.5, max_value=8.0, value=4.7, step=0.1)
            coupling_label = st.selectbox(t["pv_coup"], t["pv_opts"])
            if coupling_label == t["pv_opts"][0]:
                coupling = "hybrid"
            elif coupling_label == t["pv_opts"][1]:
                coupling = "dc"
            else:
                coupling = "ac"

            if coupling in ("hybrid", "ac"):
                on_ac_out1 = st.checkbox(t["ac_out1"], value=True)

        st.divider()
        st.header(t["sb_sec4"])
        dc_len = st.number_input(t["dc_len"], min_value=0.5, max_value=10.0, value=3.0, step=0.5)
        ac_len = st.number_input(t["ac_len"], min_value=1.0, max_value=200.0, value=15.0, step=1.0)
        trafo_kva = st.number_input(t["trafo_kva"], min_value=50.0, max_value=2500.0, value=630.0, step=50.0)
        trafo_ucc = st.number_input(t["trafo_ucc"], min_value=2.0, max_value=10.0, value=4.5, step=0.1)
        up_len = st.number_input(t["up_len"], min_value=1.0, max_value=300.0, value=20.0, step=1.0)
        up_mm2 = st.selectbox(t["up_mm2"], [50, 70, 95, 120, 150, 185, 240, 300], index=4)
        up_par = st.number_input(t["up_par"], min_value=1, max_value=6, value=1, step=1)

    st.title(t["title"])
    st.caption(t["caption"])

    bess = compute_bess_configuration(
        is_grid_tied=is_grid_tied,
        phases=phases,
        target_kva=target_kva,
        target_kwh=target_kwh,
        has_generator=has_generator,
        has_inductive=has_inductive,
        inductive_kw=inductive_kw,
        current_pf=current_pf,
        target_pf=target_pf,
        load_dynamics=load_dynamics,
        lang=lang,
    )

    if not bess:
        st.error(t["err_max"].format(target_kva=target_kva, max_kva=270 if phases == 3 else 90))
        return

    pv = None
    if include_pv:
        pv = size_solar_pv(
            daily_kwh_target=daily_kwh,
            peak_sun_hours=psh,
            bess_config=bess,
            coupling=coupling,
            ac_pv_on_critical_out=on_ac_out1,
        )

    prot = size_conductors_and_protections(
        bess_config=bess,
        dc_one_way_m=dc_len,
        ac_feeder_m=ac_len,
        svg_kvar=bess.get("svg_kvar", 0),
        pv_result=pv,
    )

    ac_sc = evaluate_ac_short_circuit_and_selectivity(
        bess_config=bess,
        protection_config=prot,
        transformer_kva=trafo_kva,
        transformer_ucc_pct=trafo_ucc,
        upstream_feeder_m=up_len,
        upstream_section_mm2=float(up_mm2),
        upstream_parallel=int(up_par),
    )
    dc_sc = evaluate_dc_short_circuit_and_selectivity(bess_config=bess)
    sc_audit = {"ac_short_circuit": ac_sc, "dc_short_circuit": dc_sc}

    report = {
        "language": lang,
        "bess": bess,
        "solar_pv": pv,
        "protection_and_conductors": prot,
        "short_circuit_and_selectivity": sc_audit,
    }

    # Top-level KPI Summary
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(t["kpi_power"], f"{bess['system_kva']} kVA", f"{bess['system_kw']} kW")
    c2.metric(
        t["kpi_inv"],
        t["kpi_units"].format(u_total=bess["total_units"]),
        t["kpi_inv_sub"].format(u_phase=bess["units_per_phase"], phases=bess["phases"]),
    )
    c3.metric(
        t["kpi_bat"],
        t["kpi_bat_mod"].format(modules=bess["uf5000_modules"]),
        t["kpi_bat_sub"].format(usable=bess["usable_kwh"]),
    )
    c4.metric(
        t["kpi_svg"],
        f"{bess['svg_kvar']} kVAr" if bess["svg_kvar"] else t["kpi_svg_none"],
        t["kpi_svg_need"].format(raw=bess["svg_raw_kvar"]) if bess["svg_kvar"] else t["kpi_svg_ok"],
    )
    c5.metric(t["kpi_icc"], f"{ac_sc['ik_main_bus_total_ka']} kA CA/AC", f"{dc_sc['ik_dc_busbar_ka']} kA CC/DC")

    for w in bess["warnings"]:
        st.warning(w)

    tab_names = [
        t["tabs"][0],
        t["tabs"][1],
        t["tabs"][2],
        ui["tab_sld"],
        ui["tab_bom"],
        ui["tab_exp"],
    ]
    tab_sys, tab_prot, tab_sc, tab_sld, tab_bom, tab_exp = st.tabs(tab_names)

    # TAB 1: System & Solar PV
    with tab_sys:
        col_left, col_right = st.columns(2)
        with col_left:
            st.subheader(t["sub_inv_bat"])
            sys_df = pd.DataFrame(
                [
                    [t["row_model"], t["row_model_val"].format(model=bess["model"])],
                    [t["row_mode"], t["mode_grid"] if bess["is_grid_tied"] else t["mode_off"]],
                    [t["row_topo"], t["row_topo_val"].format(phases=bess["phases"], u_phase=bess["units_per_phase"], u_total=bess["total_units"])],
                    [t["row_out"], f"{bess['system_kva']} kVA / {bess['system_kw']} kW"],
                    [t["row_chg"], t["row_chg_val"].format(chg=bess["max_charge_a"], disch=bess["max_discharge_a"])],
                    [t["row_bat"], t["row_bat_val"].format(mod=bess["uf5000_modules"], nom=bess["nominal_kwh"], use=bess["usable_kwh"])],
                    [t["row_bms"], t["bms_hub"] if bess["lv_hub_needed"] else t["bms_direct"]],
                    [t["row_svg"], f"{bess['svg_kvar']} kVAr ({bess['svg_note']})" if bess["svg_kvar"] else t["svg_not_req"]],
                ],
                columns=[t["col_param"], t["col_spec"]],
            )
            st.table(sys_df)

        with col_right:
            st.subheader(t["sub_pv"])
            if pv:
                pv_df = pd.DataFrame(
                    [
                        [t["pv_req"], f"{pv['required_kwp']} kWp"],
                        [t["pv_dc"], f"{pv['dc_coupled_kwp']} kWp ({pv['mppt_rs_450_100_units']} × SmartSolar MPPT RS 450/100)"],
                        [t["pv_mppt_a"], f"{pv['mppt_max_charge_a']} A"],
                        [t["pv_ac"], f"{pv['ac_coupled_kwp']} kWp"],
                    ],
                    columns=[t["col_pv_param"], t["col_spec"]],
                )
                st.table(pv_df)
                for note in pv["notes"]:
                    st.info(note)
            else:
                st.info(t["pv_disabled"])

    # TAB 2: Conductors & Busbars
    with tab_prot:
        st.subheader(t["sub_prot"])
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

        st.table(pd.DataFrame(prot_rows, columns=[t["col_circuit"], t["col_sel_spec"]]))

    # TAB 3: Short-Circuit & Selectivity
    with tab_sc:
        st.subheader(t["sub_sc"])
        sc_rows = [
            [t["sc_ac_icc"], f"{ac_sc['ik_main_bus_total_ka']} kA (Red/Grid: {ac_sc['ik_grid_contribution_ka']} kA + Inv.: {ac_sc['ik_inverter_contribution_ka']} kA)"],
            [t["sc_mccb_icu"], f">= {ac_sc['recommended_main_mccb_icu_ka']} kA (IEC 60947-2)"],
            [t["sc_br_icc"], f"{ac_sc['ik_inverter_branch_ka']} kA (Icn >= {ac_sc['recommended_branch_mcb_icn_ka']} kA)"],
            [t["sc_ac_sel"], ac_sc["selectivity_assessment"]],
            [t["sc_isl"], ac_sc["islanded_protection_note"]],
            [t["sc_dc_icc"], f"{dc_sc['ik_dc_busbar_ka']} kA ({dc_sc['uf5000_modules']} × Pylontech UF5000)"],
            [t["sc_dc_fuse"], dc_sc["recommended_dc_fuse_class"]],
            [t["sc_dc_sel"], dc_sc["dc_selectivity_assessment"]],
        ]
        st.table(pd.DataFrame(sc_rows, columns=[t["col_audit"], t["col_result"]]))

    # TAB 4: Live IEC 60617 Single-Line Diagram
    with tab_sld:
        st.subheader(ui["sub_sld"])
        with tempfile.NamedTemporaryFile(suffix=".svg", delete=False) as tmp_svg:
            svg_file = generate_unifilar_svg(report, tmp_svg.name)
            svg_content = Path(svg_file).read_text(encoding="utf-8")

        st.image(svg_content, use_container_width=True)

        c_sld1, c_sld2 = st.columns(2)
        c_sld1.download_button(
            label=ui["dl_svg"],
            data=svg_content.encode("utf-8"),
            file_name="bess_unifilar_iec60617.svg",
            mime="image/svg+xml",
            use_container_width=True,
        )
        try:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp_png:
                png_file = generate_unifilar_png(report, tmp_png.name)
                png_bytes = Path(png_file).read_bytes()
            c_sld2.download_button(
                label=ui["dl_png"],
                data=png_bytes,
                file_name="bess_unifilar_iec60617.png",
                mime="image/png",
                use_container_width=True,
            )
        except Exception as exc:
            c_sld2.warning(f"PNG render unavailable: {exc}")

    # TAB 5: Bill of Materials
    with tab_bom:
        st.subheader(t["sub_bom"])
        bom_df = pd.DataFrame(build_bill_of_materials(report))
        bom_df.columns = t["bom_cols"]
        st.dataframe(bom_df, use_container_width=True, hide_index=True)

    # TAB 6: Export Deliverables
    with tab_exp:
        st.subheader(t["sub_exp"])
        col_dl1, col_dl2, col_dl3 = st.columns(3)

        json_bytes = json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8")
        col_dl1.download_button(
            label=t["dl_json"],
            data=json_bytes,
            file_name="bess_design_report.json",
            mime="application/json",
            use_container_width=True,
        )

        try:
            with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp_xlsx:
                export_to_excel(report, tmp_xlsx.name)
                xlsx_bytes = Path(tmp_xlsx.name).read_bytes()
            col_dl2.download_button(
                label=t["dl_xlsx"],
                data=xlsx_bytes,
                file_name="bess_engineering_report.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
        except Exception as exc:
            col_dl2.warning(f"Excel export unavailable: {exc}")

        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_pdf:
                export_to_pdf(report, tmp_pdf.name)
                pdf_bytes = Path(tmp_pdf.name).read_bytes()
            col_dl3.download_button(
                label=t["dl_pdf"],
                data=pdf_bytes,
                file_name="bess_engineering_report.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
        except Exception as exc:
            col_dl3.warning(f"PDF export unavailable: {exc}")


if __name__ == "__main__":
    main()
