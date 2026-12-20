from defs import NominalVoltage
from dataclasses import dataclass, field
import pandapower as pp
import uuid

@dataclass
class Bus:
    vn_kv: float = NominalVoltage.MEDIUM_VOLTAGE
    name: str = ""
    index: int | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        v_val = float(self.vn_kv)
        if not self.name:
            short_id = uuid.uuid4().hex[:8]
            self.name = f"Bus_{short_id} ({v_val} kV)"
        elif f"({v_val} kV)" not in self.name:
            self.name = f"{self.name} ({v_val} kV)"

    def create(self, net: pp.pandapowerNet) -> int:
        if self.index is not None:
            return self.index
        self.index = int(pp.create_bus(net, vn_kv=float(self.vn_kv), name=self.name))
        return self.index
@dataclass
class Line:
    b_from: int | Bus
    b_to: int | Bus
    name: str = ""
    type_: str = "NAYY 4x50 SE"
    length_km: float = 0.6
    r0_ohm_per_km: float | None = 2.56
    x0_ohm_per_km: float | None = 0.32
    c0_nf_per_km: float | None = 180.0
    index: int | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        if not self.name:
            self.name = f"Line_{uuid.uuid4().hex[:8]}"

    @staticmethod
    def _resolve_bus_index(bus: int | Bus, net: pp.pandapowerNet) -> int:
        if isinstance(bus, Bus):
            return bus.index if bus.index is not None else bus.create(net)
        return int(bus)

    def create(self, net: pp.pandapowerNet) -> int:
        if self.index is not None:
            return self.index

        from_idx = self._resolve_bus_index(self.b_from, net)
        to_idx = self._resolve_bus_index(self.b_to, net)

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
        zero_seq_params = {
            "r0_ohm_per_km": self.r0_ohm_per_km,
            "x0_ohm_per_km": self.x0_ohm_per_km,
            "c0_nf_per_km": self.c0_nf_per_km,
        }
        for col, val in zero_seq_params.items():
            if val is not None:
                net.line.at[self.index, col] = val

        return self.index


def create_lines(net: pp.pandapowerNet, line_defs: list[Line]) -> list[int]:
    """Create pandapower lines with zero-sequence parameters from Line definitions."""
    return [line.create(net) for line in line_defs]


if __name__ == "__main__":
    import defs as defs
    
    net = pp.create_empty_network(f_hz=50.0)
    n1 = Bus(vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create(net)
    n_pv = Bus(vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create(net)
    n_pv_inv = Bus(vn_kv=defs.NominalVoltage.LOW_VOLTAGE_LL).create(net)
    n2 = Bus(vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create(net)
    n3 = Bus(vn_kv=defs.NominalVoltage.LOW_VOLTAGE_LL).create(net)


    line_1a = Line(name="Line 1a", b_from=n1, b_to=n_pv, type_="NAYY 4x50 SE", length_km=0.6)
    line_1b = Line(name="Line 1b", b_from=n_pv, b_to=n2, type_="NAYY 4x50 SE", length_km=0.6)

    idx_1a = line_1a.create(net)
    idx_1b = line_1b.create(net)

    lines = [line_1a, line_1b]

    for line in lines:
        idx = line.create(net)
        print(idx)