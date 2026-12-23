"""Argentine Commercial/Industrial Tariff & BESS ROI Financial Modeling Module (T2 / T3 / GUM / GUDI)."""

import math


# Default tariff presets for AMBA (Edenor / Edesur) & Argentine industrial users (editable in UI/API)
TARIFF_PRESETS = {
    "T3_BT": {
        "name_en": "T3 Low Voltage (BT >= 50 kW)",
        "name_es": "Tarifa 3 Baja Tensión (T3 BT >= 50 kW)",
        "peak_energy_usd_kwh": 0.145,       # Banda Horaria Pico (18:00 - 23:00)
        "rest_energy_usd_kwh": 0.115,       # Banda Horaria Resto (05:00 - 18:00)
        "valley_energy_usd_kwh": 0.085,     # Banda Horaria Valle (23:00 - 05:00)
        "peak_demand_usd_kw_mo": 12.50,     # Cargo por Capacidad de Suministro en Pico ($/kW-mes)
        "offpeak_demand_usd_kw_mo": 5.20,   # Cargo por Capacidad Fuera de Pico ($/kW-mes)
        "reactive_penalty_pct": 0.12,       # Recargo estimado por cos(phi) < 0.95 sin SVG
        "export_feed_in_usd_kwh": 0.075,    # Inyección Generación Distribuida (Ley 27.424)
    },
    "T3_MT": {
        "name_en": "T3 Medium Voltage (MT 13.2 kV)",
        "name_es": "Tarifa 3 Media Tensión (T3 MT 13.2 kV)",
        "peak_energy_usd_kwh": 0.128,
        "rest_energy_usd_kwh": 0.102,
        "valley_energy_usd_kwh": 0.076,
        "peak_demand_usd_kw_mo": 10.20,
        "offpeak_demand_usd_kw_mo": 4.30,
        "reactive_penalty_pct": 0.12,
        "export_feed_in_usd_kwh": 0.068,
    },
    "T2_MD": {
        "name_en": "T2 Medium Demand (10 - 49 kW)",
        "name_es": "Tarifa 2 Medianas Demandas (10 - 49 kW)",
        "peak_energy_usd_kwh": 0.155,
        "rest_energy_usd_kwh": 0.130,
        "valley_energy_usd_kwh": 0.105,
        "peak_demand_usd_kw_mo": 9.80,
        "offpeak_demand_usd_kw_mo": 9.80,
        "reactive_penalty_pct": 0.10,
        "export_feed_in_usd_kwh": 0.082,
    },
}


def estimate_capex_usd(
    bess_config: dict,
    pv_result: dict | None = None,
    bos_and_install_factor: float = 1.22,
) -> dict:
    """Estimates turnkey CapEx in USD from selected hardware + Balance of System (BoS) & installation."""
    model = bess_config["model"]
    u_total = bess_config["total_units"]
    modules = bess_config["uf5000_modules"]
    svg_kvar = bess_config.get("svg_kvar", 0)
    is_quattro = model.startswith("Quattro")

    unit_kva = int(model.split("/")[1]) // 1000
    # Approximate Argentine street/distributor USD pricing (pre-VAT / IVA 10.5% or 21%)
    inv_unit_prices = {
        (False, 5): 1650,
        (False, 8): 2550,
        (False, 10): 3100,
        (False, 15): 4400,
        (True, 5): 2350,
        (True, 8): 3450,
        (True, 10): 4150,
        (True, 15): 5650,
    }
    inv_cost = u_total * inv_unit_prices.get((is_quattro, unit_kva), 4500)
    bat_cost = modules * 1480  # Pylontech UF5000 (~$289/kWh nominal)
    gx_hub_cost = 420 + (380 if bess_config.get("lv_hub_needed") else 0)
    grid_relay_cost = 950 if (bess_config.get("is_grid_tied") and is_quattro) else 0
    svg_cost = (svg_kvar * 95 + 600) if svg_kvar > 0 else 0

    pv_cost = 0.0
    if pv_result:
        dc_kwp = pv_result.get("dc_coupled_kwp", 0.0)
        ac_kwp = pv_result.get("ac_coupled_kwp", 0.0)
        mppt_units = pv_result.get("mppt_rs_450_100_units", 0)
        pv_cost = (dc_kwp + ac_kwp) * 580 + mppt_units * 1350

    equipment_subtotal = inv_cost + bat_cost + gx_hub_cost + grid_relay_cost + svg_cost + pv_cost
    total_capex = round(equipment_subtotal * bos_and_install_factor, 2)

    return {
        "inverters_usd": round(inv_cost, 2),
        "batteries_usd": round(bat_cost, 2),
        "controls_and_protection_usd": round(gx_hub_cost + grid_relay_cost, 2),
        "svg_usd": round(svg_cost, 2),
        "solar_pv_usd": round(pv_cost, 2),
        "equipment_subtotal_usd": round(equipment_subtotal, 2),
        "bos_and_installation_usd": round(total_capex - equipment_subtotal, 2),
        "total_capex_usd": total_capex,
    }


