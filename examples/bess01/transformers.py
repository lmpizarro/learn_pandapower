import pandapower as pp

trafo_33_132_data = {
    "sn_mva": 15.0,
    "vn_hv_kv": 33.0,
    "vn_lv_kv": 13.2,
    "vk_percent": 10.0,
    "vkr_percent": 0.5,
    "pfe_kw": 12.0,
    "i0_percent": 0.15,
    "shift_degree": 30,
    "vector_group": "Dyn11",
    "tap_side": "hv",
    "tap_neutral": 0,
    "tap_min": -8,
    "tap_max": 8,
    "tap_step_percent": 1.25,
    "tap_step_degree": 0,
    "tap_phase_shifter": False,
}

trafo_13_2_04_data = {
    "sn_mva": 0.63,
    "vn_hv_kv": 13.2,
    "vn_lv_kv": 0.4,
    "vk_percent": 4.0,
    "vkr_percent": 1.05,
    "pfe_kw": 0.85,
    "i0_percent": 0.35,
    "shift_degree": 30,
    "vector_group": "Dyn11",
    "tap_side": "hv",
    "tap_neutral": 0,
    "tap_min": -2,
    "tap_max": 2,
    "tap_step_percent": 2.5,
    "tap_step_degree": 0,
    "tap_phase_shifter": False,
}

trafo_33_132_data_sc = {
    "sn_mva": 15.0,
    "vn_hv_kv": 33.0,
    "vn_lv_kv": 13.2,
    "vk_percent": 10.0,
    "vkr_percent": 0.5,
    "pfe_kw": 12.0,
    "i0_percent": 0.15,
    "shift_degree": 30,
    "vector_group": "Dyn",  # Use "Dyn" (without "11") for pandapower sc.calc_sc compatibility
    "tap_side": "hv",
    "tap_neutral": 0,
    "tap_min": -8,
    "tap_max": 8,
    "tap_step_percent": 1.25,
    "tap_step_degree": 0,
    "tap_phase_shifter": False,
    # Zero-sequence parameters for IEC 60909 1ph faults & runpp_3ph
    "vk0_percent": 9.5,
    "vkr0_percent": 0.5,
    "mag0_percent": 100.0,
    "mag0_rx": 0.0,
    "si0_hv_partial": 0.0,
}

trafo_13_2_04_data_sc = {
    "sn_mva": 0.63,
    "vn_hv_kv": 13.2,
    "vn_lv_kv": 0.4,
    "vk_percent": 4.0,
    "vkr_percent": 1.05,
    "pfe_kw": 0.85,
    "i0_percent": 0.35,
    "shift_degree": 30,
    "vector_group": "Dyn",  # Use "Dyn" (without "11") for pandapower sc.calc_sc compatibility
    "tap_side": "hv",
    "tap_neutral": 0,
    "tap_min": -2,
    "tap_max": 2,
    "tap_step_percent": 2.5,
    "tap_step_degree": 0,
    "tap_phase_shifter": False,
    # Zero-sequence parameters for IEC 60909 1ph faults & runpp_3ph
    "vk0_percent": 3.8,
    "vkr0_percent": 1.05,
    "mag0_percent": 100.0,
    "mag0_rx": 0.0,
    "si0_hv_partial": 0.0,
}