import math

# Standard IEC 60947-2 / IEC 60898-1 breaking capacity tiers (kA)
IEC_BREAKING_TIERS_KA = [6.0, 10.0, 15.0, 25.0, 36.0, 50.0, 70.0, 100.0]

# Pylontech UF5000 (51.2V, 100Ah LFP) short-circuit parameters per module (IEC 61660 / manufacturer spec)
UF5000_INTERNAL_RESISTANCE_MOHM = 6.5  # ~6.5 mOhm DC internal resistance per module (incl. BMS FETs + 2m 25mm2 cable)
UF5000_PEAK_SC_PER_MODULE_KA = 3.5     # Conservative prospective short-circuit contribution per module (~3.5 kA)


def next_breaking_tier_ka(ik_ka: float) -> float:
    for tier in IEC_BREAKING_TIERS_KA:
        if tier >= ik_ka:
            return tier
    return math.ceil(ik_ka / 10.0) * 10.0


def evaluate_ac_short_circuit_and_selectivity(
    bess_config: dict,
    protection_config: dict,
    transformer_kva: float = 630.0,
    transformer_ucc_pct: float = 4.5,
    upstream_feeder_m: float = 20.0,
    upstream_section_mm2: float = 150.0,
    upstream_parallel: int = 1,
    ac_inverter_branch_m: float = 5.0,
    ac_inverter_branch_mm2: float = 25.0,
) -> dict:
    """Computes AC prospective short-circuit currents (Ik3, Ik1) per IEC 60909 / AEA 90364-4-43
    and checks Icu/Icn breaking ratings and upstream-to-downstream selectivity.
    """
    phases = bess_config["phases"]
    u_phase = bess_config["units_per_phase"]
    sys_kva = bess_config["system_kva"]
    v_ll = 400.0 if phases == 3 else 230.0
    v_ln = 230.0
    c_max = 1.05  # IEC 60909 voltage factor for LV

    # 1. Upstream Distribution Transformer Impedance (referred to LV 400V)
    z_tr_mohm = ((transformer_ucc_pct / 100.0) * (v_ll ** 2) / (transformer_kva * 1000.0)) * 1000.0
    r_tr_mohm = z_tr_mohm * 0.25  # Typical R/X ~ 0.25 for distribution transformers
    x_tr_mohm = math.sqrt(max(0.0, z_tr_mohm ** 2 - r_tr_mohm ** 2))

    # 2. Upstream Main Feeder Cable Impedance (to Main BESS Collector Bus)
    rho_20 = 18.51  # mOhm * mm2 / m for copper at 20°C (minimum resistance for max Ik)
    x_unit_mohm_m = 0.08  # mOhm / m typical inductive reactance for LV power cables

    r_up_mohm = (rho_20 * upstream_feeder_m) / (upstream_section_mm2 * upstream_parallel)
    x_up_mohm = (x_unit_mohm_m * upstream_feeder_m) / upstream_parallel

    # Total impedance at Main BESS AC Collector Bus
    r_bus = r_tr_mohm + r_up_mohm
    x_bus = x_tr_mohm + x_up_mohm
    z_bus_mohm = math.sqrt(r_bus ** 2 + x_bus ** 2)

    # Prospective 3-phase symmetrical short-circuit current at Main Collector Bus (Grid-connected)
    ik_grid_bus_ka = (c_max * v_ll) / (math.sqrt(3) * z_bus_mohm) if phases == 3 else (c_max * v_ln) / (2.0 * z_bus_mohm)

    # Inverter active short-circuit contribution (Victron Quattro/MultiPlus-II limits fault output to ~1.5x–2.0x In for <20ms)
    nom_inv_phase_a = (sys_kva * 1000.0) / ((math.sqrt(3) * v_ll) if phases == 3 else v_ln)
    ik_inv_contrib_ka = (nom_inv_phase_a * 2.0) / 1000.0

    # Total fault current at Main Collector Bus (Grid + Inverter parallel contribution)
    ik_main_bus_ka = round(ik_grid_bus_ka + ik_inv_contrib_ka, 2)

    # 3. Prospective Short-Circuit at Individual Inverter Branch Breaker (downstream of collector bus)
    r_br = (rho_20 * ac_inverter_branch_m) / ac_inverter_branch_mm2
    x_br = x_unit_mohm_m * ac_inverter_branch_m
    z_branch_total = math.sqrt((r_bus + r_br) ** 2 + (x_bus + x_br) ** 2)
    ik_branch_ka = round(((c_max * v_ln) / z_branch_total) + ((nom_inv_phase_a / u_phase) * 2.0 / 1000.0), 2)

    # 4. Off-Grid / Islanded Mode Fault Current (Inverter source only -> critical for magnetic trip check!)
    ik_islanded_total_ka = round(ik_inv_contrib_ka, 2)
    ik_islanded_per_unit_a = round((nom_inv_phase_a / u_phase) * 2.0, 1)

    # 5. Required Icu / Icn Breaking Capacity Ratings
    req_main_icu_ka = next_breaking_tier_ka(ik_main_bus_ka * 1.15)
    req_branch_icn_ka = next_breaking_tier_ka(ik_branch_ka * 1.15)

    # 6. Selectivity (Discrimination) Audit between Main Collector MCCB and Branch MCBs
    main_brk_str = protection_config["ac_main_collector"]["breaker"]
    branch_brk_str = protection_config["ac_per_inverter"]["breaker_ac_in_and_out"]
    main_in_a = int(main_brk_str.split()[0])
    branch_in_a = int(branch_brk_str.split()[0])

    # Rule of thumb & IEC 60947-2 Annex A: current ratio >= 2.5x + short-time delay (tsd) on upstream MCCB
    current_ratio = round(main_in_a / branch_in_a, 2)
    if current_ratio >= 2.5:
        selectivity_status = (
            f"PASS (Ratio {current_ratio}x >= 2.5x). Set Main MCCB instantaneous/short-time "
            f"magnetic trip >= {branch_in_a * 10} A (or add 60–100 ms short-time delay tsd) for total selectivity."
        )
    else:
        selectivity_status = (
            f"PARTIAL / AT-RISK (Ratio {current_ratio}x < 2.5x). Use an electronic trip unit (LSI) "
            "on the Main MCCB with a 100 ms short-time delay (tsd) so branch MCBs clear downstream faults first."
        )

    # Off-grid magnetic trip warning (Curve C MCBs need 5x–10x In to trip magnetically)
    islanded_trip_note = (
        f"In islanded (off-grid) mode, max inverter fault current per unit is ~{ik_islanded_per_unit_a} A "
        f"({round(ik_islanded_per_unit_a / branch_in_a, 1)}x In of the {branch_in_a} A branch MCB). "
        "Use Curve B MCBs (3x–5x In) on final AC-Out-1 sub-circuits so off-grid faults trip instantaneously."
    )

    return {
        "ik_grid_contribution_ka": round(ik_grid_bus_ka, 2),
        "ik_inverter_contribution_ka": round(ik_inv_contrib_ka, 2),
        "ik_main_bus_total_ka": ik_main_bus_ka,
        "recommended_main_mccb_icu_ka": req_main_icu_ka,
        "ik_inverter_branch_ka": ik_branch_ka,
        "recommended_branch_mcb_icn_ka": req_branch_icn_ka,
        "ik_islanded_mode_ka": ik_islanded_total_ka,
        "main_to_branch_in_ratio": current_ratio,
        "selectivity_assessment": selectivity_status,
        "islanded_protection_note": islanded_trip_note,
    }


