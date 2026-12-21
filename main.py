import numpy as np
import pandas as pd
import pandapower as pp
import pandapower.shortcircuit as sc
from pandapower.timeseries import DFData, OutputWriter, run_timeseries

import defs as defs
import graphics as grph
import controller as cntrlr
import net as nt

def summarize_case(ow, label, tariff_usd_mwh, dt_hours, pico_mask):
    grid_mw = ow.output["res_ext_grid.p_mw"][0]
    import_mwh = grid_mw.clip(lower=0) * dt_hours
    daily_cost = float((import_mwh * tariff_usd_mwh).sum())
    peak_kw = float(grid_mw[pico_mask].max()) * 1000.0
    min_soc = (
        float(ow.output["storage.soc_percent"][0][pico_mask].min())
        if "storage.soc_percent" in ow.output
        else np.nan
    )
    max_soc = (
        float(ow.output["storage.soc_percent"][0].max())
        if "storage.soc_percent" in ow.output
        else np.nan
    )
    return {
        "Scenario": label,
        "Peak_Grid_kW": peak_kw,
        "Daily_Energy_Cost_USD": daily_cost,
        "Max_SoC_%": max_soc,
        "Min_Evening_SoC_%": min_soc,
    }

def create_pv_profile(t_hours, n_steps):
    clear_sky = defs.POWER_INVERTER * np.exp(-0.5 * ((t_hours - 13.0) / 2.3) ** 2)
    clear_sky[(t_hours < 6.5) | (t_hours > 19.5)] = 0.0
    clouds = np.where(
        clear_sky > 0.02, np.random.uniform(0.65, 1.05, size=n_steps), 1.0
    )
    pv_profile = np.clip(clear_sky * clouds, 0.0, defs.POWER_INVERTER)

    return pv_profile

def create_ds_profile(t_hours, pv_profile):
    load_p_mw = (
        0.25
        + 0.17 * np.exp(-0.5 * ((t_hours - 12.5) / 3.5) ** 2)
        + 0.33 * np.exp(-0.5 * ((t_hours - 20.2) / 1.8) ** 2)
    )
    load_q_mvar = load_p_mw * (0.20 / 0.60)

    ds_profiles = DFData(
        pd.DataFrame(
            {"pv_p_mw": pv_profile, "load_p_mw": load_p_mw, "load_q_mvar": load_q_mvar}
        )
    )

    return ds_profiles

def run_sc_single_line_to_ground(net):

    # Run IEC 60909 Single-Line-to-Ground (1ph) Short-Circuit Calculation
    sc.calc_sc(net, fault="1ph", case="max", ip=True, ith=True)
    res_1ph = net.res_bus_sc[["ikss_ka", "ip_ka", "ith_ka"]].copy()
    res_1ph.insert(0, "Bus", net.bus["name"])
    res_1ph.insert(1, "Vn_kV", net.bus["vn_kv"])

    # Run Three-Phase (3ph) Short-Circuit Calculation for comparison
    sc.calc_sc(net, fault="3ph", case="max", ip=True, ith=True)
    res_1ph["ikss_3ph_ka"] = net.res_bus_sc["ikss_ka"]

    print("=== IEC 60909 SHORT-CIRCUIT RESULTS (1ph SLG vs. 3ph) ===")
    print(res_1ph.round(3).to_string(index=False))

def info_scenario(title, include_bess, soh_pct, effective_mwh):
    print(f"{title} bess: {include_bess}, soh {soh_pct:.2}, mwh {effective_mwh:.2}")

def main():
    """
    solar arbitrage
    """
    # 3. Generate Identical 24-Hour Solar, Load, and Tariff Profiles
    np.random.seed(42)
    n_steps = 96
    dt_hours = 0.25 # quarter hour
    t_hours = np.arange(n_steps) * dt_hours

    pv_profile = create_pv_profile(t_hours, n_steps)
    ds_profiles = create_ds_profile(t_hours, pv_profile)

    include_bess = False
    soh_pct = 100.0
    effective_mwh = 0.75 * (soh_pct / 100.0)
    info_scenario("base", include_bess, soh_pct, effective_mwh)
    input()
    net = nt.build_pv_bess_network(include_bess=include_bess, max_e_mwh=effective_mwh)
    ow_base = cntrlr.run_scenario(
        net,
        ds_profiles=ds_profiles,
        include_bess=include_bess,
        dt_hours=dt_hours,
        n_steps=n_steps,
    )

    include_bess = True
    soh_pct = 100.0
    effective_mwh = 0.75 * (soh_pct / 100.0)
    info_scenario("yr1", include_bess, soh_pct, effective_mwh)
    input()

    net = nt.build_pv_bess_network(include_bess=include_bess, max_e_mwh=effective_mwh)
    ow_yr1 = cntrlr.run_scenario(
        net,
        ds_profiles=ds_profiles,
        include_bess=include_bess,
        dt_hours=dt_hours,
        n_steps=n_steps,
    )  # 0.750 MWh

    include_bess = True
    soh_pct = 85.0
    effective_mwh = 0.75 * (soh_pct / 100.0)
    info_scenario("yr10", include_bess, soh_pct, effective_mwh)
    input()
    net = nt.build_pv_bess_network(include_bess=include_bess, max_e_mwh=effective_mwh)
    ow_yr10 = cntrlr.run_scenario(
        net,
        ds_profiles=ds_profiles,
        include_bess=include_bess,
        dt_hours=dt_hours,
        n_steps=n_steps,
    )  # 0.6375 MWh

    # 5. Extract Metrics & Verify Peak Shaving Retention
    pico_mask = (t_hours >= 18.0) & (t_hours < 23.0)
    tariff_usd_mwh = np.where(
        (t_hours >= 18.0) & (t_hours < 23.0),
        145.0,
        np.where((t_hours >= 23.0) | (t_hours < 5.0), 55.0, 85.0),
    )

    base_stats = summarize_case(
        ow_base, "Baseline (PV Only)", tariff_usd_mwh, dt_hours, pico_mask
    )
    yr1_stats = summarize_case(
        ow_yr1, "Year 1 (0.750 MWh / 100% SOH)", tariff_usd_mwh, dt_hours, pico_mask
    )
    yr10_stats = summarize_case(
        ow_yr10, "Year 10 (0.638 MWh / 85% SOH)", tariff_usd_mwh, dt_hours, pico_mask
    )

    comp_df = pd.DataFrame([base_stats, yr1_stats, yr10_stats])
    comp_df["Peak_Shaved_kW"] = base_stats["Peak_Grid_kW"] - comp_df["Peak_Grid_kW"]
    comp_df["Annual_Energy_Sav_USD"] = (
        base_stats["Daily_Energy_Cost_USD"] - comp_df["Daily_Energy_Cost_USD"]
    ) * 365.0
    comp_df["Annual_Demand_Sav_USD"] = comp_df["Peak_Shaved_kW"] * 15.0 * 12.0
    comp_df["Total_Gross_Sav_USD"] = (
        comp_df["Annual_Energy_Sav_USD"] + comp_df["Annual_Demand_Sav_USD"]
    )

    print("\n=== 0.25 MW / 0.75 MWh SOH DEGRADATION VERIFICATION ===")

    print(comp_df.round(2).to_string(index=False))

    grph.plots_pyplot(ow_base=ow_base, ow_yr1=ow_yr1, ow_yr10=ow_yr10, t_hours=t_hours)
    grph.plot_voltage_support(ow_base=ow_base, ow_yr1=ow_yr1, t_hours=t_hours)
    net = nt.build_sc_network()
    run_sc_single_line_to_ground(net)

if __name__ == "__main__":
    main()
