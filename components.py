from defs import NominalVoltage
from dataclasses import dataclass, field
from typing import Any
import pandapower as pp
import uuid

@dataclass
class Bus:
    net: pp.pandapowerNet
    vn_kv: float = NominalVoltage.MEDIUM_VOLTAGE
    name: str = ""
    index: int = field(init=False)  # Stores the pandapower bus index once created

    def __post_init__(self):
        v_val = float(self.vn_kv)
        if not self.name:
            short_id = uuid.uuid4().hex[:8]
            self.name = f"Bus_{short_id} ({v_val} kV)"
        elif f"({v_val} kV)" not in self.name:
            self.name = f"{self.name} ({v_val} kV)"

    def create(self) -> int:
        self.index = int(pp.create_bus(self.net, vn_kv=float(self.vn_kv), name=self.name))
        return self.index


@dataclass
class Lines:
    name: str
    b_from: int | Any
    b_to: int | Any
    type_: str = "NAYY 4x50 SE"
    length_km: float = 0.6
    r0_ohm_per_km: float | None = 2.56
    x0_ohm_per_km: float | None = 0.32
    c0_nf_per_km: float | None = 180.0
    index: int = field(init=False)

    def __post_init__(self):
        if not self.name:
            self.name = f"Line_{uuid.uuid4().hex[:8]}"

    def create(self, net: pp.pandapowerNet) -> int:
        from_idx = int(self.b_from.index if hasattr(self.b_from, "index") else self.b_from)
        to_idx = int(self.b_to.index if hasattr(self.b_to, "index") else self.b_to)

        self.index = int(
            pp.create_line(
                net,
                from_bus=from_idx,
                to_bus=to_idx,
                length_km=self.length_km,
                std_type=self.type_,
                name=self.name,
            )
        )

        # Populate zero-sequence parameters for IEC 60909 single-line-to-ground faults
        if self.r0_ohm_per_km is not None:
            net.line.at[self.index, "r0_ohm_per_km"] = self.r0_ohm_per_km
        if self.x0_ohm_per_km is not None:
            net.line.at[self.index, "x0_ohm_per_km"] = self.x0_ohm_per_km
        if self.c0_nf_per_km is not None:
            net.line.at[self.index, "c0_nf_per_km"] = self.c0_nf_per_km

        return self.index
    
if __name__ == "__main__":
    import defs as defs
    
    net = pp.create_empty_network(f_hz=50.0)
    n1 = Bus(net, vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create()
    n_pv = Bus(net, vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create()
    n_pv_inv = Bus(net, vn_kv=defs.NominalVoltage.LOW_VOLTAGE_LL).create()
    n2 = Bus(net, vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create()
    n3 = Bus(net, vn_kv=defs.NominalVoltage.LOW_VOLTAGE_LL).create()


    line_1a = Lines(name="Line 1a", b_from=n1, b_to=n_pv, type_="NAYY 4x50 SE", length_km=0.6)
    line_1b = Lines(name="Line 1b", b_from=n_pv, b_to=n2, type_="NAYY 4x50 SE", length_km=0.6)

    idx_1a = line_1a.create(net)
    idx_1b = line_1b.create(net)

    lines = [line_1a, line_1b]

    for line in lines:
        idx = line.create(net)
        print(idx)