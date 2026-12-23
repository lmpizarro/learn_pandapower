import math

XLPE_90C_AMPACITY_MM2 = [
    (1.5, 24), (2.5, 33), (4, 45), (6, 58), (10, 80), (16, 107),
    (25, 138), (35, 171), (50, 209), (70, 269), (95, 328), (120, 382),
    (150, 441), (185, 506), (240, 599), (300, 693),
]

STANDARD_IEC_BREAKERS_A = [
    16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000
]

COPPER_BUSBARS_DIN43671 = [
    ("20 × 5 mm (100 mm²)", 275),
    ("30 × 5 mm (150 mm²)", 400),
    ("40 × 5 mm (200 mm²)", 520),
    ("50 × 5 mm (250 mm²)", 630),
    ("60 × 5 mm (300 mm²)", 750),
    ("80 × 5 mm (400 mm²)", 950),
    ("60 × 10 mm (600 mm²)", 1100),
    ("80 × 10 mm (800 mm²)", 1400),
    ("100 × 10 mm (1000 mm²)", 1700),
    ("2 × (80 × 10 mm) Parallel", 2500),
    ("2 × (100 × 10 mm) Parallel", 3050),
    ("3 × (100 × 10 mm) Parallel", 4200),
    ("4 × (100 × 10 mm) Parallel", 5200),
]

VICTRON_DC_SPECS = {
    5:  {"fuse_a": 200, "cable_5m": "1 × 70 mm²",  "cable_10m": "2 × 50 mm²"},
    8:  {"fuse_a": 300, "cable_5m": "2 × 50 mm²",  "cable_10m": "2 × 70 mm²"},
    10: {"fuse_a": 400, "cable_5m": "2 × 70 mm²",  "cable_10m": "2 × 95 mm²"},
    15: {"fuse_a": 600, "cable_5m": "2 × 95 mm²",  "cable_10m": "2 × 150 mm²"},
}


def next_standard_breaker(design_current_a: float) -> int:
    for rating in STANDARD_IEC_BREAKERS_A:
        if rating >= design_current_a:
            return rating
    return math.ceil(design_current_a / 100) * 100


def select_ac_conductor_iec(
    in_breaker_a: int,
    length_m: float,
    phases: int,
    voltage_v: float,
    max_vdrop_pct: float = 1.5,
    temp_derating: float = 0.91,
) -> dict:
    rho_cu = 0.0225
    k_phase = math.sqrt(3) if phases == 3 else 2.0

    for section_mm2, iz_base in XLPE_90C_AMPACITY_MM2:
        iz_derated = round(iz_base * temp_derating, 1)
        if iz_derated < in_breaker_a:
            continue
        v_drop = (k_phase * rho_cu * length_m * in_breaker_a) / section_mm2
        v_drop_pct = round((v_drop / voltage_v) * 100, 2)
        if v_drop_pct <= max_vdrop_pct:
            return {
                "conductors_per_phase": 1,
                "section_mm2": section_mm2,
                "label": f"1 × {section_mm2} mm²",
                "iz_derated_a": iz_derated,
                "v_drop_pct": v_drop_pct,
            }

    for n_parallel in range(2, 7):
        for section_mm2, iz_base in XLPE_90C_AMPACITY_MM2:
            if section_mm2 < 50:
                continue
            iz_derated = round(iz_base * temp_derating * n_parallel * 0.85, 1)
            if iz_derated < in_breaker_a:
                continue
            v_drop = (k_phase * rho_cu * length_m * in_breaker_a) / (section_mm2 * n_parallel)
            v_drop_pct = round((v_drop / voltage_v) * 100, 2)
            if v_drop_pct <= max_vdrop_pct:
                return {
                    "conductors_per_phase": n_parallel,
                    "section_mm2": section_mm2,
                    "label": f"{n_parallel} × {section_mm2} mm²",
                    "iz_derated_a": iz_derated,
                    "v_drop_pct": v_drop_pct,
                }

    return {"label": "Custom busduct required", "iz_derated_a": 0, "v_drop_pct": 0.0}


