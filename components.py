from defs import NominalVoltage
from dataclasses import dataclass, field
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