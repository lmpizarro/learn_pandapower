from typing import List
import pandapower as pp

def create_lines(net, line_def: List, fault: bool =  False ):
    """_summary_

    Args:
        line_def (List): _description_ [("Line 1a", n1, n_pv, "NAYY 4x50 SE", 0.6), ("Line 1b", n_pv, n2, "NAYY 4x50 SE", 0.6)]
        fault (bool, optional): _description_. Defaults to False.
    """
    if fault:
        # 3. Medium Voltage Lines (NAYY 4x50 SE + Zero-Sequence Impedances)
        for name, b_from, b_to, type_, length in line_def:
            idx = pp.create_line(
                net, b_from, b_to, length_km=length, std_type=type_, name=name
            )
            # Add zero-sequence line parameters required for 1ph faults
            net.line.at[idx, "r0_ohm_per_km"] = 2.56  # ~4x positive-sequence R1
            net.line.at[idx, "x0_ohm_per_km"] = 0.32  # ~4x positive-sequence X1
            net.line.at[idx, "c0_nf_per_km"] = 180.0
    else:
        for name, b_from, b_to, type_, length in line_def:
            idx = pp.create_line(
                net, b_from, b_to, length_km=0.6, std_type="NAYY 4x50 SE", name=name
            )