def select_dc_busbar(total_dc_current_a: float) -> dict:
    required_a = total_dc_current_a * 1.20
    for label, ampacity in COPPER_BUSBARS_DIN43671:
        if ampacity >= required_a:
            return {"busbar_spec": label, "rated_ampacity_a": ampacity}
    return {"busbar_spec": "Custom laminated/high-ampacity busbar", "rated_ampacity_a": math.ceil(required_a)}


def size_conductors_and_protections(
    bess_config: dict,
    dc_one_way_m: float = 3.0,
    ac_feeder_m: float = 15.0,
    svg_kvar: int = 0,
    pv_result: dict | None = None,
) -> dict:
    phases = bess_config["phases"]
    u_phase = bess_config["units_per_phase"]
    u_total = bess_config["total_units"]
    sys_kva = bess_config["system_kva"]
    sys_kw = bess_config["system_kw"]
    modules = bess_config["uf5000_modules"]
    model = bess_config["model"]

    unit_kva = int(model.split("/")[1]) // 1000
    v_ll_or_ln = 400.0 if phases == 3 else 230.0
    poles_str = "4P (3P+N)" if phases == 3 else "2P (1P+N)"

    dc_spec = VICTRON_DC_SPECS[unit_kva]
    inv_dc_cable = dc_spec["cable_5m"] if dc_one_way_m <= 5.0 else dc_spec["cable_10m"]
    inv_dc_fuse_a = dc_spec["fuse_a"]

    max_dc_disch_a = round((sys_kw * 1000) / (48.0 * 0.96))
    dc_busbar = select_dc_busbar(max_dc_disch_a)

    battery_groups = math.ceil(modules / 16)
    battery_cable_pairs = modules

    unit_transfer_a = 50 if (unit_kva == 5 and model.startswith("MultiPlus")) else 100
    unit_ac_breaker_a = unit_transfer_a
    unit_ac_cable = select_ac_conductor_iec(
        in_breaker_a=unit_ac_breaker_a,
        length_m=min(ac_feeder_m, 10.0),
        phases=1,
        voltage_v=230.0,
        max_vdrop_pct=1.0,
    )

    nom_phase_current_a = (sys_kva * 1000) / ((math.sqrt(3) * 400.0) if phases == 3 else 230.0)
    main_ac_design_a = max(nom_phase_current_a * 1.15, unit_transfer_a * u_phase)
    main_ac_breaker_a = next_standard_breaker(main_ac_design_a)
    main_ac_cable = select_ac_conductor_iec(
        in_breaker_a=main_ac_breaker_a,
        length_m=ac_feeder_m,
        phases=phases,
        voltage_v=v_ll_or_ln,
        max_vdrop_pct=1.5,
    )

    s_phase_total = main_ac_cable.get("section_mm2", 16) * main_ac_cable.get("conductors_per_phase", 1)
    if s_phase_total <= 16:
        pe_mm2 = s_phase_total
    elif s_phase_total <= 35:
        pe_mm2 = 16
    else:
        pe_mm2 = math.ceil(s_phase_total / 2)

    svg_protection = None
    if svg_kvar > 0 and phases == 3:
        svg_in_a = (svg_kvar * 1000) / (math.sqrt(3) * 400.0)
        svg_breaker_a = next_standard_breaker(svg_in_a * 1.30)
        svg_cable = select_ac_conductor_iec(svg_breaker_a, ac_feeder_m, 3, 400.0, max_vdrop_pct=1.5)
        svg_protection = {
            "breaker": f"{svg_breaker_a} A 3P MCCB (Curve C)",
            "cable": f"3 × ({svg_cable['label']}) + PE (IRAM 2178 XLPE 90°C)",
        }

    pv_protection = None
    if pv_result:
        ac_kwp = pv_result.get("ac_coupled_kwp", 0.0)
        mppt_units = pv_result.get("mppt_rs_450_100_units", 0)
        pv_protection = {}
        if mppt_units > 0:
            pv_protection["mppt_dc_battery_side"] = (
                f"{mppt_units} × (125 A DC NH00/MEGA fuse + 35 mm² Cu per MPPT RS 450/100)"
            )
            pv_protection["mppt_pv_strings"] = (
                "6 mm² solar cable (IEC 62930) + 15 A / 1000 VDC gPV fuses + Type 2 DC SPD per tracker"
            )
        if ac_kwp > 0:
            ac_pv_i = (ac_kwp * 1000) / ((math.sqrt(3) * 400.0) if phases == 3 else 230.0)
            ac_pv_brk = next_standard_breaker(ac_pv_i * 1.25)
            ac_pv_cbl = select_ac_conductor_iec(ac_pv_brk, ac_feeder_m, phases, v_ll_or_ln, 1.5)
            pv_protection["ac_coupled_pv"] = (
                f"{ac_pv_brk} A {poles_str} MCB/MCCB | Cable: {ac_pv_cbl['label']}"
            )

    result = {
        "dc_busbar": dc_busbar,
        "inverter_dc_feeder": {
            "per_unit_cable": f"{inv_dc_cable} (+ and -, symmetric lengths, <= {dc_one_way_m} m)",
            "per_unit_fuse": f"{inv_dc_fuse_a} A NH2 / Class-T DC fuse (min. 20 kA interrupting rating)",
            "total_units": u_total,
        },
        "battery_dc_feeders": {
            "groups": battery_groups,
            "per_module_cable": f"{battery_cable_pairs} pairs × 25 mm² (4 AWG) to DC busbar",
            "per_module_fuse": "125 A NH00 gG / Class-T DC fuse per 25 mm² pair (or 200 A per 2-module 50 mm² pair)",
        },
        "ac_per_inverter": {
            "breaker_ac_in_and_out": f"{unit_ac_breaker_a} A 2P MCB (Curve C, Icn >= 10 kA) per inverter",
            "cable": f"1P+N+PE: {unit_ac_cable['label']} (IRAM 2178 XLPE 90°C)",
        },
        "ac_main_collector": {
            "breaker": f"{main_ac_breaker_a} A {poles_str} MCCB (Adjustable thermal-magnetic, Icu >= 25/36 kA)",
            "cable": f"{main_ac_cable['label']} per phase + Neutral + {pe_mm2} mm² PE (ΔU = {main_ac_cable['v_drop_pct']}%)",
            "rcd": "300 mA Type B RCD (selective/time-delayed) on upstream AC-In; 30 mA Type A/B on final AC-Out-1 load circuits",
        },
        "svg_protection": svg_protection,
        "pv_protection": pv_protection,
    }

    print("\n" + "=" * 72)
    print("CONDUCTOR, BUSBAR & PROTECTION SCHEDULE (IEC / AEA 90364)")
    print("=" * 72)
    print(f"Main 48V DC Busbars (+ & -):  {dc_busbar['busbar_spec']} (Rated {dc_busbar['rated_ampacity_a']} A)")
    print(f"Inverter DC Cables ({u_total}x):      {result['inverter_dc_feeder']['per_unit_cable']}")
    print(f"Inverter DC Fuses ({u_total}x):       {result['inverter_dc_feeder']['per_unit_fuse']}")
    print(f"Battery DC Cabling ({modules} mod):   {result['battery_dc_feeders']['per_module_cable']}")
    print(f"Battery DC Fuses:              {result['battery_dc_feeders']['per_module_fuse']}")
    print("-" * 72)
    print(f"Per-Inverter AC Breakers:      {result['ac_per_inverter']['breaker_ac_in_and_out']}")
    print(f"Per-Inverter AC Cables:        {result['ac_per_inverter']['cable']}")
    print(f"Main AC Collector Breaker:     {result['ac_main_collector']['breaker']}")
    print(f"Main AC Collector Cable:       {result['ac_main_collector']['cable']}")
    print(f"Differential Protection (RCD): {result['ac_main_collector']['rcd']}")
    if svg_protection:
        print("-" * 72)
        print(f"SVG Branch Breaker:            {svg_protection['breaker']}")
        print(f"SVG Branch Cable:              {svg_protection['cable']}")
    if pv_protection:
        print("-" * 72)
        for k, v in pv_protection.items():
            print(f"PV ({k}): {v}")
    print("=" * 72)

    return result
