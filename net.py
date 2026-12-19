import pandapower as pp
import buses as bss
import transformers as trfrmr
from typing import List

def create_lines(net, line_def: List, fault: bool =  False ):
    """_summary_

    Args:
        line_def (List): _description_ [("Line 1a", n1, n_pv), ("Line 1b", n_pv, n2)]
        fault (bool, optional): _description_. Defaults to False.
    """
    if fault:
        # 3. Medium Voltage Lines (NAYY 4x50 SE + Zero-Sequence Impedances)
        for name, b_from, b_to in line_def:
            idx = pp.create_line(
                net, b_from, b_to, length_km=0.6, std_type="NAYY 4x50 SE", name=name
            )
            # Add zero-sequence line parameters required for 1ph faults
            net.line.at[idx, "r0_ohm_per_km"] = 2.56  # ~4x positive-sequence R1
            net.line.at[idx, "x0_ohm_per_km"] = 0.32  # ~4x positive-sequence X1
            net.line.at[idx, "c0_nf_per_km"] = 180.0
    else:
        for name, b_from, b_to in line_def:
            idx = pp.create_line(
                net, b_from, b_to, length_km=0.6, std_type="NAYY 4x50 SE", name=name
            )


# 1. Build the 5-Bus Network (MV: 13.2 kV | PV+BESS: 0.4 kV | LV Load: 0.4 kV L-L / 0.231 kV L-N)
def build_pv_bess_network(include_bess=True, max_e_mwh=0.75) -> pp.pandapowerNet:
    """_summary_

    Args:
        include_bess (bool, optional): _description_. Defaults to True.
        max_e_mwh (float, optional): _description_. Defaults to 0.75.
            the maximum energy storage capacity of the BESS in megawatt-hours (MWh)
    Returns:
        _type_: _description_
    """
    net = pp.create_empty_network()

    n1, n_pv, n_pv_inv, n2, n3 = bss.create_buses(net)

    pp.create_ext_grid(net, bus=n1, vm_pu=1.01, name="External Grid")

    create_lines(net, [("Line 1a (13.2 kV)", n1, n_pv), ("Line 1b (13.2 kV)", n_pv, n2)], False)

    trfrmr.create_transformers(net, n_pv, n_pv_inv, n2, n3, fault=False)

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

    pp.create_load(net, bus=n3, p_mw=0.35, q_mvar=0.12, name="LV Load")
    return net


def build_sc_network() -> pp.pandapowerNet:
    net = pp.create_empty_network(f_hz=50.0)

    # 1. Buses (13.2 kV MV and 0.4 kV LV)
    n1, n_pv, n_pv_inv, n2, n3 = bss.create_buses(net)

    # 2. External Grid (Positive + Zero-Sequence Short-Circuit Specs)
    pp.create_ext_grid(
        net,
        bus=n1,
        vm_pu=1.01,
        s_sc_max_mva=250.0,  # Typical 13.2 kV substation fault level (~10.9 kA)
        rx_max=0.1,
        x0x_max=1.0,  # Zero-to-positive reactance ratio (X0/X1)
        r0x0_max=0.4,  # Zero-sequence R0/X0 ratio
        name="External Grid",
    )
    # 3. Medium Voltage Lines (NAYY 4x50 SE + Zero-Sequence Impedances)
    create_lines(net, [("Line 1a", n1, n_pv), ("Line 1b", n_pv, n2)], True)

    trfrmr.create_transformers(net, n_pv, n_pv_inv, n2, n3, fault=True)

    # 6. Inverter-Based Sources (IEC 60909 Static Generator Fault Contribution)
    # Solar PV (0.40 MW -> ~0.42 MVA inverter rating, k = 1.1 pu current limit)
    pp.create_sgen(
        net,
        bus=n_pv_inv,
        p_mw=0.40,
        q_mvar=0.0,
        sn_mva=0.42,
        k=1.1,
        type="PV",
        name="Solar PV",
    )

    # BESS Inverter (0.25 MW -> ~0.27 MVA inverter rating, k = 1.2 pu current limit)
    # Note: In pandapower IEC 60909, storage elements are ignored unless modeled as sgen
    pp.create_sgen(
        net,
        bus=n_pv_inv,
        p_mw=0.25,
        q_mvar=0.0,
        sn_mva=0.27,
        k=1.2,
        type="WP",
        name="BESS Inverter (SC Model)",
    )

    pp.create_load(net, bus=n3, p_mw=0.6, q_mvar=0.2, name="LV Load")
    return net
