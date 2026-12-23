import math


def ask_choice(prompt: str, options: dict[str, str]) -> str:
    print(f"\n{prompt}")
    for key, label in options.items():
        print(f"  [{key}] {label}")
    while True:
        choice = input("Select option: ").strip().lower()
        if choice in options:
            return choice
        print(f"Invalid input. Choose one of: {', '.join(options.keys())}")


def ask_float(prompt: str, min_val: float = 0.01, max_val: float = 1e6) -> float:
    while True:
        try:
            val = float(input(f"\n{prompt}: ").strip())
            if min_val <= val <= max_val:
                return val
            print(f"Please enter a value between {min_val} and {max_val}.")
        except ValueError:
            print("Please enter a valid number.")


def select_standard_svg_kvar(required_kvar: float) -> int:
    """Selects the next standard commercial 3-phase SVG rack/wall rating (kVAr)."""
    standard_sizes = [15, 25, 30, 50, 75, 100, 150, 200, 250, 300, 400, 500]
    for size in standard_sizes:
        if size >= required_kvar:
            return size
    return math.ceil(required_kvar / 50) * 50


def select_victron_pylontech_bess() -> dict:
    print("=== Victron + Pylontech UF5000 BESS + SVG Configuration Wizard ===")

    app_type = ask_choice(
        "1. Application type:",
        {
            "1": "Grid-tied ESS (with utility interconnection)",
            "2": "Off-grid / Generator only",
        },
    )
    phases = (
        3
        if ask_choice(
            "2. AC system phase configuration:",
            {
                "1": "Single-phase (230 V)",
                "3": "Three-phase Wye (380/400 V)",
            },
        )
        == "3"
        else 1
    )

    target_kva = ask_float("3. Required continuous apparent power (kVA)")
    target_kwh = ask_float("4. Required usable battery storage (kWh)")

    has_generator = (
        ask_choice(
            "5. Do you have a permanent backup diesel/gas generator?",
            {"y": "Yes (dual AC source)", "n": "No (grid or solar only)"},
        )
        == "y"
    )

    has_inductive = (
        ask_choice(
            "6. Does the site have inductive loads (motors, HVAC, VFDs) risking cos(phi) penalties?",
            {"y": "Yes", "n": "No"},
        )
        == "y"
    )

    svg_recommended = False
    svg_selected_kvar = 0
    svg_raw_kvar = 0.0
    svg_note = ""

    if has_inductive:
        inductive_kw = ask_float("   6a. Peak inductive active load (kW)")
        current_pf = ask_float(
            "   6b. Current average power factor cos(phi) (e.g., 0.78)",
            min_val=0.40,
            max_val=0.99,
        )
        target_pf = ask_float(
            "   6c. Target utility power factor cos(phi) (e.g., 0.96 for Edenor/Edesur)",
            min_val=0.85,
            max_val=1.00,
        )
        load_dynamics = ask_choice(
            "   6d. Load switching speed / harmonic profile:",
            {
                "1": "Fast-changing loads (VFDs, cranes, welders, elevators) or high harmonics",
                "2": "Slow, steady inductive loads (pumps, fans, fixed HVAC)",
            },
        )

        if target_pf > current_pf:
            phi_1 = math.acos(current_pf)
            phi_2 = math.acos(target_pf)
            svg_raw_kvar = round(inductive_kw * (math.tan(phi_1) - math.tan(phi_2)), 1)
            svg_selected_kvar = select_standard_svg_kvar(svg_raw_kvar)
            svg_recommended = True
            if phases == 1:
                svg_note = "Commercial SVGs are 3-phase; use a single-phase detuned capacitor bank instead."
            elif load_dynamics == "2" and svg_selected_kvar <= 30:
                svg_note = (
                    "SVG selected for zero resonance with inverters (a 7% detuned capacitor bank "
                    "is a lower-cost alternative for slow loads)."
                )
            else:
                svg_note = (
                    "3-Phase Static VAR Generator (SVG) strongly recommended for fast stepless "
                    "compensation & harmonic immunity."
                )

    is_grid_tied = app_type == "1"
    candidates = []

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
        print(
            f"\n[!] Requested power exceeds single-cluster 48 V Victron limits "
            f"({270 if phases == 3 else 90} kVA max). Split into multiple independent clusters."
        )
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

    print("\n" + "=" * 68)
    print("RECOMMENDED BESS & REACTIVE COMPENSATION CONFIGURATION")
    print("=" * 68)
    print(f"Inverter Model:        {model} (ALL units identical)")
    print(f"Topology:              {phases}-Phase | {u_phase} unit(s)/phase ({u_total} total)")
    print(f"System Output (25°C):  {sys_kva} kVA / {sys_kw:.1f} kW")
    print(f"Max Charge / Disch.:   {sys_chg_a} A charge | ~{max_discharge_a} A continuous discharge")
    print(f"Battery Bank:          {modules} × Pylontech UF5000 ({nominal_kwh} kWh nominal / {usable_kwh} kWh usable)")
    print(
        "BMS Communication:     Cerbo GX + "
        + ("Pylontech LV-Hub (required >16 modules)" if lv_hub_needed else "Direct BMS-Can (no LV-Hub needed)")
    )

    if svg_recommended:
        print("-" * 68)
        print(f"Reactive Compensation: {svg_selected_kvar} kVAr (calculated need: {svg_raw_kvar} kVAr)")
        print(f"PFC Recommendation:    {svg_note}")
        if phases == 3:
            svg_breaker_a = math.ceil((svg_selected_kvar * 1000) / (math.sqrt(3) * 400) * 1.25)
            print(f"SVG Branch Breaker:    ~{svg_breaker_a} A 3-pole MCCB (at 400 V)")

    print("\nMANDATORY COMPLIANCE & WIRING NOTES:")
    if exceeds_single_cluster:
        print("  - [WARNING] >96 UF5000 modules exceeds one Pylontech LV-Hub limit; split into 2 independent BESS clusters.")
    if is_grid_tied and is_quattro:
        print("  - [GRID CODE] Install an external anti-islanding relay (e.g., Ziehl UFR1001E) + main AC contactor.")
    if not is_grid_tied and not is_quattro and u_phase > 1:
        print("  - [OFF-GRID] Parallel MultiPlus-II 8k/10k/15k requires an external transfer switch + s99 firmware.")
    if svg_recommended and phases == 3:
        print("  - [CT PLACEMENT] Place SVG CTs (Set 1) immediately after the utility meter, and Victron EM540 CTs (Set 2) downstream of the SVG tap-off.")
    print("=" * 68)

    return {
        "model": model,
        "is_grid_tied": is_grid_tied,
        "phases": phases,
        "units_per_phase": u_phase,
        "total_units": u_total,
        "system_kva": sys_kva,
        "system_kw": sys_kw,
        "max_charge_a": sys_chg_a,
        "uf5000_modules": modules,
        "nominal_kwh": nominal_kwh,
        "usable_kwh": usable_kwh,
        "lv_hub_needed": lv_hub_needed,
        "svg_kvar": svg_selected_kvar,
    }
