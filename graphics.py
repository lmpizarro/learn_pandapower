
def plots_pyplot(ow_base, ow_yr1, ow_yr10, t_hours):
    import numpy as np
    import matplotlib.pyplot as plt

    x = np.asarray(t_hours, dtype=float)
    y_base = ow_base.output["res_ext_grid.p_mw"][0].to_numpy(dtype=float)
    y_yr1 = ow_yr1.output["res_ext_grid.p_mw"][0].to_numpy(dtype=float)
    y_yr10 = ow_yr10.output["res_ext_grid.p_mw"][0].to_numpy(dtype=float)
    soc_yr1 = ow_yr1.output["storage.soc_percent"][0].to_numpy(dtype=float)
    soc_yr10 = ow_yr10.output["storage.soc_percent"][0].to_numpy(dtype=float)

    print(f"[Plot Check] Grid MW min={np.nanmin(y_yr1):.3f}, max={np.nanmax(y_yr1):.3f}, NaNs={np.isnan(y_yr1).sum()}")
    print(f"[Plot Check] SoC %   min={np.nanmin(soc_yr1):.1f}, max={np.nanmax(soc_yr1):.1f}, NaNs={np.isnan(soc_yr1).sum()}")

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
    ax1.plot(x, y_base, label="Baseline Grid Import (No BESS)", color="#ef4444", linestyle="--", linewidth=1.8)
    ax1.plot(x, y_yr1, label="Year 1 Grid Import (100% SOH = 0.75 MWh)", color="#10b981", linewidth=2.3)
    ax1.plot(x, y_yr10, label="Year 10 Grid Import (85% SOH = 0.638 MWh)", color="#2563eb", linestyle="-.", linewidth=2.0)

    ax1.set_ylabel("External Grid Import (MW)")
    ax1.set_xlim(0, 24)
    ax1.margins(y=0.12)  # Auto-scales cleanly to fit all curves with 12% padding
    ax1.set_title(
        "0.25 MW / 0.75 MWh BESS Peak-Shaving Verification: Year 1 vs. Year 10 (85% SOH)",
        fontweight="bold",
    )
    ax1.legend(loc="upper left", fontsize=8.8)
    ax1.grid(True, linestyle="--", alpha=0.4)

    ax2.plot(x, soc_yr1, label="Year 1 SoC (100% SOH)", color="#10b981", linewidth=2.2)
    ax2.plot(x, soc_yr10, label="Year 10 SoC (85% SOH)", color="#2563eb", linestyle="-.", linewidth=2.0)
    ax2.axhline(90, color="#ef4444", linestyle="--", linewidth=1.1, label="SoC Limits (10%–90%)")
    ax2.axhline(10, color="#ef4444", linestyle="--", linewidth=1.1)

    ax2.set_xlabel("Time (Hours)")
    ax2.set_ylabel("State of Charge (%)")
    ax2.set_ylim(0, 100)
    ax2.set_xticks(range(0, 25, 2))
    ax2.legend(loc="upper left", fontsize=8.8)
    ax2.grid(True, linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.savefig("images/peak_shaving_verification.png", dpi=150)
    plt.show(block=True)


def plots_pyplot_(ow_base, ow_yr1, ow_yr10, t_hours):
    import matplotlib.pyplot as plt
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

def plots_pyplot__(ow_base, ow_yr1, ow_yr10, t_hours):
    import matplotlib.pyplot as plt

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
        label="Year 1 Grid Import (100% SOH = 0.75 MWh)",
        color="#10b981",
        linewidth=2.3,
    )
    ax1.plot(
        t_hours,
        ow_yr10.output["res_ext_grid.p_mw"][0],
        label="Year 10 Grid Import (85% SOH = 0.638 MWh)",
        color="#2563eb",
        linestyle="-.",
        linewidth=2.0,
    )
    ax1.set_ylabel("External Grid Import (MW)")
    ax1.set_ylim(-0.15, 0.70)
    ax1.set_title(
        "0.25 MW / 0.75 MWh BESS Peak-Shaving Verification: Year 1 vs. Year 10 (85% SOH)",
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
    plt.savefig("images/peak_shaving_verification.png", dpi=150)
    plt.show(block=True)


def call_pandapower_plot(net):
    import pandapower.plotting as plot
    import pandapower as pp

    # 1. Export the entire electrical model + bus coordinates as human-readable JSON
    pp.to_json(net, "images/hybrid_pv_bess_network.json")

    # 2. Export a scalable vector SVG single-line diagram via matplotlib
    ax = plot.simple_plot(net, show_plot=False)
    ax.figure.savefig("images/hybrid_pv_bess_sld.svg", format="svg", bbox_inches="tight")

