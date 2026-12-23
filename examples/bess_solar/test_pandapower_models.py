"""Pytest unit tests for pandapower_models.py (parameter builder & network power flow)."""

import pytest

from pandapower_models import (
    IRAM_2178_CU_STD_TYPES,
    build_pandapower_parameters,
    create_pandapower_network,
)


@pytest.fixture
def sample_bess_report() -> dict:
    """Returns a sample 90 kVA 3-phase Grid-Tied Quattro + SVG + Solar PV report."""
    return {
        "language": "en",
        "bess": {
            "model": "Quattro 48/15000/200-100/100",
            "is_grid_tied": True,
            "phases": 3,
            "units_per_phase": 2,
            "total_units": 6,
            "system_kva": 90,
            "system_kw": 72.0,
            "max_charge_a": 1200,
            "max_discharge_a": 1562,
            "uf5000_modules": 26,
            "nominal_kwh": 133.1,
            "usable_kwh": 126.5,
            "lv_hub_needed": True,
            "svg_kvar": 50,
            "svg_raw_kvar": 45.2,
        },
        "solar_pv": {
            "required_kwp": 48.0,
            "dc_coupled_kwp": 16.8,
            "ac_coupled_kwp": 31.2,
            "mppt_rs_450_100_units": 3,
            "mppt_max_charge_a": 328,
        },
        "protection_and_conductors": {
            "ac_main_collector": {
                "breaker": "200 A 4P (3P+N) MCCB",
                "cable": "1 × 150 mm² per phase + Neutral + 75 mm² PE (ΔU = 0.85%)",
            },
        },
    }


def test_build_pandapower_parameters_units_and_structure(sample_bess_report: dict):
    params = build_pandapower_parameters(
        report=sample_bess_report,
        mv_grid_kv=13.2,
        lv_bus_kv=0.40,
        transformer_kva=630.0,
        transformer_ucc_pct=4.5,
        upstream_feeder_m=20.0,
        upstream_section_mm2=150,
        upstream_parallel=1,
        ac_feeder_m=15.0,
        site_active_load_kw=60.0,
        site_power_factor=0.80,
        bess_dispatch_kw=30.0,
    )

    assert params["network_meta"]["f_hz"] == 50.0
    assert len(params["buses"]) == 4

    tr = params["transformer"]
    assert tr["sn_mva"] == pytest.approx(0.63)
    assert tr["vn_hv_kv"] == pytest.approx(13.2)
    assert tr["vn_lv_kv"] == pytest.approx(0.40)
    assert tr["in_service"] is True

    # Storage uses pandapower load convention: negative p_mw = discharging (-30 kW = -0.030 MW)
    st = params["storage"]
    assert st["min_p_mw"] == pytest.approx(-0.072)
    assert st["max_e_mwh"] == pytest.approx(0.1265)
    assert st["p_mw"] == pytest.approx(-0.030)

    ld = params["load"]
    assert ld["p_mw"] == pytest.approx(0.060)
    assert ld["q_mvar"] == pytest.approx(0.045, abs=1e-4)

    svg = params["svg_compensator"]
    assert svg["in_service"] is True
    assert svg["max_q_mvar"] == pytest.approx(0.050)
    assert svg["q_mvar"] == pytest.approx(0.045, abs=1e-4)

    pv = params["solar_pv_sgen"]
    assert pv["in_service"] is True
    assert pv["p_mw"] == pytest.approx(0.048)


def test_parallel_cable_extraction_from_protection_string(sample_bess_report: dict):
    sample_bess_report["protection_and_conductors"]["ac_main_collector"]["cable"] = (
        "2 × 240 mm² per phase + Neutral + 240 mm² PE (ΔU = 0.62%)"
    )
    params = build_pandapower_parameters(sample_bess_report)
    bess_line = params["lines"][1]

    assert bess_line["parallel"] == 2
    assert bess_line["r_ohm_per_km"] == pytest.approx(IRAM_2178_CU_STD_TYPES[240]["r_ohm_per_km"])


def test_single_phase_and_offgrid_flags(sample_bess_report: dict):
    sample_bess_report["bess"]["phases"] = 1
    sample_bess_report["bess"]["is_grid_tied"] = False
    sample_bess_report["bess"]["svg_kvar"] = 0
    sample_bess_report["solar_pv"] = None

    params = build_pandapower_parameters(sample_bess_report)

    assert params["buses"][1]["vn_kv"] == pytest.approx(0.23)
    assert params["ext_grid"]["in_service"] is False
    assert params["transformer"]["in_service"] is False
    assert params["svg_compensator"]["in_service"] is False
    assert params["solar_pv_sgen"]["in_service"] is False


def test_pandapower_network_instantiation_and_power_flow(sample_bess_report: dict):
    pp = pytest.importorskip("pandapower")

    params = build_pandapower_parameters(
        report=sample_bess_report,
        site_active_load_kw=60.0,
        site_power_factor=0.80,
        bess_dispatch_kw=20.0,  # +20 kW discharging + 48 kW PV = 68 kW gen vs 60 kW load
    )
    net = create_pandapower_network(params)

    assert len(net.bus) == 4
    assert len(net.trafo) == 1
    assert len(net.line) == 2
    assert len(net.storage) == 1
    assert len(net.sgen) == 2

    pp.runpp(net)
    assert net.converged

    # With SVG cancelling all 45 kVAr of load reactive power, ext_grid reactive flow should be ~0 MVAr
    assert abs(net.res_ext_grid["q_mvar"].iloc[0]) < 0.005

    # With BESS discharging (20 kW) + PV (48 kW) > Load (60 kW), net active power exports to MV grid (< 0 MW)
    assert net.res_ext_grid["p_mw"].iloc[0] < 0.0

    # All LV bus voltages must stay within +/- 5% of nominal (0.95 to 1.05 pu)
    assert (net.res_bus["vm_pu"] > 0.95).all()
    assert (net.res_bus["vm_pu"] < 1.05).all()
