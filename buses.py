import components as electComps
import pandapower as pp
import defs as defs

def create_buses(net: pp.pandapowerNet):
    n1 = electComps.Bus(net, vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create()
    n_pv = electComps.Bus(net, vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create()
    n_pv_inv = electComps.Bus(net, vn_kv=defs.NominalVoltage.LOW_VOLTAGE_LL).create()
    n2 = electComps.Bus(net, vn_kv=defs.NominalVoltage.MEDIUM_VOLTAGE).create()
    n3 = electComps.Bus(net, vn_kv=defs.NominalVoltage.LOW_VOLTAGE_LL).create()

    return n1, n_pv, n_pv_inv, n2, n3

