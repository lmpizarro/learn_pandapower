import math
import pytest

from bess_selector import select_standard_svg_kvar, select_victron_pylontech_bess
from solar_pv_sizing import size_solar_pv
from protection_and_conductors import (
    next_standard_breaker,
    select_ac_conductor_iec,
    select_dc_busbar,
    size_conductors_and_protections,
)
from short_circuit_and_selectivity import (
    evaluate_ac_short_circuit_and_selectivity,
    evaluate_dc_short_circuit_and_selectivity,
)
from report_exporter import build_bill_of_materials


def _mock_inputs(monkeypatch, answers: list[str]):
    iterator = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _: next(iterator))


# ---------------------------------------------------------------------------
# 1. BESS & SVG Selector Tests
# ---------------------------------------------------------------------------

def test_svg_standard_rounding():
    assert select_standard_svg_kvar(12.0) == 15
    assert select_standard_svg_kvar(30.0) == 30
    assert select_standard_svg_kvar(78.5) == 100
    assert select_standard_svg_kvar(520.0) == 550


def test_grid_tied_3phase_low_power_selects_multiplus(monkeypatch):
    # Grid-tied (1), 3-phase (3), 30 kVA, 40 kWh, no generator (n), no inductive (n)
    # Selector picks 3 × MultiPlus-II 48/10000/140-100 (1/phase = 30 kVA, fewer units & higher 100A transfer rating than 6 × 5kVA)
    _mock_inputs(monkeypatch, ["1", "3", "30", "40", "n", "n"])
    res = select_victron_pylontech_bess()

    assert res["model"] == "MultiPlus-II 48/10000/140-100"
    assert res["phases"] == 3
    assert res["units_per_phase"] == 1
    assert res["total_units"] == 3
    assert res["system_kva"] == 30
    assert res["uf5000_modules"] == 9  # ceil(40 / 4.864) = 9
    assert res["lv_hub_needed"] is False


def test_grid_tied_3phase_60kva_selects_parallel_multiplus_5k(monkeypatch):
    # Grid-tied (1), 3-phase (3), 60 kVA, 80 kWh, no generator (n), no inductive (n)
    # Above 45 kVA (3 × 15kVA), selector picks 12 × MultiPlus-II 48/5000/70-50 (4/phase = 60 kVA)
    _mock_inputs(monkeypatch, ["1", "3", "60", "80", "n", "n"])
    res = select_victron_pylontech_bess()

    assert res["model"] == "MultiPlus-II 48/5000/70-50"
    assert res["phases"] == 3
    assert res["units_per_phase"] == 4
    assert res["total_units"] == 12
    assert res["system_kva"] == 60
    assert res["uf5000_modules"] == 17  # ceil(80 / 4.864) = 17 (> 16 -> LV-Hub required)
    assert res["lv_hub_needed"] is True


def test_grid_tied_3phase_high_power_switches_to_quattro(monkeypatch):
    # Grid-tied (1), 3-phase (3), 180 kVA, 200 kWh, no generator (n), inductive (y): 120 kW, PF 0.78 -> 0.96, fast (1)
    _mock_inputs(monkeypatch, ["1", "3", "180", "200", "n", "y", "120", "0.78", "0.96", "1"])
    res = select_victron_pylontech_bess()

    assert res["model"] == "Quattro 48/15000/200-100/100"
    assert res["units_per_phase"] == 4
    assert res["total_units"] == 12
    assert res["system_kva"] == 180
    assert res["uf5000_modules"] == 42  # ceil(200 / 4.864) = 42 (> 32 min for power)
    assert res["lv_hub_needed"] is True
    assert res["svg_kvar"] == 75


def test_exceeds_single_cluster_returns_empty(monkeypatch):
    # Grid-tied (1), 3-phase (3), 300 kVA (> 270 kVA max), 300 kWh, no gen (n), no inductive (n)
    _mock_inputs(monkeypatch, ["1", "3", "300", "300", "n", "n"])
    res = select_victron_pylontech_bess()
    assert res == {}


# ---------------------------------------------------------------------------
# 2. Solar PV Sizing Tests
# ---------------------------------------------------------------------------

def test_solar_pv_hybrid_enforces_one_to_one_rule():
    bess = {
        "system_kw": 36.0,
        "uf5000_modules": 16,
        "max_charge_a": 600,
        "is_grid_tied": True,
    }
    pv = size_solar_pv(
        daily_kwh_target=300.0,
        peak_sun_hours=5.0,
        bess_config=bess,
        coupling="hybrid",
        ac_pv_on_critical_out=True,
    )
    assert pv["required_kwp"] == 75.0
    assert pv["dc_coupled_kwp"] == 26.25
    assert pv["ac_coupled_kwp"] == 36.0
    assert pv["mppt_rs_450_100_units"] == 5
    assert any("1:1 rule" in note for note in pv["notes"])


