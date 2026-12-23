"""Pytest unit tests for the IEC 60617 / AEA 90364 Unifilar Diagram generator."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from unifilar_diagram import generate_unifilar_svg, generate_unifilar_png


@pytest.fixture
def sample_quattro_ess_report() -> dict:
    """Returns a realistic 90 kVA 3-phase Grid-Tied Quattro + SVG + Solar PV report."""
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
            "svg_note": "3-Phase SVG recommended",
            "warnings": [],
        },
        "solar_pv": {
            "required_kwp": 47.87,
            "dc_coupled_kwp": 16.75,
            "ac_coupled_kwp": 31.12,
            "mppt_rs_450_100_units": 3,
            "mppt_max_charge_a": 327,
        },
        "protection_and_conductors": {
            "dc_busbar": {"busbar_spec": "2 × (80 × 10 mm) Parallel", "rated_ampacity_a": 2500},
            "inverter_dc_feeder": {
                "per_unit_cable": "2 × 95 mm² (+ and -, symmetric lengths, <= 3.0 m)",
                "per_unit_fuse": "600 A NH2 / Class-T DC fuse",
            },
            "ac_per_inverter": {
                "breaker_ac_in_and_out": "100 A 2P MCB (Curve C, Icn >= 10 kA)",
            },
            "ac_main_collector": {
                "breaker": "200 A 4P (3P+N) MCCB",
                "cable": "1 × 150 mm² per phase + Neutral + 75 mm² PE (ΔU = 0.85%)",
            },
            "svg_protection": {
                "breaker": "100 A 3P MCCB (Curve C)",
            },
        },
        "short_circuit_and_selectivity": {
            "ac_short_circuit": {
                "ik_main_bus_total_ka": 19.4,
                "recommended_main_mccb_icu_ka": 25,
            },
            "dc_short_circuit": {
                "ik_dc_busbar_ka": 32.5,
            },
        },
    }


def test_svg_generation_creates_valid_xml(tmp_path: Path, sample_quattro_ess_report: dict):
    out_svg = tmp_path / "test_unifilar.svg"
    result_path = generate_unifilar_svg(sample_quattro_ess_report, str(out_svg))

    assert Path(result_path).exists()
    content = out_svg.read_text(encoding="utf-8")

    # Verify well-formed XML/SVG structure
    root = ET.fromstring(content)
    assert root.tag.endswith("svg")
    assert root.attrib["width"] == "1400"
    assert root.attrib["height"] == "920"


def test_svg_contains_all_active_subsystems_english(tmp_path: Path, sample_quattro_ess_report: dict):
    out_svg = tmp_path / "en_unifilar.svg"
    generate_unifilar_svg(sample_quattro_ess_report, str(out_svg))
    content = out_svg.read_text(encoding="utf-8")

    assert "BESS SINGLE-LINE DIAGRAM" in content
    assert "UTILITY GRID" in content
    assert "SVG 50 kVAr" in content
    assert "CT Set 1 (SVG)" in content
    assert "CT Set 2 (EM540)" in content
    assert "Anti-Islanding Relay (Ziehl UFR1001E)" in content
    assert "VICTRON Quattro 48/15000/200-100/100" in content
    assert "Cerbo GX + LV-Hub" in content
    assert "FV CC: 16.75 kWp" in content
    assert "FV CA: 31.12 kWp" in content


def test_svg_spanish_localization(tmp_path: Path, sample_quattro_ess_report: dict):
    sample_quattro_ess_report["language"] = "es"
    out_svg = tmp_path / "es_unifilar.svg"
    generate_unifilar_svg(sample_quattro_ess_report, str(out_svg))
    content = out_svg.read_text(encoding="utf-8")

    assert "ESQUEMA UNIFILAR BESS" in content
    assert "RED DISTRIBUIDORA" in content
    assert "Relé Anti-Isla (Ziehl UFR1001E)" in content
    assert "Grupo Electrógeno (AC-In 2)" in content
    assert "Banco Pylontech UF5000 (26 mód.)" in content


def test_svg_offgrid_multiplus_omits_grid_and_svg(tmp_path: Path, sample_quattro_ess_report: dict):
    sample_quattro_ess_report["bess"]["model"] = "MultiPlus-II 48/5000/70-50"
    sample_quattro_ess_report["bess"]["is_grid_tied"] = False
    sample_quattro_ess_report["bess"]["svg_kvar"] = 0
    sample_quattro_ess_report["bess"]["lv_hub_needed"] = False
    sample_quattro_ess_report["solar_pv"] = None

    out_svg = tmp_path / "offgrid_unifilar.svg"
    generate_unifilar_svg(sample_quattro_ess_report, str(out_svg))
    content = out_svg.read_text(encoding="utf-8")

    assert "OFF-GRID / ISLA" in content
    assert "UTILITY GRID" not in content
    assert "Ziehl UFR1001E" not in content
    assert "SVG" not in content
    assert "Cerbo GX (BMS-Can)" in content


def test_png_rendering_if_weasyprint_installed(tmp_path: Path, sample_quattro_ess_report: dict):
    pytest.importorskip("weasyprint")
    out_png = tmp_path / "test_unifilar.png"
    result_path = generate_unifilar_png(sample_quattro_ess_report, str(out_png))

    assert Path(result_path).exists()
    raw = out_png.read_bytes()
    # Check standard PNG magic bytes header
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(raw) > 5000
