import numpy as np

def pu_bases(s_base_mva: float, v_base_kv: float):
    z_base_ohm = (v_base_kv ** 2) / s_base_mva
    i_base_ka = s_base_mva / (np.sqrt(3) * v_base_kv)
    return z_base_ohm, i_base_ka

def change_base(z_pu_given: complex, s_given: float, v_given: float, s_new: float, v_new: float):
    return z_pu_given * (s_new / s_given) * ((v_given / v_new) ** 2)

# Verify our 132/13.2 kV substation
S_BASE = 100.0
V_HV = 132.0
V_MV = 13.2

z_base_hv, i_base_hv = pu_bases(S_BASE, V_HV)
z_base_mv, i_base_mv = pu_bases(S_BASE, V_MV)

z_grid_pu = S_BASE / 2500.0
z_trafo_pu = change_base(0.12j, s_given=40.0, v_given=132.0, s_new=S_BASE, v_new=132.0)

i_sc_pu = 1.1 / abs(z_grid_pu + z_trafo_pu)
i_sc_ka = i_sc_pu * i_base_mv

print(f"Z_base MV: {z_base_mv:.4f} Ohm | I_base MV: {i_base_mv:.4f} kA")
print(f"Fault Current: {i_sc_pu:.3f} pu = {i_sc_ka:.2f} kA")

S_BASE = 50 # MVA
V_HV = 161  # KV
I_HV = 50 / 161 # KA
V_MV = 34.5
I_MV = 50 / 34.5
Xpct = 10
X_H = (Xpct / 100) * V_HV**2  / S_BASE
X_M = (Xpct / 100) * V_MV**2  / S_BASE

print( f"S {S_BASE} v hv {V_HV}, i hv {I_HV}, x h {X_H}, v mv {V_MV}, i mv {I_MV}, x m {X_M}")