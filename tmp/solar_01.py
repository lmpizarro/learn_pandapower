import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pandapower as pp
from pandapower.control import ConstControl
from pandapower.control.basic_controller import Controller
from pandapower.timeseries import DFData, OutputWriter, run_timeseries

"""
132 KV, 33 KV, 13.2 KV, .4 Kv 
"""


# 1. Build the 5-Bus Network (MV: 13.2 kV | PV+BESS: 0.40 kV | LV: 0.4 kV L-L / 0.231 kV L-N)
def build_pv_bess_network():
    net = pp.create_empty_network()

    # Buses (pandapower uses line-to-line nominal voltage vn_kv)
    n1 = pp.create_bus(net, vn_kv=13.2, name="Bus n1 (13.2 kV)")
    n_pv = pp.create_bus(net, vn_kv=13.2, name="Bus n_pv (13.2 kV)")
    n_pv_inv = pp.create_bus(net, vn_kv=0.40, name="Bus n_pv_inv (0.40 kV)")
    n2 = pp.create_bus(net, vn_kv=13.2, name="Bus n2 (13.2 kV)")
    n3 = pp.create_bus(net, vn_kv=0.4, name="Bus n3 (0.4/0.231 kV)")

    # External Grid (Slack at 13.2 kV, 1.01 pu = 13.332 kV)
    pp.create_ext_grid(net, bus=n1, vm_pu=1.01, name="External Grid")

    # Split Medium Voltage Feeder (13.2 kV)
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

    # PV + BESS Step-Up Transformer (0.4 kV -> 13.2 kV, 0.5 MVA, Dyn11)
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
        name="Trafo PV 0.40/13.2 kV",
    )

    # Solar PV Inverter (0.4 MW peak) & Upgraded BESS (0.25 MW / 1.2 MWh) at 0.40 kV
    pp.create_sgen(net, bus=n_pv_inv, p_mw=0.0, q_mvar=0.0, type="PV", name="Solar PV")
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

    # Load Step-Down Transformer (13.2 kV -> 0.4 kV L-L / 0.231 kV L-N, 0.63 MVA, Dyn5)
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

    # Low Voltage Load (0.6 MW, 0.2 Mvar)
    pp.create_load(net, bus=n3, p_mw=0.6, q_mvar=0.2, name="LV Load")
    return net


# 2. Time-of-Use (TOU) Solar-Shifting Controller
class TOUSolarBESSController(Controller):

    def __init__(
        self,
        net,
        storage_idx,
        sgen_idx,
        dt_hours=0.25,
        p_solar_cap_mw=0.16,
        p_peak_discharge_mw=0.18,
        peak_start_h=18.0,
        peak_end_h=23.0,
        soc_min=10.0,
        soc_max=90.0,
        eta=0.95,
        **kwargs,
    ):
        super().__init__(net, **kwargs)
        self.storage_idx = storage_idx
        self.sgen_idx = sgen_idx
        self.dt_hours = dt_hours
        self.p_solar_cap_mw = p_solar_cap_mw
        self.p_peak_discharge_mw = p_peak_discharge_mw
        self.peak_start_h = peak_start_h
        self.peak_end_h = peak_end_h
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

        # Mode 1: Evening Peak Window (18:00 - 23:00) -> Discharge stored energy
        if self.peak_start_h <= self.current_hour < self.peak_end_h:
            p_desired = -self.p_peak_discharge_mw

        # Mode 2: Daytime Solar Window -> Clip & store solar above daytime export cap
        elif p_pv > self.p_solar_cap_mw:
            p_desired = p_pv - self.p_solar_cap_mw

        # Mode 3: Hold SoC (late afternoon 16:00-18:00 & overnight)
        else:
            p_desired = 0.0

        p_bess = np.clip(p_desired, p_min, p_max)

        # Enforce SoC energy limits with round-trip efficiency
        if p_bess > 0:  # Charging
            max_charge_mw = (
                ((self.soc_max - soc) / 100.0) * max_e / (self.dt_hours * self.eta)
            )
            p_bess = min(p_bess, max(0.0, max_charge_mw))
            delta_e = p_bess * self.dt_hours * self.eta
        elif p_bess < 0:  # Discharging
            max_discharge_mw = (
                ((soc - self.soc_min) / 100.0) * max_e * self.eta / self.dt_hours
            )
            p_bess = max(p_bess, -max(0.0, max_discharge_mw))
            delta_e = (p_bess * self.dt_hours) / self.eta
        else:
            delta_e = 0.0

        net.storage.at[self.storage_idx, "p_mw"] = p_bess
        net.storage.at[self.storage_idx, "soc_percent"] = (
            soc + (delta_e / max_e) * 100.0
        )
        self.applied = True


