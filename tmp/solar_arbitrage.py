import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pandapower as pp
from pandapower.control import ConstControl
from pandapower.control.basic_controller import Controller
from pandapower.timeseries import DFData, OutputWriter, run_timeseries


# 1. Build the 5-Bus Network (MV: 13.2 kV | PV+BESS: 0.4 kV | LV Load: 0.4 kV L-L / 0.231 kV L-N)
def build_pv_bess_network(include_bess=True):
    net = pp.create_empty_network()

    n1 = pp.create_bus(net, vn_kv=13.2, name="Bus n1 (13.2 kV)")
    n_pv = pp.create_bus(net, vn_kv=13.2, name="Bus n_pv (13.2 kV)")
    n_pv_inv = pp.create_bus(net, vn_kv=0.4, name="Bus n_pv_inv (0.4 kV)")
    n2 = pp.create_bus(net, vn_kv=13.2, name="Bus n2 (13.2 kV)")
    n3 = pp.create_bus(net, vn_kv=0.4, name="Bus n3 (0.4/0.231 kV)")

    pp.create_ext_grid(net, bus=n1, vm_pu=1.01, name="External Grid")

    pp.create_line(
        net,
        n1,
        n_pv,
        length_km=0.6,
        std_type="NAYY 4x50 SE",
        name="Line 1a (13.2 kV)",
    )
    pp.create_line(
        net,
        n_pv,
        n2,
        length_km=0.6,
        std_type="NAYY 4x50 SE",
        name="Line 1b (13.2 kV)",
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

    # Solar PV (0.4 MW) & Optional AC-Coupled BESS (0.25 MW / 1.2 MWh) at 0.4 kV
    pp.create_sgen(net, bus=n_pv_inv, p_mw=0.0, q_mvar=0.0, type="PV", name="Solar PV")
    if include_bess:
        pp.create_storage(
            net,
            bus=n_pv_inv,
            p_mw=0.0,
            max_e_mwh=1.2,
            soc_percent=15.0,
            max_p_mw=0.25,
            min_p_mw=-0.25,
            name="BESS 0.25MW/1.2MWh",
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

    # Dynamic Load at Bus n3 (0.4 kV)
    pp.create_load(net, bus=n3, p_mw=0.35, q_mvar=0.12, name="LV Load")
    return net


# 2. 4-Mode AC-Coupled TOU + Overnight Grid-Charging Controller
class ACCoupledTOUBESSController(Controller):

    def __init__(
        self,
        net,
        storage_idx,
        sgen_idx,
        dt_hours=0.25,
        offpeak_start_h=1.0,
        offpeak_end_h=5.0,
        p_grid_charge_mw=0.12,
        soc_morning_target=45.0,
        p_solar_target_mw=0.18,
        peak_start_h=18.0,
        peak_end_h=23.0,
        p_peak_discharge_mw=0.22,
        soc_min=10.0,
        soc_max=90.0,
        eta=0.95,
        **kwargs,
    ):
        super().__init__(net, **kwargs)
        self.storage_idx = storage_idx
        self.sgen_idx = sgen_idx
        self.dt_hours = dt_hours
        self.offpeak_start_h = offpeak_start_h
        self.offpeak_end_h = offpeak_end_h
        self.p_grid_charge_mw = p_grid_charge_mw
        self.soc_morning_target = soc_morning_target
        self.p_solar_target_mw = p_solar_target_mw
        self.peak_start_h = peak_start_h
        self.peak_end_h = peak_end_h
        self.p_peak_discharge_mw = p_peak_discharge_mw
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
        soc = net.storage.at[self.storage_idx, "soc_percent"]
        max_e = net.storage.at[self.storage_idx, "max_e_mwh"]
        p_max = net.storage.at[self.storage_idx, "max_p_mw"]
        p_min = net.storage.at[self.storage_idx, "min_p_mw"]

        # Mode 1: Overnight Off-Peak Grid Charge (01:00 - 05:00) up to 45% SoC
        if self.offpeak_start_h <= self.current_hour < self.offpeak_end_h:
            if soc < self.soc_morning_target:
                e_needed = ((self.soc_morning_target - soc) / 100.0) * max_e
                p_desired = min(
                    self.p_grid_charge_mw, e_needed / (self.dt_hours * self.eta)
                )
            else:
                p_desired = 0.0
        # Mode 2: Evening Peak Window (18:00 - 23:00) -> Discharge stored energy
        elif self.peak_start_h <= self.current_hour < self.peak_end_h:
            p_load_est = net.load.at[0, "p_mw"]
            p_target_grid_mw = 0.44  # Shaves ~0.16 MW off the 0.606 MW peak all 5 hours
            p_shave_needed = max(0.0, (p_load_est - p_pv) - p_target_grid_mw)
            p_desired = -min(self.p_peak_discharge_mw, p_shave_needed)
        # Mode 3: Daytime Solar Smoothing (06:30 - 18:00)
        elif p_pv > 0.02 and self.current_hour < self.peak_start_h:
            p_desired = p_pv - self.p_solar_target_mw
        # Mode 4: Hold SoC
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


# 3. Generate 24-Hour Solar, Load, and Argentine TOU Tariff Profiles (96 x 15-min)
np.random.seed(42)
n_steps = 96
dt_hours = 0.25
t_hours = np.arange(n_steps) * dt_hours

# Solar PV profile (0.40 MW peak)
clear_sky = 0.40 * np.exp(-0.5 * ((t_hours - 13.0) / 2.3) ** 2)
clear_sky[(t_hours < 6.5) | (t_hours > 19.5)] = 0.0
clouds = np.where(clear_sky > 0.02, np.random.uniform(0.65, 1.05, size=n_steps), 1.0)
pv_profile = np.clip(clear_sky * clouds, 0.0, 0.40)

# Bus n3 Load profile: ~0.25 MW overnight base, ~0.42 MW daytime, ~0.60 MW evening peak (18:00-23:00)
load_p_mw = (
    0.25
    + 0.17 * np.exp(-0.5 * ((t_hours - 12.5) / 3.5) ** 2)
    + 0.33 * np.exp(-0.5 * ((t_hours - 20.2) / 1.8) ** 2)
)
load_q_mvar = load_p_mw * (0.20 / 0.60)  # Constant ~0.95 lagging power factor

# Argentine Large-User TOU Energy Tariff (USD/MWh equivalent: Valle, Resto, Pico)
# Valle (23:00-05:00): $55/MWh | Resto (05:00-18:00): $85/MWh | Pico (18:00-23:00): $145/MWh
tariff_usd_mwh = np.where(
    (t_hours >= 18.0) & (t_hours < 23.0),
    145.0,
    np.where((t_hours >= 23.0) | (t_hours < 5.0), 55.0, 85.0),
)

ds_profiles = DFData(
    pd.DataFrame(
        {
            "pv_p_mw": pv_profile,
            "load_p_mw": load_p_mw,
            "load_q_mvar": load_q_mvar,
        }
    )
)


# 4. Helper to Run Either Case (Baseline vs. Hybrid)
def run_case(include_bess):
    net = build_pv_bess_network(include_bess=include_bess)
    ConstControl(
        net,
        "sgen",
        "p_mw",
        [0],
        data_source=ds_profiles,
        profile_name=["pv_p_mw"],
        order=0,
    )
    ConstControl(
        net,
        "load",
        "p_mw",
        [0],
        data_source=ds_profiles,
        profile_name=["load_p_mw"],
        order=0,
    )
    ConstControl(
        net,
        "load",
        "q_mvar",
        [0],
        data_source=ds_profiles,
        profile_name=["load_q_mvar"],
        order=0,
    )

    if include_bess:
        ACCoupledTOUBESSController(
            net,
            storage_idx=0,
            sgen_idx=0,
            dt_hours=dt_hours,
            offpeak_start_h=1.0,
            offpeak_end_h=5.0,
            p_grid_charge_mw=0.12,
            soc_morning_target=45.0,
            p_solar_target_mw=0.18,
            peak_start_h=18.0,
            peak_end_h=23.0,
            p_peak_discharge_mw=0.22,
            order=1,
        )

    ow = OutputWriter(net, time_steps=range(n_steps), output_path=None)
    ow.log_variable("res_ext_grid", "p_mw")
    ow.log_variable("res_load", "p_mw")
    ow.log_variable("res_sgen", "p_mw")
    ow.log_variable("res_bus", "vm_pu")
    if include_bess:
        ow.log_variable("res_storage", "p_mw")
        ow.log_variable("storage", "soc_percent")

    run_timeseries(net, time_steps=range(n_steps))
    return ow


ow_base = run_case(include_bess=False)
ow_bess = run_case(include_bess=True)

# 5. Calculate Daily Energy Costs & Tariff Arbitrage Savings
df = pd.DataFrame(
    {
        "Hour": t_hours,
        "Tariff_USD_MWh": tariff_usd_mwh,
        "Load_MW": ow_bess.output["res_load.p_mw"][0],
        "PV_MW": ow_bess.output["res_sgen.p_mw"][0],
        "Grid_Base_MW": ow_base.output["res_ext_grid.p_mw"][0],
        "Grid_BESS_MW": ow_bess.output["res_ext_grid.p_mw"][0],
        "BESS_MW": ow_bess.output["res_storage.p_mw"][0],
        "BESS_SoC_%": ow_bess.output["storage.soc_percent"][0],
        "Bus_n3_Base_pu": ow_base.output["res_bus.vm_pu"][4],
        "Bus_n3_BESS_pu": ow_bess.output["res_bus.vm_pu"][4],
    }
)

# Energy imported from external grid per 15-min interval (MWh)
df["Import_Base_MWh"] = df["Grid_Base_MW"].clip(lower=0) * dt_hours
df["Import_BESS_MWh"] = df["Grid_BESS_MW"].clip(lower=0) * dt_hours

# Cost per interval (USD)
df["Cost_Base_USD"] = df["Import_Base_MWh"] * df["Tariff_USD_MWh"]
df["Cost_BESS_USD"] = df["Import_BESS_MWh"] * df["Tariff_USD_MWh"]

# Summarize by Tariff Period
df["Period"] = np.where(
    (df["Hour"] >= 18.0) & (df["Hour"] < 23.0),
    "Pico (18:00-23:00)",
    np.where(
        (df["Hour"] >= 23.0) | (df["Hour"] < 5.0),
        "Valle (23:00-05:00)",
        "Resto (05:00-18:00)",
    ),
)

summary = df.groupby("Period")[
    ["Import_Base_MWh", "Import_BESS_MWh", "Cost_Base_USD", "Cost_BESS_USD"]
].sum()
summary["Savings_USD"] = summary["Cost_Base_USD"] - summary["Cost_BESS_USD"]
summary.loc["TOTAL 24H"] = summary.sum()


print("\n=== DAILY TARIFF ARBITRAGE & GRID IMPORT SUMMARY ===")
print(summary.round(2).to_string())

annual_savings = float(summary.loc["TOTAL 24H", "Savings_USD"]) * 365
peak_base_mw = df.loc[df["Period"] == "Pico (18:00-23:00)", "Grid_Base_MW"].max()
peak_bess_mw = df.loc[df["Period"] == "Pico (18:00-23:00)", "Grid_BESS_MW"].max()

print(f"\nAnnualized Energy Savings (365 days): ${annual_savings:,.2f} USD/year")
print(
    f"Peak Hour Grid Import Reduction:       {peak_base_mw:.3f} MW -> {peak_bess_mw:.3f} MW"
)

fig, (ax1, ax2) = plt.subplots(
    2, 1, figsize=(11, 7.5), sharex=True, height_ratios=(2.2, 1)
)

for ax in (ax1, ax2):
    ax.axvspan(
        1.0,
        5.0,
        color="#dbeafe",
        alpha=0.55,
        label="Valle Charge ($55/MWh)" if ax == ax1 else None,
    )
    ax.axvspan(
        18.0,
        23.0,
        color="#fef08a",
        alpha=0.5,
        label="Pico Discharge ($145/MWh)" if ax == ax1 else None,
    )

ax1.plot(
    df["Hour"],
    df["Load_MW"],
    label="Bus n3 Load Demand (MW)",
    color="#111827",
    linewidth=2.0,
)
ax1.plot(
    df["Hour"],
    df["Grid_Base_MW"],
    label="Grid Import — PV Only (MW)",
    color="#ef4444",
    linestyle="--",
    linewidth=1.8,
)
ax1.plot(
    df["Hour"],
    df["Grid_BESS_MW"],
    label="Grid Import — PV + BESS (MW)",
    color="#10b981",
    linewidth=2.3,
)
ax1.fill_between(
    df["Hour"],
    df["Grid_BESS_MW"],
    df["Grid_Base_MW"],
    where=(df["Hour"] >= 18.0) & (df["Hour"] < 23.0),
    color="#10b981",
    alpha=0.22,
    label="Peak Energy Shaved",
)
ax1.set_ylabel("Active Power (MW)")
ax1.set_title(
    "24-Hour Load Profile & Tariff Arbitrage: PV-Only vs. AC-Coupled PV + BESS",
    fontweight="bold",
)
ax1.legend(loc="upper left", fontsize=8.5, ncol=2)
ax1.grid(True, linestyle="--", alpha=0.4)

ax2.plot(
    df["Hour"],
    df["BESS_SoC_%"],
    label="BESS SoC (%)",
    color="#8b5cf6",
    linewidth=2.2,
)
ax2.axhline(
    45,
    color="#3b82f6",
    linestyle=":",
    linewidth=1.2,
    label="Morning Reserve (45%)",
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

# 7. Contracted Peak Power Charges (Tarifa 3 MT) & 15-Year NPV / Payback Analysis
demand_charge_usd_kw_mo = 15.00  # Buenos Aires Tarifa 3 MT (Potencia Contratada + Adquirida)
bess_energy_kwh = 1200.0         # 1.2 MWh battery capacity
capex_usd_per_kwh = 300.0        # 2026 C&I turnkey LFP installed benchmark ($/kWh)
om_pct_capex = 0.015             # 1.5% annual O&M
project_years = 15               # LFP calendar/cycle life
discount_rate = 0.08             # 8.0% real USD discount rate
tariff_escalation = 0.02         # 2.0% annual real tariff escalation
degradation_rate = 0.015         # 1.5% annual battery capacity/savings fade

# Year-1 Savings Breakdown
kw_shaved = (float(peak_base_mw) - float(peak_bess_mw)) * 1000.0
annual_energy_savings = float(summary.loc["TOTAL 24H", "Savings_USD"]) * 365.0
annual_demand_savings = kw_shaved * demand_charge_usd_kw_mo * 12.0
total_year1_gross_savings = annual_energy_savings + annual_demand_savings

# CapEx, O&M, and Simple Payback
total_capex = bess_energy_kwh * capex_usd_per_kwh
annual_om_year1 = total_capex * om_pct_capex
net_cashflow_year1 = total_year1_gross_savings - annual_om_year1
simple_payback_yrs = total_capex / net_cashflow_year1

# Discounted Cash Flow (NPV & IRR)
years = np.arange(1, project_years + 1)
gross_cf = (
    total_year1_gross_savings
    * ((1 + tariff_escalation) ** (years - 1))
    * ((1 - degradation_rate) ** (years - 1))
)
om_cf = annual_om_year1 * ((1 + tariff_escalation) ** (years - 1))
net_cf = gross_cf - om_cf

cash_flows = np.concatenate(([-total_capex], net_cf))
discount_factors = (1 + discount_rate) ** np.arange(0, project_years + 1)
npv_usd = float(np.sum(cash_flows / discount_factors))

# Cumulative discounted payback year
cum_dcf = np.cumsum(cash_flows / discount_factors)
payback_idx = np.where(cum_dcf >= 0)[0]
disc_payback_str = f"{payback_idx[0]} years" if len(payback_idx) > 0 else f"> {project_years} years"

print("\n=== TECHNO-ECONOMIC & NPV SUMMARY (1.2 MWh BESS) ===")
print(f"Peak Demand Shaved:           {kw_shaved:.1f} kW")
print(f"Annual Energy Arbitrage:      ${annual_energy_savings:,.2f} USD/yr")
print(f"Annual Demand Charge Savings: ${annual_demand_savings:,.2f} USD/yr (@ ${demand_charge_usd_kw_mo:.2f}/kW-mo)")
print(f"Total Year-1 Gross Savings:   ${total_year1_gross_savings:,.2f} USD/yr")
print(f"Turnkey CapEx (@ $300/kWh):   ${total_capex:,.2f} USD")
print(f"Year-1 Net Cash Flow (-O&M):  ${net_cashflow_year1:,.2f} USD/yr")
print(f"Simple Payback Period:        {simple_payback_yrs:.1f} years")
print(f"Discounted Payback (8%):      {disc_payback_str}")
print(f"15-Year Net Present Value:    ${npv_usd:,.2f} USD")

print("\n=== BESS CAPACITY SIZING SWEEP (Keeping 0.25 MW Inverter) ===")
print(f"{'Size (MWh)':<12} {'CapEx (USD)':<14} {'Simple Payback':<16} {'15-Yr NPV (8%)'}")

pv_gross_factor = float(np.sum(
    (((1 + tariff_escalation) / (1 + discount_rate)) ** (years - 1))
    * ((1 - degradation_rate) ** (years - 1))
    / (1 + discount_rate)
))
pv_om_factor = float(np.sum(
    (((1 + tariff_escalation) / (1 + discount_rate)) ** (years - 1))
    / (1 + discount_rate)
))

for e_mwh in [0.45, 0.55, 0.65, 0.80, 1.00, 1.20]:
    # Inverter ($80/kW -> $20,000) + Battery Pack & BOS ($283.33/kWh -> $340,000 at 1.2 MWh)
    capex = 20000.0 + (e_mwh * 1000.0) * 283.33
    om_yr1 = capex * om_pct_capex
    payback = capex / (total_year1_gross_savings - om_yr1)
    npv = -capex + (total_year1_gross_savings * pv_gross_factor) - (om_yr1 * pv_om_factor)
    print(f"{e_mwh:<12.2f} ${capex:<13,.0f} {payback:<15.1f}y ${npv:,.2f}")


