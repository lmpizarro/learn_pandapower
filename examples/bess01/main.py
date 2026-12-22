from simulations import basic_simulation, hour_simulation
from net import build_net
import pandapower as pp

def main():
    net, bess, b_0_4 = build_net()
    # 6. Run power flow and inspect results
    pp.runpp(net)
    print("--- Bus Voltages (pu) ---")
    print(net.res_bus[["vm_pu", "va_degree"]])
    print("\n--- Transformer Loading (%) ---")
    print(net.res_trafo[["loading_percent", "p_hv_mw", "p_lv_mw"]])

    basic_simulation(net, bess, b_0_4)
    hour_simulation(net, bess, b_0_4)

if __name__ == "__main__":
    main()