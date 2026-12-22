from dataclasses import dataclass, field
import pandapower as pp


@dataclass
class BESS:
    bus: int
    p_mw: float  # + for charging, - for discharging
    max_e_mwh: float
    soc_percent: float = 50.0
    min_e_mwh: float = 0.0
    q_mvar: float = 0.0
    sn_mva: float | None = None
    name: str = "BESS"
    index: int | None = field(default=None, init=False)

    def create(self, net: pp.pandapowerNet) -> int:
        if self.index is not None:
            return self.index
        self.index = int(
            pp.create_storage(
                net,
                bus=self.bus,
                p_mw=self.p_mw,
                max_e_mwh=self.max_e_mwh,
                soc_percent=self.soc_percent,
                min_e_mwh=self.min_e_mwh,
                q_mvar=self.q_mvar,
                sn_mva=self.sn_mva or abs(self.p_mw),
                name=self.name,
            )
        )
        return self.index
