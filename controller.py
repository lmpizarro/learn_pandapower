from pandapower.control.basic_controller import Controller
from pandapower.control import ConstControl
import pandapower as pp
import numpy as np
from pandapower.timeseries import OutputWriter, run_timeseries
import net as nt

# 2. Load-Following Peak-Shaving + Solar-Clip-Only TOU Controller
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
        p_grid_charge_mw=0.12,
        soc_morning_target=50.0,
        p_solar_target_mw=0.16,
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

    def time_step(self, net: pp.pandapowerNet, time):
        self.current_hour = time * self.dt_hours
        self.applied = False

    def is_converged(self, net: pp.pandapowerNet):
        return self.applied

    def control_step(self, net: pp.pandapowerNet):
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

        # Mode 3: Daytime Solar Clipping Only (06:30 - 16:00) -> Never discharge before 18:00
        elif p_pv > self.p_solar_target_mw and self.current_hour < 16.0:
            p_desired = p_pv - self.p_solar_target_mw

        # Mode 4: Hold SoC (16:00 - 18:00 afternoon reserve & overnight standby)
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

        # --- INSERT HERE (replaces the old single-line p_mw assignment) ---
        s_rated_mva = 0.27
        q_avail = np.sqrt(max(0.0, s_rated_mva**2 - p_bess**2))
        q_min_dyn = max(net.storage.at[self.storage_idx, "min_q_mvar"], -q_avail)
        q_max_dyn = min(net.storage.at[self.storage_idx, "max_q_mvar"], q_avail)

        q_load = float(net.load.at[self.load_idx, "q_mvar"])
        q_bess = float(np.clip(-q_load, q_min_dyn, q_max_dyn))

        net.storage.at[self.storage_idx, "q_mvar"] = q_bess
        # -----------------------------------------------------------------

        net.storage.at[self.storage_idx, "p_mw"] = p_bess
        
        net.storage.at[self.storage_idx, "soc_percent"] = (
            soc + (delta_e / max_e) * 100.0
        )
        self.applied = True

# 4. Run Simulation Helper Across SOH States
def run_scenario(soh_pct:float, ds_profiles, include_bess: bool, dt_hours, n_steps):

    max_e_mwh = effective_mwh = 0.75 * (soh_pct / 100.0)
    net = nt.build_pv_bess_network(include_bess=include_bess, max_e_mwh=max_e_mwh)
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
        LoadFollowingTOUBESSController(
            net,
            storage_idx=0,
            sgen_idx=0,
            load_idx=0,
            dt_hours=dt_hours,
            p_target_grid_mw=0.48,
            order=1,
        )

    ow = OutputWriter(net, time_steps=range(n_steps), output_path=None)
    ow.log_variable("res_ext_grid", "p_mw")
    ow.log_variable("res_ext_grid", "q_mvar")  # Added: Feeder reactive power import
    ow.log_variable("res_bus", "vm_pu")        # Added: Voltage magnitude (pu) for all 5 buses
    if include_bess:
        ow.log_variable("res_storage", "p_mw")
        ow.log_variable("res_storage", "q_mvar")
        ow.log_variable("storage", "soc_percent")

    run_timeseries(net, time_steps=range(n_steps))
    return ow
