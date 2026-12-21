# e_transformer.py
import pandapower as pp
import defs as defs
from typing import Dict

def create_transformers(net: pp.pandapowerNet, n_pv, n_pv_inv, n2, n3, fault=False) -> Dict[str, int]:
    # 4. PV + BESS Step-Up Transformer (0.4 / 13.2 kV, 0.5 MVA, Dyn11)
    trafos = {}
    name = "Trafo PV 0.4/13.2 kV"
    trafo_pv_id = pp.create_transformer_from_parameters(
        net,
        hv_bus=n_pv,
        lv_bus=n_pv_inv,
        sn_mva=0.5,
        vn_hv_kv=defs.NominalVoltage.MEDIUM_VOLTAGE,
        vn_lv_kv=defs.NominalVoltage.LOW_VOLTAGE_LL,
        vk_percent=4.5,
        vkr_percent=1.2,
        pfe_kw=1.1,
        i0_percent=0.3,
        vector_group="Dyn" if fault else "Dyn11",
        shift_degree=330,
        # --- Zero-Sequence Parameters ---
        vk0_percent=4.2,  # Zero-sequence leakage impedance (~0.9-1.0 * vk_percent)
        vkr0_percent=1.2,  # Zero-sequence resistive component
        mag0_percent=100.0,  # Zero-sequence magnetizing-to-leakage ratio (Z_mag0 / Z0)
        mag0_rx=0.4,  # Zero-sequence magnetizing R/X ratio
        si0_hv_partial=0.9,  # Leakage distribution factor on HV side (0.9 typical)
        name=name,
    )

    trafos[name] = trafo_pv_id

    name = "Trafo Load 13.2/0.4 kV"
    # 5. Load Step-Down Transformer (13.2 / 0.4 kV, 0.63 MVA, Dyn5)
    trafo_load_id = pp.create_transformer_from_parameters(
        net,
        hv_bus=n2,
        lv_bus=n3,
        sn_mva=0.63,
        vn_hv_kv=defs.NominalVoltage.MEDIUM_VOLTAGE,
        vn_lv_kv=defs.NominalVoltage.LOW_VOLTAGE_LL,
        vk_percent=4.0,
        vkr_percent=1.1,
        pfe_kw=1.3,
        i0_percent=0.25,
        vector_group="Dyn" if fault else "Dyn5",
        shift_degree=150,
        # --- Zero-Sequence Parameters ---
        vk0_percent=3.8,
        vkr0_percent=1.1,
        mag0_percent=100.0,
        mag0_rx=0.4,
        si0_hv_partial=0.9,
        name=name,
    )
    trafos[name] = trafo_load_id

    return trafos