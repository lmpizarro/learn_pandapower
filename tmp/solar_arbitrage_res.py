import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pandapower as pp
from pandapower.control import ConstControl
from pandapower.control.basic_controller import Controller
from pandapower.timeseries import DFData, OutputWriter, run_timeseries


# 1. Build the 5-Bus Network (MV: 13.2 kV | PV+BESS: 0.4 kV | LV Load: 0.4 kV L-L / 0.231 kV L-N)
def build_pv_bess_network(include_bess=True, max_e_mwh=0.55):
    net = pp.create_empty_network()

    n1 = pp.create_bus(net, vn_kv=13.2, name="Bus n1 (13.2 kV)")
    n_pv = pp.create_bus(net, vn_kv=13.2, name="Bus n_pv (13.2 kV)")
    n_pv_inv = pp.create_bus(net, vn_kv=0.4, name="Bus n_pv_inv (0.4 kV)")
    n2 = pp.create_bus(net, vn_kv=13.2, name="Bus n2 (13.2 kV)")
    n3 = pp.create_bus(net, vn_kv=0.4, name="Bus n3 (0.4/0.231 kV)")

    pp.create_ext_grid(net, bus=n1, vm_pu=1.01, name="External Grid")

    pp.create_line(
        net, n1, n_pv, length_km=0.6, std_type="NAYY 4x50 SE", name="Line 1a (13.2 kV)"
    )
    pp.create_line(
        net, n_pv, n2, length_km=0.6, std_type="NAYY 4x50 SE", name="Line 1b (13.2 kV)"
    )

    # Step-Up Transformer (0.4 kV <-> 13.2 kV, 0.5 MVA, Dyn11)
    pp.create_transformer_from_parameters(
        net,
        hv_bus=n_pv,
        lv_bus=n_pv_inv,
        sn_mva=0.5,
        vn_hv_kv=13.2,
        vn_lv_kv=0.4,
        vk_percent=4.5,
        vkr_percent=1.2,
        pfe_kw=1.1,
        i0_percent=0.3,
        vector_group="Dyn11",
        shift_degree=330,
        name="Trafo PV 0.4/13.2 kV",
    )

    # Solar PV (0.4 MW) & AC-Coupled BESS (0.25 MW / max_e_mwh) at 0.4 kV
    pp.create_sgen(net, bus=n_pv_inv, p_mw=0.0, q_mvar=0.0, type="PV", name="Solar PV")
    if include_bess:
        pp.create_storage(
            net,
            bus=n_pv_inv,
            p_mw=0.0,
            max_e_mwh=max_e_mwh,
            soc_percent=15.0,
            max_p_mw=0.25,
            min_p_mw=-0.25,
            name=f"BESS 0.25MW/{max_e_mwh:.3f}MWh",
        )

    # Load Step-Down Transformer (13.2 kV -> 0.4 kV, 0.63 MVA, Dyn5)
    pp.create_transformer_from_parameters(
        net,
        hv_bus=n2,
        lv_bus=n3,
        sn_mva=0.63,
        vn_hv_kv=13.2,
        vn_lv_kv=0.4,
        vk_percent=4.0,
        vkr_percent=1.1,
        pfe_kw=1.3,
        i0_percent=0.25,
        vector_group="Dyn5",
        shift_degree=150,
        name="Trafo Load 13.2/0.4 kV",
    )

    pp.create_load(net, bus=n3, p_mw=0.35, q_mvar=0.12, name="LV Load")
    return net


