import pandapower as pp
import transformers as trfs
import bess_01 as bss

#  0.6/1 kV low-voltage 50 mm² aluminum cable (\(R \approx 0.642\,\Omega/\text{km}\)).
cable_type_00 = "NAYY 4x50 SE" 
# medium/high-voltage overhead line
cable_type_01 = "149-AL1/24-ST1A 20.0"
# underground cable standard type
cable_type_02 = "NA2XS2Y 1x185 RM/25 12/20 kV"

def build_net():
    net = pp.create_empty_network(f_hz=50)
    pp.create_std_type(
        net, data=trfs.trafo_33_132_data, name="15 MVA 33/13.2 kV", element="trafo"
    )
    pp.create_std_type(
        net, data=trfs.trafo_13_2_04_data, name="0.63 MVA 13.2/0.4 kV", element="trafo"
    )

    b_33_1 = pp.create_bus(net, vn_kv=33.0, name="Bus 33 kV")
    pp.create_ext_grid(net, bus=b_33_1, vm_pu=1.01, name="External Grid")

    b_33_2 = pp.create_bus(net, vn_kv=33.0, name="Bus 2 33 kV")
    pp.create_line(
        net, from_bus=b_33_1, to_bus=b_33_2, length_km=20.0, std_type=cable_type_01
    )

    b_13_2_1 = pp.create_bus(net, vn_kv=13.2, name="Bus 13.2 kV")
    pp.create_transformer(net, hv_bus=b_33_2, lv_bus=b_13_2_1, std_type="15 MVA 33/13.2 kV")

    b_13_2_2 = pp.create_bus(net, vn_kv=13.2, name="Bus 2 13.2 kV")
    pp.create_line(
        net, from_bus=b_13_2_1, to_bus=b_13_2_2, length_km=20.0, std_type=cable_type_01
    )

    b_0_4 = pp.create_bus(net, vn_kv=0.4, name="Bus 0.4 kV")


    pp.create_load(net, bus=b_0_4, p_mw=0.4, q_mvar=0.1, name="LV .4 kV Load")
    bess = bss.BESS(
        bus=b_0_4, p_mw=0.0, max_e_mwh=1.0, soc_percent=50.0, sn_mva=0.25, name="BESS_1"
    )
    bess.create(net)

    # Instantiate anywhere in the network:
    pp.create_transformer(
        net, hv_bus=b_13_2_2, lv_bus=b_0_4, std_type="0.63 MVA 13.2/0.4 kV"
    )
    return net, bess, b_0_4

from simulations import basic_simulation, hour_simulation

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