from typing import List
import pandapower as pp
import components as cmpnts

def create_lines(net, line_def: List[cmpnts.Lines]):
    """_summary_

    Args:
        line_def (List): _description_ [("Line 1a", n1, n_pv, "NAYY 4x50 SE", 0.6), ("Line 1b", n_pv, n2, "NAYY 4x50 SE", 0.6)]
        fault (bool, optional): _description_. Defaults to False.
    """
    # 3. Medium Voltage Lines (NAYY 4x50 SE + Zero-Sequence Impedances)
    for line in line_def:
        line.create(net)
