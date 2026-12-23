import math
from bess_selector import ask_choice, ask_float


def size_solar_pv(
    daily_kwh_target: float,
    peak_sun_hours: float,
    bess_config: dict,
    coupling: str = "hybrid",
    ac_pv_on_critical_out: bool = True,
    performance_ratio: float = 0.80,
) -> dict:
    """Sizes a Solar PV array and Victron MPPT / AC-coupled split for an existing BESS config."""
    sys_kw_ac = bess_config["system_kw"]
    uf5000_modules = bess_config["uf5000_modules"]
    inverter_chg_a = bess_config.get("max_charge_a", 0)
    is_grid_tied = bess_config.get("is_grid_tied", True)

    required_kwp = daily_kwh_target / (peak_sun_hours * performance_ratio)

    max_bank_charge_a = uf5000_modules * 100
    max_mppt_kwp_full_bank = (max_bank_charge_a * 51.2) / 1000.0
    remaining_dc_a = max(0, max_bank_charge_a - inverter_chg_a)
    max_mppt_kwp_simultaneous = (remaining_dc_a * 51.2) / 1000.0

    max_ac_out1_kw = sys_kw_ac if ac_pv_on_critical_out else float("inf")

    notes = []
    dc_kwp = 0.0
    ac_kwp = 0.0

    if coupling == "dc":
        dc_kwp = min(required_kwp, max_mppt_kwp_full_bank)
        if required_kwp > max_mppt_kwp_full_bank:
            notes.append(
                f"DC PV capped at {max_mppt_kwp_full_bank:.1f} kWp by the "
                f"{uf5000_modules}-module UF5000 BMS charge limit ({max_bank_charge_a} A)."
            )
    elif coupling == "ac":
        if ac_pv_on_critical_out and required_kwp > max_ac_out1_kw:
            ac_kwp = max_ac_out1_kw
            notes.append(
                f"AC-coupled PV on AC-Out-1 capped at {max_ac_out1_kw:.1f} kW by "
                "Victron's 1:1 inverter-to-PV rule. Put excess PV on AC-In."
            )
        else:
            ac_kwp = required_kwp
        notes.append("Pure AC-coupled PV cannot black-start a completely empty battery during a prolonged outage.")
    else:
        dc_kwp = min(required_kwp * 0.35, max_mppt_kwp_full_bank)
        rem_kwp = max(0.0, required_kwp - dc_kwp)
        if ac_pv_on_critical_out and rem_kwp > max_ac_out1_kw:
            ac_kwp = max_ac_out1_kw
            notes.append(
                f"AC-Out-1 PV capped at {max_ac_out1_kw:.1f} kW (1:1 rule); connect "
                f"remaining {rem_kwp - ac_kwp:.1f} kWp on AC-In (grid side)."
            )
        else:
            ac_kwp = rem_kwp

    mppt_rs_450_100_units = math.ceil((dc_kwp * 1000) / 5760) if dc_kwp > 0 else 0
    mppt_charge_a = round((dc_kwp * 1000) / 51.2)

    if dc_kwp > 0 and inverter_chg_a > 0 and is_grid_tied:
        if (mppt_charge_a + inverter_chg_a) > max_bank_charge_a:
            notes.append(
                "Enable DVCC in Cerbo GX so combined Quattro/MultiPlus + MPPT charge current "
                f"never exceeds {max_bank_charge_a} A."
            )

    return {
        "required_kwp": round(required_kwp, 2),
        "dc_coupled_kwp": round(dc_kwp, 2),
        "ac_coupled_kwp": round(ac_kwp, 2),
        "mppt_rs_450_100_units": mppt_rs_450_100_units,
        "mppt_max_charge_a": mppt_charge_a,
        "max_mppt_kwp_simultaneous_with_grid_chg": round(max_mppt_kwp_simultaneous, 2),
        "notes": notes,
    }


def interactive_pv_wizard(bess_config: dict) -> dict:
    """Interactive CLI prompt wrapper for the Solar PV sizing module."""
    print("\n=== Solar PV Sizing Module ===")
    daily_kwh = ask_float("1. Target daily solar generation (kWh/day)")
    psh = ask_float("2. Site Peak Sun Hours (PSH/day, e.g., 4.7 for Buenos Aires)", min_val=1.5, max_val=8.0)
    coupling_choice = ask_choice(
        "3. Preferred PV coupling architecture:",
        {
            "1": "Hybrid (DC MPPT for battery/black-start + AC-coupled for daytime loads)",
            "2": "100% DC-coupled (Victron SmartSolar MPPTs on 48 V bus)",
            "3": "100% AC-coupled (3-phase grid-tie solar inverters)",
        },
    )
    coupling_map = {"1": "hybrid", "2": "dc", "3": "ac"}
    coupling = coupling_map[coupling_choice]

    on_ac_out1 = False
    if coupling in ("hybrid", "ac"):
        on_ac_out1 = (
            ask_choice(
                "4. Should AC-coupled PV keep running during a grid blackout (wired to AC-Out-1)?",
                {
                    "y": "Yes (enforces Victron 1:1 inverter-to-PV sizing rule)",
                    "n": "No (wired on AC-In; shuts down during grid outages)",
                },
            )
            == "y"
        )

    pv_result = size_solar_pv(
        daily_kwh_target=daily_kwh,
        peak_sun_hours=psh,
        bess_config=bess_config,
        coupling=coupling,
        ac_pv_on_critical_out=on_ac_out1,
    )

    print("\n" + "-" * 68)
    print("SOLAR PV SIZING SUMMARY")
    print("-" * 68)
    print(f"Total Required Array:  {pv_result['required_kwp']} kWp")
    print(f"DC-Coupled PV (MPPT):  {pv_result['dc_coupled_kwp']} kWp ({pv_result['mppt_rs_450_100_units']} × SmartSolar MPPT RS 450/100)")
    print(f"AC-Coupled PV:         {pv_result['ac_coupled_kwp']} kWp")
    for note in pv_result["notes"]:
        print(f"  - [PV NOTE] {note}")
    print("-" * 68)

    return pv_result
