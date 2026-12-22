import pandas as pd
import pandapower as pp

def basic_simulation(net, bess, b_0_4):
    # 3. Simulate a 6-step schedule (1-hour timesteps)
    # Positive = Charging (midday solar surplus), Negative = Discharging (evening peak)
    # Scaled to fit BESS_1 (0.25 MVA / 1.0 MWh) and 0.63 MVA transformer
    p_schedule_mw = [0.15, 0.25, 0.0, -0.15, -0.25, 0.0]
    efficiency = 0.95  # One-way charge/discharge efficiency
    dt_hours = 1.0


    history = []
    for hour, p_cmd in enumerate(p_schedule_mw):
        soc = net.storage.at[bess.index, "soc_percent"]
        e_mwh = (soc / 100.0) * bess.max_e_mwh # stored chemical energy

        # Enforce energy limits (0% to 100% SoC)
        if p_cmd > 0:  # Charging
            max_charge_p = (bess.max_e_mwh - e_mwh) / (dt_hours * efficiency)
            p_actual = min(p_cmd, max_charge_p)
            e_mwh += p_actual * dt_hours * efficiency
        else:  # Discharging
            max_discharge_p = (e_mwh - bess.min_e_mwh) * efficiency / dt_hours
            p_actual = -min(abs(p_cmd), max_discharge_p)
            e_mwh += (p_actual * dt_hours) / efficiency

        # Update pandapower storage state and run AC power flow
        new_soc = (e_mwh / bess.max_e_mwh) * 100.0
        net.storage.at[bess.index, "p_mw"] = p_actual
        net.storage.at[bess.index, "soc_percent"] = new_soc

        pp.runpp(net)

        history.append(
            {
                "hour": hour,
                "p_bess_mw": round(p_actual, 3),
                "soc_percent": round(new_soc, 1),
                "bus1_vm_pu": round(net.res_bus.at[b_0_4, "vm_pu"], 4),
                "grid_p_mw": round(net.res_ext_grid.at[0, "p_mw"], 3),
            }
        )

    print(pd.DataFrame(history).to_string(index=False))

