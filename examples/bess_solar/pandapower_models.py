"""Pandapower Network & Equipment Parameter Builder for Victron + Pylontech BESS + SVG + PV."""

import math


# Standard IRAM 2178 / IEC 60364-5-52 copper cable electrical parameters at 50 Hz (Ohm/km, nF/km)
IRAM_2178_CU_STD_TYPES = {
    16:  {"r_ohm_per_km": 1.150, "x_ohm_per_km": 0.088, "c_nf_per_km": 240.0, "max_i_ka": 0.107},
    25:  {"r_ohm_per_km": 0.727, "x_ohm_per_km": 0.084, "c_nf_per_km": 265.0, "max_i_ka": 0.138},
    35:  {"r_ohm_per_km": 0.524, "x_ohm_per_km": 0.081, "c_nf_per_km": 285.0, "max_i_ka": 0.171},
    50:  {"r_ohm_per_km": 0.387, "x_ohm_per_km": 0.079, "c_nf_per_km": 310.0, "max_i_ka": 0.209},
    70:  {"r_ohm_per_km": 0.268, "x_ohm_per_km": 0.076, "c_nf_per_km": 340.0, "max_i_ka": 0.269},
    95:  {"r_ohm_per_km": 0.193, "x_ohm_per_km": 0.074, "c_nf_per_km": 370.0, "max_i_ka": 0.328},
    120: {"r_ohm_per_km": 0.153, "x_ohm_per_km": 0.073, "c_nf_per_km": 395.0, "max_i_ka": 0.382},
    150: {"r_ohm_per_km": 0.124, "x_ohm_per_km": 0.072, "c_nf_per_km": 420.0, "max_i_ka": 0.441},
    185: {"r_ohm_per_km": 0.099, "x_ohm_per_km": 0.071, "c_nf_per_km": 445.0, "max_i_ka": 0.506},
    240: {"r_ohm_per_km": 0.075, "x_ohm_per_km": 0.070, "c_nf_per_km": 480.0, "max_i_ka": 0.599},
    300: {"r_ohm_per_km": 0.060, "x_ohm_per_km": 0.069, "c_nf_per_km": 510.0, "max_i_ka": 0.693},
}