if __name__ == "__main__":
    # 3. Generate 24-Hour Solar PV Profile (96 steps x 15 min)
    np.random.seed(42)
    n_steps = 96
    t_hours = np.arange(n_steps) * 0.25

    clear_sky = 0.40 * np.exp(-0.5 * ((t_hours - 13.0) / 2.3) ** 2)
    clear_sky[(t_hours < 6.5) | (t_hours > 19.5)] = 0.0
    clouds = np.where(clear_sky > 0.02, np.random.uniform(0.70, 1.05, size=n_steps), 1.0)
    pv_profile = np.clip(clear_sky * clouds, 0.0, 0.40)

    ds_pv = DFData(pd.DataFrame({"pv_p_mw": pv_profile}))

    # 4. Run 24-Hour Time-Series Simulation
    net = build_pv_bess_network()
    ConstControl(
        net,
        element="sgen",
        variable="p_mw",
        element_index=[0],
        data_source=ds_pv,
        profile_name=["pv_p_mw"],
        order=0,
    )
    TOUSolarBESSController(
        net,
        storage_idx=0,
        sgen_idx=0,
        dt_hours=0.25,
        p_solar_cap_mw=0.16,
        p_peak_discharge_mw=0.18,
        peak_start_h=18.0,
        peak_end_h=23.0,
        order=1,
    )

    ow = OutputWriter(net, time_steps=range(n_steps), output_path=None)
    ow.log_variable("res_sgen", "p_mw")
    ow.log_variable("res_storage", "p_mw")
    ow.log_variable("storage", "soc_percent")
    ow.log_variable("res_trafo", "p_hv_mw")
    ow.log_variable("res_bus", "vm_pu")

    run_timeseries(net, time_steps=range(n_steps))

    results = pd.DataFrame(
        {
            "Hour": t_hours,
            "PV_MW": ow.output["res_sgen.p_mw"][0],
            "BESS_MW": ow.output["res_storage.p_mw"][0],
            "Net_Export_MW": -ow.output["res_trafo.p_hv_mw"][0],
            "BESS_SoC_%": ow.output["storage.soc_percent"][0],
            "Bus_n3_pu": ow.output["res_bus.vm_pu"][4],
        }
    )

    # Print key summary metrics
    print(f"Peak PV Generation:      {results['PV_MW'].max():.3f} MW")
    print(f"Peak BESS Charge Power:  {results['BESS_MW'].max():.3f} MW")
    print(f"Max BESS SoC Reached:    {results['BESS_SoC_%'].max():.1f} %")
    print(f"Min Bus n3 Voltage:      {results['Bus_n3_pu'].min():.4f} pu")

    # 5. Plot TOU Solar Shifting & BESS SoC

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(11, 7), sharex=True, gridspec_kw={"height_ratios": (2, 1)}
    )

    for ax in (ax1, ax2):
        ax.axvspan(
            18.0,
            23.0,
            color="#fef08a",
            alpha=0.45,
            label="Evening Peak TOU (18:00–23:00)" if ax == ax1 else None,
        )

    ax1.plot(
        results["Hour"],
        results["PV_MW"],
        label="Raw Solar PV (MW)",
        color="#f59e0b",
        alpha=0.75,
        linestyle="--",
        linewidth=1.8,
    )
    ax1.plot(
        results["Hour"],
        results["Net_Export_MW"],
        label="Net Export to 13.2 kV (MW)",
        color="#10b981",
        linewidth=2.2,
    )
    ax1.bar(
        results["Hour"],
        results["BESS_MW"],
        width=0.2,
        label="BESS Power (+Charge / -Discharge)",
        color="#3b82f6",
        alpha=0.5,
    )
    ax1.axhline(
        0.16,
        color="gray",
        linestyle=":",
        linewidth=1.2,
        label="Daytime Export Cap (0.16 MW)",
    )
    ax1.set_ylabel("Active Power (MW)")
    ax1.set_title(
        "24-Hour TOU Solar Shifting — 0.4 MW PV + 0.25 MW / 1.2 MWh BESS (13.2 kV /"
        " 0.4 kV)",
        fontweight="bold",
    )
    ax1.legend(loc="upper left", fontsize=8.8)
    ax1.grid(True, linestyle="--", alpha=0.4)

    ax2.plot(
        results["Hour"],
        results["BESS_SoC_%"],
        label="BESS SoC (%)",
        color="#8b5cf6",
        linewidth=2.2,
    )
    ax2.axhline(
        90, color="#ef4444", linestyle="--", linewidth=1.1, label="SoC Limits (10% – 90%)"
    )
    ax2.axhline(10, color="#ef4444", linestyle="--", linewidth=1.1)
    ax2.set_xlabel("Time (Hours)")
    ax2.set_ylabel("State of Charge (%)")
    ax2.set_ylim(0, 100)
    ax2.set_xticks(range(0, 25, 2))
    ax2.legend(loc="upper left", fontsize=9)
    ax2.grid(True, linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.show()
