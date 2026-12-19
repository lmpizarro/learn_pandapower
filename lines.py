from typing import List
import components as cmpnts

def create_lines(net, line_def: List[cmpnts.Lines]):
    """_summary_

    Args:
        line_def (List): _description_ 
        fault (bool, optional): _description_. Defaults to False.
    """
    # 3. Medium Voltage Lines (NAYY 4x50 SE + Zero-Sequence Impedances)
    for line in line_def:
        idx = line.create(net)