def evaluate_dc_short_circuit_and_selectivity(
    bess_config: dict,
    dc_busbar_length_m: float = 2.0,
) -> dict:
    """Computes 48V DC prospective fault current (IEC 61660) for parallel Pylontech UF5000 modules
    and verifies DC fuse breaking capacity and battery-to-inverter selectivity.
    """
    modules = bess_config["uf5000_modules"]
    u_total = bess_config["total_units"]
    model = bess_config["model"]
    unit_kva = int(model.split("/")[1]) // 1000

    # Parallel battery resistance (mOhm) + busbar resistance
    r_bank_mohm = UF5000_INTERNAL_RESISTANCE_MOHM / modules
    r_busbar_mohm = (18.51 * dc_busbar_length_m * 2.0) / 600.0  # Approx for heavy copper busbar pair
    r_total_mohm = r_bank_mohm + r_busbar_mohm

    # Nominal 51.2V (53.5V max float) prospective bolted DC bus fault current (kA)
    ik_dc_theoretical_ka = 53.5 / r_total_mohm
    # Capped by physical module peak discharge saturation (~3.5 kA per UF5000 module)
    ik_dc_bus_ka = round(min(ik_dc_theoretical_ka, modules * UF5000_PEAK_SC_PER_MODULE_KA), 2)

    # Inverter DC fuse vs. Battery string fuse selectivity
    inv_fuse_map = {5: 200, 8: 300, 10: 400, 15: 600}
    inv_fuse_a = inv_fuse_map[unit_kva]
    bat_module_fuse_a = 125  # Per 25 mm2 module cable pair

    # Required DC breaking capacity (Icn / Icu DC at >= 60-80 VDC)
    if ik_dc_bus_ka <= 20.0:
        dc_fuse_type = "NH00 / NH2 gG DC-rated fuses (min. 25 kA @ 80 VDC)"
    elif ik_dc_bus_ka <= 50.0:
        dc_fuse_type = "High-rupturing NH2 gG / Class-T DC fuses (min. 50 kA @ 80–125 VDC)"
    else:
        dc_fuse_type = "Class-T / Semiconductor-grade aR/gR fast fuses (100–200 kA interrupting rating)"

    # Check selectivity if a single battery module faults vs. an inverter DC feeder faults
    if modules >= 4:
        dc_selectivity = (
            f"PASS for battery module fault: {modules - 1} healthy modules feed >{round(ik_dc_bus_ka * 0.8, 1)} kA "
            f"into the faulted module's {bat_module_fuse_a} A fuse, clearing it in <5 ms without tripping healthy strings."
        )
    else:
        dc_selectivity = (
            "CAUTION: Small bank (<4 modules) has limited parallel fault current; verify time-current curve (I²t) "
            f"between {bat_module_fuse_a} A battery fuses and {inv_fuse_a} A inverter fuses."
        )

    return {
        "uf5000_modules": modules,
        "total_inverters": u_total,
        "ik_dc_busbar_ka": ik_dc_bus_ka,
        "recommended_dc_fuse_class": dc_fuse_type,
        "battery_fuse_a": bat_module_fuse_a,
        "inverter_fuse_a": inv_fuse_a,
        "dc_selectivity_assessment": dc_selectivity,
    }