# 2. Load-Following Peak-Shaving + TOU Controller
class LoadFollowingTOUBESSController(Controller):
    def __init__(
        self,
        net,
        storage_idx,
        sgen_idx,
        load_idx,
        dt_hours=0.25,
        offpeak_start_h=1.0,
        offpeak_end_h=5.0,
        p_grid_charge_mw=0.10,
        soc_morning_target=50.0,
        p_solar_target_mw=0.18,
        peak_start_h=18.0,
        peak_end_h=23.0,
        p_target_grid_mw=0.48,
        p_peak_discharge_max_mw=0.25,
        soc_min=10.0,
        soc_max=90.0,
        eta=0.95,
        **kwargs,
    ):
        super().__init__(net, **kwargs)
        self.storage_idx = storage_idx
        self.sgen_idx = sgen_idx
        self.load_idx = load_idx
        self.dt_hours = dt_hours
        self.offpeak_start_h = offpeak_start_h
        self.offpeak_end_h = offpeak_end_h
        self.p_grid_charge_mw = p_grid_charge_mw
        self.soc_morning_target = soc_morning_target
        self.p_solar_target_mw = p_solar_target_mw
        self.peak_start_h = peak_start_h
        self.peak_end_h = peak_end_h
        self.p_target_grid_mw = p_target_grid_mw
        self.p_peak_discharge_max_mw = p_peak_discharge_max_mw
        self.soc_min = soc_min
        self.soc_max = soc_max
        self.eta = eta
        self.current_hour = 0.0
        self.applied = False

    def time_step(self, net, time):
        self.current_hour = time * self.dt_hours
        self.applied = False

    def is_converged(self, net):
        return self.applied

    def control_step(self, net):
        p_pv = net.sgen.at[self.sgen_idx, "p_mw"]
        p_load = net.load.at[self.load_idx, "p_mw"]
        soc = net.storage.at[self.storage_idx, "soc_percent"]
        max_e = net.storage.at[self.storage_idx, "max_e_mwh"]
        p_max = net.storage.at[self.storage_idx, "max_p_mw"]
        p_min = net.storage.at[self.storage_idx, "min_p_mw"]

        # Mode 1: Overnight Off-Peak Grid Charge (01:00 - 05:00) up to 50% SoC
        if self.offpeak_start_h <= self.current_hour < self.offpeak_end_h:
            if soc < self.soc_morning_target:
                e_needed = ((self.soc_morning_target - soc) / 100.0) * max_e
                p_desired = min(
                    self.p_grid_charge_mw, e_needed / (self.dt_hours * self.eta)
                )
            else:
                p_desired = 0.0

        # Mode 2: Load-Following Peak Shaving (18:00 - 23:00)
        elif self.peak_start_h <= self.current_hour < self.peak_end_h:
            p_shave_needed = max(0.0, (p_load - p_pv) - self.p_target_grid_mw)
            p_desired = -min(self.p_peak_discharge_max_mw, p_shave_needed)

        # Mode 3: Daytime Solar Smoothing (06:30 - 18:00)
        elif p_pv > 0.02 and self.current_hour < self.peak_start_h:
            p_desired = p_pv - self.p_solar_target_mw

        # Mode 4: Standby / Hold SoC
        else:
            p_desired = 0.0

        p_bess = np.clip(p_desired, p_min, p_max)

        if p_bess > 0:
            max_charge = (
                ((self.soc_max - soc) / 100.0) * max_e / (self.dt_hours * self.eta)
            )
            p_bess = min(p_bess, max(0.0, max_charge))
            delta_e = p_bess * self.dt_hours * self.eta
        elif p_bess < 0:
            max_discharge = (
                ((soc - self.soc_min) / 100.0) * max_e * self.eta / self.dt_hours
            )
            p_bess = max(p_bess, -max(0.0, max_discharge))
            delta_e = (p_bess * self.dt_hours) / self.eta
        else:
            delta_e = 0.0

        net.storage.at[self.storage_idx, "p_mw"] = p_bess
        net.storage.at[self.storage_idx, "soc_percent"] = (
            soc + (delta_e / max_e) * 100.0
        )
        self.applied = True


# 3. Generate Identical 24-Hour Solar, Load, and Tariff Profiles
np.random.seed(42)
n_steps = 96
dt_hours = 0.25
t_hours = np.arange(n_steps) * dt_hours

clear_sky = 0.40 * np.exp(-0.5 * ((t_hours - 13.0) / 2.3) ** 2)
clear_sky[(t_hours < 6.5) | (t_hours > 19.5)] = 0.0
clouds = np.where(clear_sky > 0.02, np.random.uniform(0.65, 1.05, size=n_steps), 1.0)
pv_profile = np.clip(clear_sky * clouds, 0.0, 0.40)

load_p_mw = (
    0.25
    + 0.17 * np.exp(-0.5 * ((t_hours - 12.5) / 3.5) ** 2)
    + 0.33 * np.exp(-0.5 * ((t_hours - 20.2) / 1.8) ** 2)
)
load_q_mvar = load_p_mw * (0.20 / 0.60)

tariff_usd_mwh = np.where(
    (t_hours >= 18.0) & (t_hours < 23.0),
    145.0,
    np.where((t_hours >= 23.0) | (t_hours < 5.0), 55.0, 85.0),
)

ds_profiles = DFData(
    pd.DataFrame(
        {"pv_p_mw": pv_profile, "load_p_mw": load_p_mw, "load_q_mvar": load_q_mvar}
    )
)


# 4. Run Simulation Helper Across SOH States
def run_scenario(include_bess=True, soh_pct=100.0):
    effective_mwh = 0.55 * (soh_pct / 100.0)
    net = build_pv_bess_network(include_bess=include_bess, max_e_mwh=effective_mwh)

    ConstControl(net, "sgen", "p_mw", [0], data_source=ds_profiles, profile_name=["pv_p_mw"], order=0)
    ConstControl(net, "load", "p_mw", [0], data_source=ds_profiles, profile_name=["load_p_mw"], order=0)
    ConstControl(net, "load", "q_mvar", [0], data_source=ds_profiles, profile_name=["load_q_mvar"], order=0)

    if include_bess:
        LoadFollowingTOUBESSController(
            net,
            storage_idx=0,
            sgen_idx=0,
            load_idx=0,
            dt_hours=dt_hours,
            p_target_grid_mw=0.48,  # Targets ~0.490 MW at 13.2 kV slack after losses
            order=1,
        )

    ow = OutputWriter(net, time_steps=range(n_steps), output_path=None)
    ow.log_variable("res_ext_grid", "p_mw")
    if include_bess:
        ow.log_variable("res_storage", "p_mw")
        ow.log_variable("storage", "soc_percent")

    run_timeseries(net, time_steps=range(n_steps))
    return ow


