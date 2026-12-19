import pandapower as pp
import pandapower.shortcircuit as sc

# 1. Create empty network (50 Hz standard)
net = pp.create_empty_network(f_hz=50)

# 2. Define Buses
b_hv = pp.create_bus(net, vn_kv=132.0, name="132kV Sub")
b_mv = pp.create_bus(net, vn_kv=13.2, name="13.2kV Bus")

# 3. External Grid (requires short-circuit power & R/X ratio)
pp.create_ext_grid(
    net, bus=b_hv, vm_pu=1.0,
    s_sc_max_mva=2500.0, rx_max=0.1,
    s_sc_min_mva=1800.0, rx_min=0.1,
    r0x0_max=0.1, x0x_max=1.0  # Zero-sequence params for ground faults
)

# 4. Step-down Transformer (Dyn11 vector group blocks zero-sequence from HV, creates local ground source)
pp.create_transformer_from_parameters(
    net, hv_bus=b_hv, lv_bus=b_mv,
    sn_mva=40.0, vn_hv_kv=132.0, vn_lv_kv=13.2,
    vkr_percent=0.5, vk_percent=12.0,
    pfe_kw=25.0, i0_percent=0.1,
    vector_group="Dyn", vk0_percent=12.0, vkr0_percent=0.5,
    mag0_percent=100, mag0_rx=0.0, si0_hv_partial=0.9
)

# 5. Run Maximum 3-Phase Short-Circuit (IEC 60909)
sc.calc_sc(net, fault="3ph", case="max", ip=True, ith=True, tk_s=1.0)
print("--- 3-Phase Max Fault Currents ---")
print(net.res_bus_sc[["ikss_ka", "ip_ka", "ith_ka"]])

# 6. Run Single-Line-to-Ground (1PH) Short-Circuit
sc.calc_sc(net, fault="1ph", case="max", ip=True, ith=True, tk_s=1.0)
print("\n--- Single-Line-to-Ground (1PH) Max Fault Currents ---")
print(net.res_bus_sc[["ikss_ka", "ip_ka", "ith_ka"]])
