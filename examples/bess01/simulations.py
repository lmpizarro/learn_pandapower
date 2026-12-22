import pandas as pd
import pandapower as pp

import pandas as pd
import pandapower as pp
import bess_01 as bss


def basic_simulation(
    net: pp.pandapowerNet,
    bess: bss.BESS,
    bus_idx: int,
    p_schedule_mw: list[float] | None = None,
    dt_hours: float = 1.0,
) -> pd.DataFrame:
    """Run a discrete-time power flow schedule for a BESS and return step results."""
    if p_schedule_mw is None:
        # Positive = charging from grid, Negative = discharging to support load
        p_schedule_mw = [0.15, 0.25, 0.0, -0.15, -0.25, 0.0]

    history: list[dict[str, float | int]] = []

    for hour, p_cmd in enumerate(p_schedule_mw):
        p_actual = bess.step(net, p_cmd_mw=p_cmd, dt_hours=dt_hours)
        pp.runpp(net)

        history.append(
            {
                "hour": hour,
                "p_bess_mw": round(p_actual, 3),
                "soc_percent": round(float(net.storage.at[bess.index, "soc_percent"]), 1),
                "b04_vm_pu": round(float(net.res_bus.at[bus_idx, "vm_pu"]), 4),
                "grid_p_mw": round(float(net.res_ext_grid.at[0, "p_mw"]), 3),
            }
        )

    df_history = pd.DataFrame(history)
    print(df_history.to_string(index=False))
    return df_history

def hour_simulation(net, bess, b_0_4):
    # 24-hour commercial/industrial load profile (MW) — no PV
    load_profile_mw = [
        0.22, 0.20, 0.19, 0.19, 0.21, 0.25,  # 00:00 - 05:00 (Off-peak overnight)
        0.32, 0.40, 0.46, 0.48, 0.47, 0.45,  # 06:00 - 11:00 (Morning ramp)
        0.44, 0.45, 0.46, 0.47, 0.49, 0.52,  # 12:00 - 17:00 (Afternoon)
        0.56, 0.58, 0.54, 0.45, 0.34, 0.26,  # 18:00 - 23:00 (Evening peak)
    ]

    peak_limit_mw = 0.42     # Target maximum load on the 0.63 MVA transformer
    load_idx = net.load.index[0]
    results = []
    for hour, p_load in enumerate(load_profile_mw):
        net.load.at[load_idx, "p_mw"] = p_load
        net.load.at[load_idx, "q_mvar"] = p_load * 0.28

        if p_load > peak_limit_mw:
            p_cmd = -(p_load - peak_limit_mw)
        elif hour < 6:
            p_cmd = min(0.15, peak_limit_mw - p_load)
        else:
            p_cmd = 0.0
        
        pp.runpp(net)
        p_actual = bess.step(net, p_cmd_mw=p_cmd, dt_hours=1.0)

        results.append({
            "hour": hour,
            "load_mw": round(p_load, 3),
            "bess_mw": round(p_actual, 3),
            "net_lv_mw": round(p_load + p_actual, 3),
            "soc_pct": round(float(net.storage.at[bess.index, "soc_percent"]), 1),
            "b04_vm_pu": round(net.res_bus.at[b_0_4, "vm_pu"], 4),
            "trafo_pct": round(net.res_trafo.at[1, "loading_percent"], 1),
        })

    df_res = pd.DataFrame(results)

    print(df_res.to_string(index=False))

    return df_res

def plot_res(df_res, peak_limit_mw, soc_max, soc_min):
    import matplotlib.pyplot as plt

    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(11, 8.5), sharex=True, dpi=150)

    hours = df_res["hour"]

    # --- Panel 1: Active Power (Original Load vs. Net Shaved Load) ---
    ax1.plot(hours, df_res["load_mw"], "o--", color="#d62728", lw=1.8, label="Original LV Load (MW)")
    ax1.plot(hours, df_res["net_lv_mw"], "s-", color="#1f77b4", lw=2.2, label="Net LV Load with BESS (MW)")
    ax1.axhline(peak_limit_mw, color="#2ca02c", linestyle=":", lw=1.5, label=f"Peak Target ({peak_limit_mw} MW)")

    # Highlight shaved peak vs. charging energy
    ax1.fill_between(
        hours, df_res["net_lv_mw"], df_res["load_mw"],
        where=(df_res["load_mw"] > df_res["net_lv_mw"]),
        color="#2ca02c", alpha=0.18, interpolate=True, label="Shaved Peak (Discharge)"
    )
    ax1.fill_between(
        hours, df_res["load_mw"], df_res["net_lv_mw"],
        where=(df_res["net_lv_mw"] > df_res["load_mw"]),
        color="#ff7f0e", alpha=0.18, interpolate=True, label="Grid Recharge (Charge)"
    )
    ax1.set_ylabel("Active Power (MW)", fontweight="bold")
    ax1.set_title("24-Hour BESS Peak Shaving & Transformer Loading (No PV)", fontsize=12, fontweight="bold")
    ax1.legend(loc="upper left", ncol=2, fontsize=8.5)
    ax1.grid(True, linestyle="--", alpha=0.4)

    # --- Panel 2: Battery State of Charge (SoC %) ---
    ax2.plot(hours, df_res["soc_pct"], "o-", color="#9467bd", lw=2.2, label="BESS SoC (%)")
    ax2.axhline(soc_max, color="gray", linestyle="--", lw=1.0, label=f"Max SoC ({soc_max}%)")
    ax2.axhline(soc_min, color="gray", linestyle="--", lw=1.0, label=f"Min SoC ({soc_min}%)")
    ax2.annotate(
        "SoC Depleted\n(19:00–20:00)",
        xy=(19, 10.0), xytext=(14.5, 22.0),
        arrowprops=dict(arrowstyle="->", color="black", lw=1.2),
        fontsize=8.5, fontweight="bold"
    )
    ax2.set_ylabel("State of Charge (%)", fontweight="bold")
    ax2.set_ylim(0, 105)
    ax2.legend(loc="upper right", fontsize=8.5)
    ax2.grid(True, linestyle="--", alpha=0.4)

    # --- Panel 3: 0.63 MVA Transformer Loading (%) ---
    ax3.bar(hours, df_res["trafo_pct"], color="#17becf", edgecolor="black", alpha=0.8, width=0.65, label="Trafo 13.2/0.4 kV Loading (%)")
    ax3.axhline(100.0, color="#d62728", linestyle="--", lw=1.5, label="Rated Limit (100%)")
    ax3.set_ylabel("Trafo Loading (%)", fontweight="bold")
    ax3.set_xlabel("Hour of Day (00:00 – 23:00)", fontweight="bold")
    ax3.set_xticks(range(0, 24))
    ax3.set_ylim(0, 110)
    ax3.legend(loc="upper left", fontsize=8.5)
    ax3.grid(True, linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.savefig("bess_24h_peak_shaving.png", bbox_inches="tight")
    plt.show()
