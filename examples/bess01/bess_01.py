from dataclasses import dataclass, field
import pandapower as pp


@dataclass
class BESS_01:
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

from dataclasses import dataclass, field
import pandapower as pp

@dataclass
class BESS:
    bus: int
    p_mw: float
    max_e_mwh: float
    soc_percent: float = 50.0
    soc_min_percent: float = 10.0  # Lower safety reserve (prevents deep discharge)
    soc_max_percent: float = 90.0  # Upper safety reserve (extends cycle life)
    efficiency: float = 0.95       # One-way charge/discharge efficiency
    q_mvar: float = 0.0
    sn_mva: float | None = None
    name: str = "BESS"
    index: int | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        if not (0.0 <= self.soc_min_percent < self.soc_max_percent <= 100.0):
            raise ValueError("Must satisfy: 0 <= soc_min_percent < soc_max_percent <= 100")
        if not (self.soc_min_percent <= self.soc_percent <= self.soc_max_percent):
            raise ValueError(
                f"Initial soc_percent ({self.soc_percent}%) must be within "
                f"[{self.soc_min_percent}%, {self.soc_max_percent}%]"
            )

    @property
    def min_e_mwh(self) -> float:
        return (self.soc_min_percent / 100.0) * self.max_e_mwh

    @property
    def usable_max_e_mwh(self) -> float:
        return (self.soc_max_percent / 100.0) * self.max_e_mwh

    def create(self, net: pp.pandapowerNet) -> int:
        if self.index is not None:
            return self.index
        self.index = int(
            pp.create_storage(
                net,
                bus=self.bus,
                p_mw=self.p_mw,
                max_e_mwh=self.max_e_mwh,
                min_e_mwh=self.min_e_mwh,  # Syncs reserve floor with pandapower
                soc_percent=self.soc_percent,
                q_mvar=self.q_mvar,
                sn_mva=self.sn_mva or abs(self.p_mw),
                name=self.name,
            )
        )
        return self.index

    def step(self, net: pp.pandapowerNet, p_cmd_mw: float, dt_hours: float = 1.0) -> float:
        """Apply a power setpoint (MW) while strictly enforcing power and SoC reserve bounds."""
        if self.index is None:
            raise RuntimeError("Call bess.create(net) before calling step().")

        soc = float(net.storage.at[self.index, "soc_percent"])
        e_mwh = (soc / 100.0) * self.max_e_mwh
        p_limit_mw = self.sn_mva if self.sn_mva is not None else float("inf")

        if p_cmd_mw > 0:  # Charging
            headroom_mwh = max(0.0, self.usable_max_e_mwh - e_mwh)
            max_charge_p = headroom_mwh / (dt_hours * self.efficiency)
            p_actual = min(p_cmd_mw, p_limit_mw, max_charge_p)
            e_mwh += p_actual * dt_hours * self.efficiency
        elif p_cmd_mw < 0:  # Discharging
            available_mwh = max(0.0, e_mwh - self.min_e_mwh)
            max_discharge_p = (available_mwh * self.efficiency) / dt_hours
            p_actual = -min(abs(p_cmd_mw), p_limit_mw, max_discharge_p)
            e_mwh += (p_actual * dt_hours) / self.efficiency
        else:
            p_actual = 0.0

        # Clamp floating-point rounding drift strictly inside [soc_min_percent, soc_max_percent]
        new_soc = (e_mwh / self.max_e_mwh) * 100.0
        new_soc = min(self.soc_max_percent, max(self.soc_min_percent, new_soc))

        net.storage.at[self.index, "p_mw"] = p_actual
        net.storage.at[self.index, "soc_percent"] = new_soc
        return p_actual