ow_base = run_scenario(include_bess=False)
ow_yr1 = run_scenario(include_bess=True, soh_pct=100.0)   # 0.550 MWh
ow_yr10 = run_scenario(include_bess=True, soh_pct=85.0)   # 0.4675 MWh

# 5. Extract Metrics & Verify Peak Shaving Retention
pico_mask = (t_hours >= 18.0) & (t_hours < 23.0)

def summarize_case(ow, label):
    grid_mw = ow.output["res_ext_grid.p_mw"][0]
    import_mwh = grid_mw.clip(lower=0) * dt_hours
    daily_cost = float((import_mwh * tariff_usd_mwh).sum())
    peak_kw = float(grid_mw[pico_mask].max()) * 1000.0
    min_soc = float(ow.output["storage.soc_percent"][0][pico_mask].min()) if "storage.soc_percent" in ow.output else np.nan
    max_soc = float(ow.output["storage.soc_percent"][0].max()) if "storage.soc_percent" in ow.output else np.nan
    return {
        "Scenario": label,
        "Peak_Grid_kW": peak_kw,
        "Daily_Energy_Cost_USD": daily_cost,
        "Max_SoC_%": max_soc,
        "Min_Evening_SoC_%": min_soc,
    }

base_stats = summarize_case(ow_base, "Baseline (PV Only)")
yr1_stats = summarize_case(ow_yr1, "Year 1 (0.550 MWh / 100% SOH)")
yr10_stats = summarize_case(ow_yr10, "Year 10 (0.468 MWh / 85% SOH)")

comp_df = pd.DataFrame([base_stats, yr1_stats, yr10_stats])
comp_df["Peak_Shaved_kW"] = base_stats["Peak_Grid_kW"] - comp_df["Peak_Grid_kW"]
comp_df["Annual_Energy_Sav_USD"] = (base_stats["Daily_Energy_Cost_USD"] - comp_df["Daily_Energy_Cost_USD"]) * 365.0
comp_df["Annual_Demand_Sav_USD"] = comp_df["Peak_Shaved_kW"] * 15.0 * 12.0
comp_df["Total_Gross_Sav_USD"] = comp_df["Annual_Energy_Sav_USD"] + comp_df["Annual_Demand_Sav_USD"]

print("\n=== 0.25 MW / 0.55 MWh SOH DEGRADATION VERIFICATION ===")
print(comp_df.round(2).to_string(index=False))

fig, (ax1, ax2) = plt.subplots(
    2, 1, figsize=(11, 7.2), sharex=True, height_ratios=(2, 1)
)

ax1.axvspan(
    18.0,
    23.0,
    color="#fef08a",
    alpha=0.45,
    label="Pico Tariff Window (18:00–23:00)",
)
ax1.plot(
    t_hours,
    ow_base.output["res_ext_grid.p_mw"][0],
    label="Baseline Grid Import (No BESS)",
    color="#ef4444",
    linestyle="--",
    linewidth=1.8,
)
ax1.plot(
    t_hours,
    ow_yr1.output["res_ext_grid.p_mw"][0],
    label="Year 1 Grid Import (100% SOH = 0.55 MWh)",
    color="#10b981",
    linewidth=2.3,
)
ax1.plot(
    t_hours,
    ow_yr10.output["res_ext_grid.p_mw"][0],
    label="Year 10 Grid Import (85% SOH = 0.468 MWh)",
    color="#2563eb",
    linestyle="-.",
    linewidth=2.0,
)
ax1.set_ylabel("External Grid Import (MW)")
ax1.set_title(
    "0.25 MW / 0.55 MWh BESS Peak-Shaving Verification: Year 1 vs. Year 10 (85% SOH)",
    fontweight="bold",
)
ax1.legend(loc="upper left", fontsize=8.8)
ax1.grid(True, linestyle="--", alpha=0.4)

ax2.plot(
    t_hours,
    ow_yr1.output["storage.soc_percent"][0],
    label="Year 1 SoC (100% SOH)",
    color="#10b981",
    linewidth=2.2,
)
ax2.plot(
    t_hours,
    ow_yr10.output["storage.soc_percent"][0],
    label="Year 10 SoC (85% SOH)",
    color="#2563eb",
    linestyle="-.",
    linewidth=2.0,
)
ax2.axhline(
    90,
    color="#ef4444",
    linestyle="--",
    linewidth=1.1,
    label="SoC Limits (10%–90%)",
)
ax2.axhline(10, color="#ef4444", linestyle="--", linewidth=1.1)
ax2.set_xlabel("Time (Hours)")
ax2.set_ylabel("State of Charge (%)")
ax2.set_ylim(0, 100)
ax2.set_xticks(range(0, 25, 2))
ax2.legend(loc="upper left", fontsize=8.8)
ax2.grid(True, linestyle="--", alpha=0.4)

plt.tight_layout()
plt.show()