def test_solar_pv_dc_capped_by_bms_charge_limit():
    bess = {
        "system_kw": 36.0,
        "uf5000_modules": 8,
        "max_charge_a": 600,
        "is_grid_tied": True,
    }
    pv = size_solar_pv(
        daily_kwh_target=250.0,
        peak_sun_hours=4.5,
        bess_config=bess,
        coupling="dc",
    )
    assert pv["dc_coupled_kwp"] == pytest.approx(40.96, rel=1e-2)
    assert any("BMS charge limit" in note for note in pv["notes"])


# ---------------------------------------------------------------------------
# 3. Conductor, Busbar & Protection Sizing Tests (IEC / AEA 90364)
# ---------------------------------------------------------------------------

def test_iec_breaker_and_busbar_selection():
    assert next_standard_breaker(112.0) == 125
    assert next_standard_breaker(400.0) == 400

    bus = select_dc_busbar(2344)
    assert bus["rated_ampacity_a"] == 3050


def test_ac_conductor_voltage_drop_and_ampacity():
    cbl = select_ac_conductor_iec(in_breaker_a=125, length_m=20.0, phases=3, voltage_v=400.0, max_vdrop_pct=1.5)
    assert cbl["v_drop_pct"] <= 1.5
    assert cbl["iz_derated_a"] >= 125


def test_full_protection_schedule_structure():
    bess = {
        "model": "Quattro 48/15000/200-100/100",
        "phases": 3,
        "units_per_phase": 2,
        "total_units": 6,
        "system_kva": 90,
        "system_kw": 72.0,
        "uf5000_modules": 16,
    }
    prot = size_conductors_and_protections(bess, dc_one_way_m=3.0, ac_feeder_m=15.0, svg_kvar=50)
    assert "600 A" in prot["inverter_dc_feeder"]["per_unit_fuse"]
    assert "2 × 95 mm²" in prot["inverter_dc_feeder"]["per_unit_cable"]
    assert prot["svg_protection"] is not None
    assert "MCCB" in prot["svg_protection"]["breaker"]


# ---------------------------------------------------------------------------
# 4. Short-Circuit (Icc / Icu) & Selectivity Audit Tests
# ---------------------------------------------------------------------------

def test_ac_and_dc_short_circuit_audit():
    bess = {
        "model": "Quattro 48/15000/200-100/100",
        "phases": 3,
        "units_per_phase": 4,
        "total_units": 12,
        "system_kva": 180,
        "system_kw": 144.0,
        "uf5000_modules": 32,
    }
    prot = size_conductors_and_protections(bess, dc_one_way_m=3.0, ac_feeder_m=15.0)
    ac_sc = evaluate_ac_short_circuit_and_selectivity(
        bess_config=bess,
        protection_config=prot,
        transformer_kva=630.0,
        transformer_ucc_pct=4.5,
        upstream_feeder_m=20.0,
        upstream_section_mm2=150.0,
    )
    assert ac_sc["ik_main_bus_total_ka"] > ac_sc["ik_grid_contribution_ka"]
    assert ac_sc["recommended_main_mccb_icu_ka"] >= ac_sc["ik_main_bus_total_ka"]
    assert "PASS" in ac_sc["selectivity_assessment"]

    dc_sc = evaluate_dc_short_circuit_and_selectivity(bess_config=bess)
    assert dc_sc["ik_dc_busbar_ka"] > 10.0
    assert "PASS" in dc_sc["dc_selectivity_assessment"]


# ---------------------------------------------------------------------------
# 5. Bill of Materials Exporter Test
# ---------------------------------------------------------------------------

def test_bill_of_materials_includes_all_subsystems():
    report = {
        "bess": {
            "model": "Quattro 48/15000/200-100/100",
            "is_grid_tied": True,
            "phases": 3,
            "units_per_phase": 3,
            "total_units": 9,
            "system_kva": 135,
            "system_kw": 108.0,
            "max_charge_a": 1800,
            "uf5000_modules": 24,
            "nominal_kwh": 122.9,
            "usable_kwh": 116.7,
            "lv_hub_needed": True,
            "svg_kvar": 50,
        },
        "solar_pv": {
            "required_kwp": 40.0,
            "dc_coupled_kwp": 14.0,
            "ac_coupled_kwp": 26.0,
            "mppt_rs_450_100_units": 3,
        },
    }
    bom = build_bill_of_materials(report)
    categories = {row["category"] for row in bom}
    assert "Inverter / Charger" in categories
    assert "Battery Comms" in categories
    assert "Grid Protection" in categories
    assert "Reactive Power (PFC)" in categories
    assert "Solar PV (DC)" in categories