def build_pandapower_parameters(
    report: dict,
    mv_grid_kv: float = 13.2,
    lv_bus_kv: float = 0.40,
    transformer_kva: float = 630.0,
    transformer_ucc_pct: float = 4.5,
    upstream_feeder_m: float = 20.0,
    upstream_section_mm2: int = 150,
    upstream_parallel: int = 1,
    ac_feeder_m: float = 15.0,
    site_active_load_kw: float | None = None,
    site_power_factor: float = 0.82,
    bess_dispatch_kw: float = 0.0,
) -> dict:
    """Extracts structured pandapower element parameters (buses, ext_grid, trafo, lines, storage, sgen, shunt/SVG, load)
    from a BESS engineering report dictionary.

    All power quantities are normalized to MW / MVAr / MVA and voltages to kV per pandapower conventions.
    Positive `bess_dispatch_kw` represents discharging into the AC bus; negative represents charging.
    """
    bess = report["bess"]
    pv = report.get("solar_pv")
    prot = report.get("protection_and_conductors", {})

    phases = bess["phases"]
    vn_lv_kv = lv_bus_kv if phases == 3 else 0.23
    sys_mva = bess["system_kva"] / 1000.0
    sys_mw = bess["system_kw"] / 1000.0
    usable_mwh = bess["usable_kwh"] / 1000.0
    nominal_mwh = bess["nominal_kwh"] / 1000.0
    max_charge_mw = round((bess["max_charge_a"] * 51.2) / 1e6, 4)

    # Default load: 80% of BESS kVA if not explicitly supplied
    if site_active_load_kw is None:
        site_active_load_kw = bess["system_kva"] * 0.80 * site_power_factor

    p_load_mw = round(site_active_load_kw / 1000.0, 4)
    phi_load = math.acos(max(0.4, min(1.0, site_power_factor)))
    q_load_mvar = round(p_load_mw * math.tan(phi_load), 4)

    # Upstream MV/LV transformer (e.g., 13.2 kV / 0.4 kV Dyn11 in Argentina)
    sn_trafo_mva = transformer_kva / 1000.0
    vkr_pct = round(min(transformer_ucc_pct * 0.28, 1.5), 3)
    pfe_kw = round(transformer_kva * 0.0018, 3)
    i0_pct = 0.35

    # Upstream feeder cable parameters (Trafo LV -> Main BESS/SVG Bus)
    up_spec = IRAM_2178_CU_STD_TYPES.get(upstream_section_mm2, IRAM_2178_CU_STD_TYPES[150])

    # BESS AC collector feeder parameters
    ac_main_cbl = prot.get("ac_main_collector", {}).get("cable", "")
    bess_mm2 = 150
    bess_parallel = 1
    for mm2 in sorted(IRAM_2178_CU_STD_TYPES.keys(), reverse=True):
        if f"{mm2} mm²" in ac_main_cbl:
            bess_mm2 = mm2
            break
    if "×" in ac_main_cbl:
        try:
            bess_parallel = int(ac_main_cbl.split("×")[0].strip())
        except ValueError:
            bess_parallel = 1
    bess_cbl_spec = IRAM_2178_CU_STD_TYPES.get(bess_mm2, IRAM_2178_CU_STD_TYPES[150])

    # Static VAR Generator (SVG) modeled as controllable reactive sgen
    svg_kvar = bess.get("svg_kvar", 0)
    svg_q_mvar = round(svg_kvar / 1000.0, 4)

    # Solar PV generation parameters (DC-coupled MPPT + AC-coupled PV inverters)
    pv_total_kwp = 0.0
    if pv:
        pv_total_kwp = pv.get("dc_coupled_kwp", 0.0) + pv.get("ac_coupled_kwp", 0.0)
    pv_p_mw = round(pv_total_kwp / 1000.0, 4)

    # Note: In pandapower `storage`, positive p_mw = charging (load convention),
    # negative p_mw = discharging (generation convention).
    # We convert user-facing `bess_dispatch_kw` (+ = discharging) to pandapower's sign convention.
    pp_storage_p_mw = round(-bess_dispatch_kw / 1000.0, 4)

    return {
        "network_meta": {
            "name": f"Victron_Pylontech_BESS_{bess['system_kva']}kVA",
            "f_hz": 50.0,
            "sn_mva": 1.0,
            "phases": phases,
            "is_grid_tied": bess["is_grid_tied"],
        },
        "buses": [
            {"id": "bus_mv", "name": f"MV_Grid_{mv_grid_kv}kV", "vn_kv": mv_grid_kv, "type": "b"},
            {"id": "bus_lv_trafo", "name": f"LV_Trafo_Secondary_{vn_lv_kv}kV", "vn_kv": vn_lv_kv, "type": "b"},
            {"id": "bus_pcc", "name": f"PCC_Main_Bus_{vn_lv_kv}kV", "vn_kv": vn_lv_kv, "type": "b"},
            {"id": "bus_bess", "name": f"BESS_AC_Collector_{vn_lv_kv}kV", "vn_kv": vn_lv_kv, "type": "b"},
        ],
        "ext_grid": {
            "bus": "bus_mv",
            "vm_pu": 1.0,
            "va_degree": 0.0,
            "s_sc_max_mva": 250.0,
            "s_sc_min_mva": 150.0,
            "rx_max": 0.1,
            "rx_min": 0.1,
            "in_service": bess["is_grid_tied"],
        },
        "transformer": {
            "hv_bus": "bus_mv",
            "lv_bus": "bus_lv_trafo",
            "name": f"Trafo_{int(transformer_kva)}kVA_{mv_grid_kv}/{vn_lv_kv}kV",
            "sn_mva": sn_trafo_mva,
            "vn_hv_kv": mv_grid_kv,
            "vn_lv_kv": vn_lv_kv,
            "vk_percent": transformer_ucc_pct,
            "vkr_percent": vkr_pct,
            "pfe_kw": pfe_kw,
            "i0_percent": i0_pct,
            "vector_group": "Dyn11",
            "shift_degree": 330,
            "in_service": bess["is_grid_tied"],
        },
        "lines": [
            {
                "from_bus": "bus_lv_trafo",
                "to_bus": "bus_pcc",
                "name": f"Main_Feeder_{upstream_parallel}x{upstream_section_mm2}mm2",
                "length_km": round(upstream_feeder_m / 1000.0, 5),
                "parallel": upstream_parallel,
                **up_spec,
            },
            {
                "from_bus": "bus_pcc",
                "to_bus": "bus_bess",
                "name": f"BESS_Collector_{bess_parallel}x{bess_mm2}mm2",
                "length_km": round(ac_feeder_m / 1000.0, 5),
                "parallel": bess_parallel,
                **bess_cbl_spec,
            },
        ],
        "storage": {
            "bus": "bus_bess",
            "name": f"BESS_{bess['total_units']}x_{bess['model']}_{bess['uf5000_modules']}xUF5000",
            "p_mw": pp_storage_p_mw,
            "q_mvar": 0.0,
            "max_e_mwh": usable_mwh,
            "min_e_mwh": round(nominal_mwh * 0.05, 4),
            "soc_percent": 50.0,
            "max_p_mw": min(sys_mw, max_charge_mw),
            "min_p_mw": -sys_mw,
            "max_q_mvar": round(sys_mva * 0.6, 4),
            "min_q_mvar": -round(sys_mva * 0.6, 4),
            "sn_mva": sys_mva,
            "controllable": True,
            "efficiency_percent": 90.0,
        },
        "svg_compensator": {
            "bus": "bus_pcc",
            "name": f"SVG_{svg_kvar}kVAr",
            "p_mw": 0.0,
            "q_mvar": min(svg_q_mvar, q_load_mvar),
            "max_q_mvar": svg_q_mvar,
            "min_q_mvar": -svg_q_mvar,
            "sn_mva": svg_q_mvar,
            "in_service": svg_kvar > 0 and phases == 3,
        },
        "solar_pv_sgen": {
            "bus": "bus_bess",
            "name": f"Solar_PV_{pv_total_kwp:.1f}kWp",
            "p_mw": pv_p_mw,
            "q_mvar": 0.0,
            "sn_mva": pv_p_mw,
            "type": "PV",
            "in_service": pv_total_kwp > 0,
        },
        "load": {
            "bus": "bus_pcc",
            "name": "Site_Facility_Load",
            "p_mw": p_load_mw,
            "q_mvar": q_load_mvar,
            "sn_mva": round(math.hypot(p_load_mw, q_load_mvar), 4),
            "const_z_p_percent": 0.0,
            "const_i_p_percent": 0.0,
            "const_z_q_percent": 0.0,
            "const_i_q_percent": 0.0,
        },
    }


