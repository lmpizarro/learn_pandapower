from enum import Enum

class NominalVoltage(float, Enum):
    MEDIUM_VOLTAGE = 13.2
    SUBTRANSMISSION = 33.0
    LOW_VOLTAGE_LL = 0.4
    LOW_VOLTAGE_LN = 0.231

POWER_INVERTER = .4 # in MW