def evaluate_argentina_bess_roi(
    bess_config: dict,
    pv_result: dict | None = None,
    tariff_code: str = "T3_BT",
    custom_tariff: dict | None = None,
    working_days_per_year: int = 260,
    peak_shaving_kw: float | None = None,
    daily_cycle_dod: float = 0.85,
    round_trip_efficiency: float = 0.90,
    monthly_reactive_bill_base_usd: float = 0.0,
    outage_hours_per_year: float = 24.0,
    value_of_lost_load_usd_kwh: float = 1.50,
    discount_rate_pct: float = 10.0,
    project_years: int = 12,
    battery_degradation_pct_yr: float = 1.8,
    tariff_escalation_pct_yr: float = 3.0,
    capex_override_usd: float | None = None,
) -> dict:
    """Computes annual USD savings, Simple Payback, NPV, and IRR for an Argentine T2/T3 BESS installation."""
    tariff = dict(TARIFF_PRESETS.get(tariff_code, TARIFF_PRESETS["T3_BT"]))
    if custom_tariff:
        tariff.update(custom_tariff)

    capex_breakdown = estimate_capex_usd(bess_config, pv_result)
    capex_usd = capex_override_usd if (capex_override_usd and capex_override_usd > 0) else capex_breakdown["total_capex_usd"]

    sys_kw = bess_config["system_kw"]
    usable_kwh = bess_config["usable_kwh"]
    svg_kvar = bess_config.get("svg_kvar", 0)

    # 1. Peak Demand Shaving Savings (Horario Pico 18:00 - 23:00 = 5 hours)
    # Effective peak shave is bounded by inverter kW and usable energy over the 5-hour peak window
    max_5h_shave_kw = (usable_kwh * daily_cycle_dod) / 5.0
    effective_peak_shave_kw = min(sys_kw, max_5h_shave_kw) if peak_shaving_kw is None else min(peak_shaving_kw, sys_kw)
    annual_demand_savings_usd = effective_peak_shave_kw * tariff["peak_demand_usd_kw_mo"] * 12.0

    # 2. Time-of-Use Tariff Arbitrage (Charge in Valle 23:00-05:00 -> Discharge in Pico 18:00-23:00)
    discharged_kwh_day = usable_kwh * daily_cycle_dod
    charged_kwh_day = discharged_kwh_day / round_trip_efficiency
    daily_arbitrage_usd = max(
        0.0,
        (discharged_kwh_day * tariff["peak_energy_usd_kwh"]) - (charged_kwh_day * tariff["valley_energy_usd_kwh"]),
    )
    annual_arbitrage_savings_usd = daily_arbitrage_usd * working_days_per_year

    # 3. Solar PV Self-Consumption & Distributed Generation Export (Ley 27.424)
    annual_pv_savings_usd = 0.0
    if pv_result:
        total_kwp = pv_result.get("dc_coupled_kwp", 0.0) + pv_result.get("ac_coupled_kwp", 0.0)
        annual_pv_kwh = total_kwp * 4.7 * 365.0 * 0.80
        # 75% self-consumed during Resto/Pico hours, 25% exported at Ley 27.424 tariff
        self_consumed_kwh = annual_pv_kwh * 0.75
        exported_kwh = annual_pv_kwh * 0.25
        annual_pv_savings_usd = (
            self_consumed_kwh * tariff["rest_energy_usd_kwh"]
            + exported_kwh * tariff["export_feed_in_usd_kwh"]
        )

    # 4. Reactive Power Penalty Avoidance (SVG keeping cos(phi) >= 0.95)
    annual_reactive_savings_usd = 0.0
    if svg_kvar > 0 and monthly_reactive_bill_base_usd > 0:
        annual_reactive_savings_usd = monthly_reactive_bill_base_usd * tariff["reactive_penalty_pct"] * 12.0

    # 5. Outage / Backup Resilience Value (VoLL)
    avg_critical_load_kw = sys_kw * 0.50
    annual_resilience_savings_usd = avg_critical_load_kw * outage_hours_per_year * value_of_lost_load_usd_kwh

    year1_gross_savings_usd = (
        annual_demand_savings_usd
        + annual_arbitrage_savings_usd
        + annual_pv_savings_usd
        + annual_reactive_savings_usd
        + annual_resilience_savings_usd
    )
    annual_om_usd = capex_usd * 0.01  # 1% annual O&M reserve
    year1_net_cashflow_usd = year1_gross_savings_usd - annual_om_usd

    simple_payback_years = round(capex_usd / year1_net_cashflow_usd, 1) if year1_net_cashflow_usd > 0 else float("inf")

    # 6. Multi-Year Cash Flow, NPV & IRR
    r = discount_rate_pct / 100.0
    deg = battery_degradation_pct_yr / 100.0
    esc = tariff_escalation_pct_yr / 100.0

    cash_flows = [-capex_usd]
    yearly_schedule = []
    cumulative = -capex_usd

    for yr in range(1, project_years + 1):
        soh_factor = max(0.70, (1.0 - deg) ** (yr - 1))
        tariff_factor = (1.0 + esc) ** (yr - 1)
        bess_part = (annual_demand_savings_usd + annual_arbitrage_savings_usd) * soh_factor * tariff_factor
        other_part = (annual_pv_savings_usd + annual_reactive_savings_usd + annual_resilience_savings_usd) * tariff_factor
        net_cf = (bess_part + other_part) - (annual_om_usd * tariff_factor)
        cumulative += net_cf
        cash_flows.append(net_cf)
        yearly_schedule.append(
            {
                "year": yr,
                "soh_pct": round(soh_factor * 100, 1),
                "net_cashflow_usd": round(net_cf, 2),
                "cumulative_cashflow_usd": round(cumulative, 2),
            }
        )

    npv_usd = round(sum(cf / ((1.0 + r) ** idx) for idx, cf in enumerate(cash_flows)), 2)

    # Bisection solver for IRR
    irr_pct = None
    if sum(cash_flows[1:]) > capex_usd:
        low, high = -0.50, 2.00
        for _ in range(80):
            mid = (low + high) / 2.0
            npv_mid = sum(cf / ((1.0 + mid) ** idx) for idx, cf in enumerate(cash_flows))
            if npv_mid > 0:
                low = mid
            else:
                high = mid
        irr_pct = round(((low + high) / 2.0) * 100, 1)

    return {
        "tariff_code": tariff_code,
        "tariff_name_en": tariff["name_en"],
        "tariff_name_es": tariff["name_es"],
        "capex_breakdown": capex_breakdown,
        "total_capex_usd": round(capex_usd, 2),
        "effective_peak_shave_kw": round(effective_peak_shave_kw, 1),
        "year1_savings_breakdown_usd": {
            "peak_demand_shaving": round(annual_demand_savings_usd, 2),
            "tou_tariff_arbitrage": round(annual_arbitrage_savings_usd, 2),
            "solar_pv_self_consumption_export": round(annual_pv_savings_usd, 2),
            "reactive_penalty_avoidance": round(annual_reactive_savings_usd, 2),
            "outage_resilience_voll": round(annual_resilience_savings_usd, 2),
            "annual_om_cost": round(-annual_om_usd, 2),
        },
        "year1_net_savings_usd": round(year1_net_cashflow_usd, 2),
        "simple_payback_years": simple_payback_years,
        "npv_usd": npv_usd,
        "irr_pct": irr_pct,
        "project_years": project_years,
        "discount_rate_pct": discount_rate_pct,
        "yearly_schedule": yearly_schedule,
    }
