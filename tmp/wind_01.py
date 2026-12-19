import numpy as np
import pandas as pd
import pandapower as pp
from pandapower.control import ConstControl
from pandapower.timeseries import DFData, OutputWriter, run_timeseries
from pandapower.control.basic_controller import Controller


# 1. Build the 5-Bus Network
def build_hybrid_network():
    net = pp.create_empty_network()

    n1 = pp.create_bus(net, vn_kv=11.0, name="Bus n1")
    n_wind = pp.create_bus(net, vn_kv=11.0, name="Bus n_wind")
    n_wtg = pp.create_bus(net, vn_kv=0.69, name="Bus n_wtg")
    n2 = pp.create_bus(net, vn_kv=11.0, name="Bus n2")
    n3 = pp.create_bus(net, vn_kv=0.4, name="Bus n3")

    pp.create_ext_grid(net, bus=n1, vm_pu=1.01, name="External Grid")
    pp.create_line(net, n1, n_wind, length_km=0.6, std_type="NAYY 4x50 SE", name="Line 1a")
    pp.create_line(net, n_wind, n2, length_km=0.6, std_type="NAYY 4x50 SE", name="Line 1b")

    pp.create_transformer_from_parameters(
        net, hv_bus=n_wind, lv_bus=n_wtg, sn_mva=0.5,
        vn_hv_kv=11.0, vn_lv_kv=0.69, vk_percent=4.5, vkr_percent=1.2,
        pfe_kw=1.1, i0_percent=0.3, vector_group="Dyn11", shift_degree=330,
        name="Trafo Wind 0.69/11 kV"
    )
    pp.create_sgen(net, bus=n_wtg, p_mw=0.25, q_mvar=0.0, type="WP", name="Wind Gen")
    pp.create_storage(
        net, bus=n_wtg, p_mw=0.0, max_e_mwh=0.5, soc_percent=50.0,
        max_p_mw=0.2, min_p_mw=-0.2, name="BESS 0.2MW/0.5MWh"
    )

    pp.create_transformer_from_parameters(
        net, hv_bus=n2, lv_bus=n3, sn_mva=0.63,
        vn_hv_kv=11.0, vn_lv_kv=0.4, vk_percent=4.0, vkr_percent=1.1,
        pfe_kw=1.3, i0_percent=0.25, vector_group="Dyn5", shift_degree=150,
        name="Trafo Load 11/0.4 kV"
    )
    pp.create_load(net, bus=n3, p_mw=0.6, q_mvar=0.2, name="LV Load")
    return net


# 2. Custom BESS Wind-Smoothing Controller
class WindSmoothingBESSController(Controller):
    def __init__(self, net, storage_idx, sgen_idx, p_target_mw=0.25,
                 dt_hours=0.25, soc_min=10.0, soc_max=90.0, eta=0.95, **kwargs):
        super().__init__(net, **kwargs)
        self.storage_idx = storage_idx
        self.sgen_idx = sgen_idx
        self.p_target_mw = p_target_mw
        self.dt_hours = dt_hours
        self.soc_min = soc_min
        self.soc_max = soc_max
        self.eta = eta
        self.applied = False

    def time_step(self, net, time):
        self.applied = False

    def is_converged(self, net):
        return self.applied

    def control_step(self, net):
        p_wind = net.sgen.at[self.sgen_idx, "p_mw"]
        soc = net.storage.at[self.storage_idx, "soc_percent"]
        max_e = net.storage.at[self.storage_idx, "max_e_mwh"]
        p_max = net.storage.at[self.storage_idx, "max_p_mw"]
        p_min = net.storage.at[self.storage_idx, "min_p_mw"]

        # Positive p_bess = charging (absorbs wind > target)
        # Negative p_bess = discharging (fills wind < target)
        p_desired = p_wind - self.p_target_mw
        p_bess = np.clip(p_desired, p_min, p_max)

        # Enforce State-of-Charge (SoC) energy bounds
        if p_bess > 0:  # Charging
            max_charge_mw = ((self.soc_max - soc) / 100.0) * max_e / (self.dt_hours * self.eta)
            p_bess = min(p_bess, max(0.0, max_charge_mw))
            delta_e = p_bess * self.dt_hours * self.eta
        else:  # Discharging
            max_discharge_mw = ((soc - self.soc_min) / 100.0) * max_e * self.eta / self.dt_hours
            p_bess = max(p_bess, -max(0.0, max_discharge_mw))
            delta_e = (p_bess * self.dt_hours) / self.eta

        # Write active power and updated SoC back to net.storage
        net.storage.at[self.storage_idx, "p_mw"] = p_bess
        net.storage.at[self.storage_idx, "soc_percent"] = soc + (delta_e / max_e) * 100.0
        self.applied = True


