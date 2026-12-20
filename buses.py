import components as electComps
import pandapower as pp
import defs as defs

def create_buses(net: pp.pandapowerNet):
    n1 = electComps.Bus(vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create(net)
    n_pv = electComps.Bus(vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create(net)
    n_pv_inv = electComps.Bus(vn_kv=defs.NominalVoltage.LOW_VOLTAGE_LL).create(net)
    n2 = electComps.Bus(vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create(net)
    n3 = electComps.Bus(vn_kv=defs.NominalVoltage.LOW_VOLTAGE_LL).create(net)

    return n1, n_pv, n_pv_inv, n2, n3