def create_pandapower_network(pp_params: dict):
    """Instantiates a ready-to-run `pandapowerNet` object from `build_pandapower_parameters()`.

    Requires `pandapower` to be installed in the environment (`pip install pandapower`).
    """
    import pandapower as pp

    meta = pp_params["network_meta"]
    net = pp.create_empty_network(name=meta["name"], f_hz=meta["f_hz"], sn_mva=meta["sn_mva"])

    bus_map = {}
    for b in pp_params["buses"]:
        bus_map[b["id"]] = pp.create_bus(net, vn_kv=b["vn_kv"], name=b["name"], type=b["type"])

    eg = pp_params["ext_grid"]
    if eg["in_service"]:
        pp.create_ext_grid(
            net,
            bus=bus_map[eg["bus"]],
            vm_pu=eg["vm_pu"],
            va_degree=eg["va_degree"],
            s_sc_max_mva=eg["s_sc_max_mva"],
            s_sc_min_mva=eg["s_sc_min_mva"],
            rx_max=eg["rx_max"],
            rx_min=eg["rx_min"],
            name="Utility_Ext_Grid",
        )

    tr = pp_params["transformer"]
    if tr["in_service"]:
        pp.create_transformer_from_parameters(
            net,
            hv_bus=bus_map[tr["hv_bus"]],
            lv_bus=bus_map[tr["lv_bus"]],
            sn_mva=tr["sn_mva"],
            vn_hv_kv=tr["vn_hv_kv"],
            vn_lv_kv=tr["vn_lv_kv"],
            vk_percent=tr["vk_percent"],
            vkr_percent=tr["vkr_percent"],
            pfe_kw=tr["pfe_kw"],
            i0_percent=tr["i0_percent"],
            vector_group=tr["vector_group"],
            shift_degree=tr["shift_degree"],
            name=tr["name"],
        )

    for ln in pp_params["lines"]:
        pp.create_line_from_parameters(
            net,
            from_bus=bus_map[ln["from_bus"]],
            to_bus=bus_map[ln["to_bus"]],
            length_km=ln["length_km"],
            r_ohm_per_km=ln["r_ohm_per_km"],
            x_ohm_per_km=ln["x_ohm_per_km"],
            c_nf_per_km=ln["c_nf_per_km"],
            max_i_ka=ln["max_i_ka"],
            parallel=ln["parallel"],
            name=ln["name"],
        )

    ld = pp_params["load"]
    pp.create_load(
        net,
        bus=bus_map[ld["bus"]],
        p_mw=ld["p_mw"],
        q_mvar=ld["q_mvar"],
        sn_mva=ld["sn_mva"],
        const_z_p_percent=ld["const_z_p_percent"],
        const_i_p_percent=ld["const_i_p_percent"],
        const_z_q_percent=ld["const_z_q_percent"],
        const_i_q_percent=ld["const_i_q_percent"],
        name=ld["name"],
    )

    st_cfg = pp_params["storage"]
    pp.create_storage(
        net,
        bus=bus_map[st_cfg["bus"]],
        p_mw=st_cfg["p_mw"],
        max_e_mwh=st_cfg["max_e_mwh"],
        min_e_mwh=st_cfg["min_e_mwh"],
        soc_percent=st_cfg["soc_percent"],
        q_mvar=st_cfg["q_mvar"],
        sn_mva=st_cfg["sn_mva"],
        max_p_mw=st_cfg["max_p_mw"],
        min_p_mw=st_cfg["min_p_mw"],
        max_q_mvar=st_cfg["max_q_mvar"],
        min_q_mvar=st_cfg["min_q_mvar"],
        controllable=st_cfg["controllable"],
        name=st_cfg["name"],
    )

    svg = pp_params["svg_compensator"]
    if svg["in_service"]:
        pp.create_sgen(
            net,
            bus=bus_map[svg["bus"]],
            p_mw=svg["p_mw"],
            q_mvar=svg["q_mvar"],
            sn_mva=svg["sn_mva"],
            max_q_mvar=svg["max_q_mvar"],
            min_q_mvar=svg["min_q_mvar"],
            type="SVG",
            name=svg["name"],
        )

    pv = pp_params["solar_pv_sgen"]
    if pv["in_service"]:
        pp.create_sgen(
            net,
            bus=bus_map[pv["bus"]],
            p_mw=pv["p_mw"],
            q_mvar=pv["q_mvar"],
            sn_mva=pv["sn_mva"],
            type="PV",
            name=pv["name"],
        )

    return net