# 3. Generate 24-Hour (96 x 15-min) Fluctuating Wind Profile
np.random.seed(42)
n_steps = 96  # 24 hours at 15-minute resolution (dt = 0.25 h)
t_hours = np.arange(n_steps) * 0.25
wind_profile = 0.25 + 0.12 * np.sin(2 * np.pi * t_hours / 24.0) + np.random.normal(0, 0.04, n_steps)
wind_profile = np.clip(wind_profile, 0.02, 0.40)

df_wind = pd.DataFrame({"wind_p_mw": wind_profile})
ds_wind = DFData(df_wind)

# 4. Assemble Network, Controllers, and OutputWriter
net = build_hybrid_network()

# order=0 runs first to update wind power; order=1 runs second to dispatch BESS
ConstControl(net, element="sgen", variable="p_mw", element_index=[0],
             data_source=ds_wind, profile_name=["wind_p_mw"], order=0)
WindSmoothingBESSController(net, storage_idx=0, sgen_idx=0, p_target_mw=0.25,
                            dt_hours=0.25, order=1)

# Log results in memory (output_path=None avoids cluttering disk with files)
ow = OutputWriter(net, time_steps=range(n_steps), output_path=None)
ow.log_variable("res_sgen", "p_mw")
ow.log_variable("res_storage", "p_mw")
ow.log_variable("storage", "soc_percent")
ow.log_variable("res_trafo", "p_hv_mw")
ow.log_variable("res_bus", "vm_pu")

# 5. Execute 24-Hour Time-Series Simulation
run_timeseries(net, time_steps=range(n_steps))

# 6. Inspect Summary Table
results = pd.DataFrame({
    "Hour": t_hours,
    "Wind_MW": ow.output["res_sgen.p_mw"][0],
    "BESS_MW": ow.output["res_storage.p_mw"][0],
    "Net_Export_MW": -ow.output["res_trafo.p_hv_mw"][0],  # Power exported to 11 kV grid
    "BESS_SoC_%": ow.output["storage.soc_percent"][0],
    "Bus_n_wtg_pu": ow.output["res_bus.vm_pu"][2],
})
print(results.head(12).to_string(index=False))


import matplotlib.pyplot as plt

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1]})

# --- Top Panel: Power Profiles ---
ax1.plot(results["Hour"], results["Wind_MW"], label="Raw Wind Generation (MW)",
         color="#1f77b4", alpha=0.65, linewidth=1.5, linestyle="--")
ax1.plot(results["Hour"], results["Net_Export_MW"], label="Smoothed Net Export to 11 kV (MW)",
         color="#2ca02c", linewidth=2.2)
ax1.bar(results["Hour"], results["BESS_MW"], width=0.2, label="BESS Power (+Charge / -Discharge)",
        color="#ff7f0e", alpha=0.45)

ax1.axhline(0.25, color="gray", linestyle=":", linewidth=1.2, label="Target Dispatch (0.25 MW)")
ax1.set_ylabel("Active Power (MW)", fontsize=11)
ax1.set_title("24-Hour Wind Power Smoothing & BESS State of Charge (Bus n_wtg)", fontsize=13, fontweight="bold")
ax1.legend(loc="upper right", frameon=True, fontsize=9.5)
ax1.grid(True, linestyle="--", alpha=0.4)

# --- Bottom Panel: Battery State of Charge (SoC) ---
ax2.plot(results["Hour"], results["BESS_SoC_%"], label="BESS SoC (%)", color="#9467bd", linewidth=2.2)
ax2.axhline(90, color="#d62728", linestyle="--", linewidth=1.1, label="SoC Limits (10% – 90%)")
ax2.axhline(10, color="#d62728", linestyle="--", linewidth=1.1)
ax2.fill_between(results["Hour"], 10, 90, color="#9467bd", alpha=0.07)

ax2.set_xlabel("Time (Hours)", fontsize=11)
ax2.set_ylabel("State of Charge (%)", fontsize=11)
ax2.set_ylim(0, 100)
ax2.set_xticks(range(0, 25, 2))
ax2.legend(loc="upper right", frameon=True, fontsize=9.5)
ax2.grid(True, linestyle="--", alpha=0.4)

plt.tight_layout()
plt.show()