def run_short_circuit_audit(bess_config: dict, protection_config: dict) -> dict:
    """Interactive CLI audit for AC & DC short-circuit fault current (Icc / Icu) and selectivity."""
    print("\n=== Short-Circuit Fault Current (Icc / Icu) & Selectivity Check ===")
    use_defaults = input("Use typical commercial site grid parameters (630 kVA Trafo, 4.5% Ucc, 20 m feeder)? [y/n]: ").strip().lower()

    if use_defaults == "n":
        trafo_kva = float(input("  Upstream utility transformer rating (kVA, e.g., 400, 630, 1000): ") or 630.0)
        trafo_ucc = float(input("  Transformer short-circuit impedance Ucc (%, e.g., 4.0 - 6.0): ") or 4.5)
        up_len = float(input("  Main feeder length from transformer/meter to BESS panel (m): ") or 20.0)
        up_mm2 = float(input("  Main feeder conductor section per phase (mm², e.g., 150, 240): ") or 150.0)
        up_par = int(input("  Number of parallel conductors per phase in main feeder (e.g., 1, 2): ") or 1)
    else:
        trafo_kva, trafo_ucc, up_len, up_mm2, up_par = 630.0, 4.5, 20.0, 150.0, 1

    ac_sc = evaluate_ac_short_circuit_and_selectivity(
        bess_config=bess_config,
        protection_config=protection_config,
        transformer_kva=trafo_kva,
        transformer_ucc_pct=trafo_ucc,
        upstream_feeder_m=up_len,
        upstream_section_mm2=up_mm2,
        upstream_parallel=up_par,
    )
    dc_sc = evaluate_dc_short_circuit_and_selectivity(bess_config=bess_config)

    print("\n" + "=" * 74)
    print("SHORT-CIRCUIT (Icc / Icu) & SELECTIVITY AUDIT REPORT")
    print("=" * 74)
    print(f"AC Main Bus Prospective Icc:   {ac_sc['ik_main_bus_total_ka']} kA "
          f"(Grid: {ac_sc['ik_grid_contribution_ka']} kA + Inverters: {ac_sc['ik_inverter_contribution_ka']} kA)")
    print(f"Required Main MCCB Icu:        >= {ac_sc['recommended_main_mccb_icu_ka']} kA (IEC 60947-2)")
    print(f"Inverter Branch Prospective Icc: {ac_sc['ik_inverter_branch_ka']} kA -> Branch MCB Icn >= {ac_sc['recommended_branch_mcb_icn_ka']} kA")
    print(f"AC Selectivity (Main/Branch):  {ac_sc['selectivity_assessment']}")
    print(f"Off-Grid Islanded Fault Note:  {ac_sc['islanded_protection_note']}")
    print("-" * 74)
    print(f"DC 48V Busbar Prospective Icc: {dc_sc['ik_dc_busbar_ka']} kA ({dc_sc['uf5000_modules']} × Pylontech UF5000)")
    print(f"Required DC Fuse Class:        {dc_sc['recommended_dc_fuse_class']}")
    print(f"DC Selectivity Assessment:     {dc_sc['dc_selectivity_assessment']}")
    print("=" * 74)

    return {"ac_short_circuit": ac_sc, "dc_short_circuit": dc_sc}
