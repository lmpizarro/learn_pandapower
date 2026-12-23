# Victron + Pylontech UF5000 BESS Engineering Sizing Package

Modular Python CLI toolkit for sizing commercial and industrial **Victron Energy (Quattro / MultiPlus-II)** + **Pylontech UF5000** Battery Energy Storage Systems (BESS), **Static VAR Generators (SVG)**, **Solar PV arrays**, **IEC 60364 / AEA 90364** conductors, DC busbars, protective devices, and **AC/DC short-circuit fault current ($I_{cc}$ / $I_{cu}$) & selectivity** audits.

## Project Structure

- `main.py` — Entry-point CLI orchestrator that runs all sizing and protection audit stages and exports `bess_design_report.json`.
- `bess_selector.py` — Interactive BESS + SVG wizard enforcing Victron VE.Bus uniform unit rules, grid-tied ESS vs. off-grid parallel limits, Pylontech 1C discharge & LV-Hub thresholds, and kVAr reactive power compensation sizing.
- `solar_pv_sizing.py` — Standalone Solar PV module supporting Hybrid, 100% DC-coupled (SmartSolar MPPT RS 450/100), and 100% AC-coupled topologies, enforcing Victron's 1:1 AC-Out-1 rule and BMS charge current caps.
- `protection_and_conductors.py` — IEC 60364-5-52 / AEA 90364-5-52 (IRAM 2178-1 XLPE 90 °C Cu) conductor ampacity and voltage-drop solver, DIN 43671 copper busbar selector, and AC/DC breaker and fuse schedule generator.
- `short_circuit_and_selectivity.py` — AC and DC prospective short-circuit fault current ($I_{cc}$), breaking capacity ($I_{cu}$ / $I_{cn}$), and upstream-to-downstream selectivity verification module.

---

## Short-Circuit Fault Current ($I_{cc}$ / $I_{cu}$) & Selectivity Extension

The `short_circuit_and_selectivity.py` module performs an automated protection coordination audit aligned with **IEC 60909**, **IEC 60947-2**, **IEC 60898-1**, **IEC 61660**, and **AEA 90364-4-43**:

### 1. AC Prospective Fault Current ($I_{cc}$) & Breaking Capacity ($I_{cu}$ / $I_{cn}$)
- **Grid + Inverter Contribution:** Models the upstream utility distribution transformer ($S_n$ in kVA, $u_{cc}\%$) and main copper feeder impedance at $20\,^\circ\text{C}$ ($c_{\max} = 1.05$) combined with the parallel Victron inverter fault current contribution ($\approx 2 \times I_n$ during the first $<20\,\text{ms}$).
- **Breaker Rating Verification:** Computes the prospective symmetrical short-circuit current ($I_{k3}$ / $I_{k1}$) at both the **Main BESS AC Collector Bus** and the **Individual Inverter Branch Breakers**, selecting the next standard IEC breaking capacity tier (`10 kA` up to `100 kA` $I_{cu}$ / $I_{cn}$).

### 2. AC Selectivity (Discrimination) & Off-Grid Magnetic Trip Check
- **Main MCCB vs. Branch MCB Coordination:** Evaluates the nominal current ratio ($I_{n,\text{main}} / I_{n,\text{branch}}$) between the main collector MCCB and per-inverter branch MCBs. Flags when an electronic trip unit (LSI) with a short-time delay ($t_{sd} \approx 60\text{--}100\,\text{ms}$) is required so downstream faults clear without tripping the entire BESS cluster.
- **Islanded (Off-Grid) Fault Clearing:** Calculates the available fault current when operating disconnected from the utility grid (inverter source only) and alerts the installer to specify **Curve B** MCBs ($3\text{--}5 \times I_n$) on final `AC-Out-1` load circuits where Curve C magnetic trips ($5\text{--}10 \times I_n$) may fail to trip instantaneously.

### 3. 48 V DC Busbar Fault Current & Fuse Selectivity
- **Parallel LFP Bank Fault Level:** Computes the prospective bolted fault current on the 48 V DC busbar across parallel Pylontech UF5000 modules (accounting for internal module/BMS resistance and peak discharge saturation).
- **High-Rupturing DC Fuse Selection:** Selects the required DC fuse interrupting rating (`NH00 / NH2 gG DC` at $\ge 25\text{--}50\,\text{kA}$ or `Class-T / aR` up to $100\text{--}200\,\text{kA}$) and verifies that parallel healthy battery modules clear a single faulted module's `125 A` fuse in $<5\,\text{ms}$ without nuisance tripping healthy strings.

---

## Quick Start

Requires **Python 3.10+** (standard library only — zero external dependencies).

```bash
python main.py
```

### Example Programmatic Usage

```python
from bess_selector import select_victron_pylontech_bess
from protection_and_conductors import size_conductors_and_protections
from short_circuit_and_selectivity import evaluate_ac_short_circuit_and_selectivity, evaluate_dc_short_circuit_and_selectivity

bess = select_victron_pylontech_bess()
prot = size_conductors_and_protections(bess)

ac_audit = evaluate_ac_short_circuit_and_selectivity(
    bess_config=bess,
    protection_config=prot,
    transformer_kva=630.0,
    transformer_ucc_pct=4.5,
    upstream_feeder_m=20.0,
    upstream_section_mm2=150.0,
)
dc_audit = evaluate_dc_short_circuit_and_selectivity(bess_config=bess)
```

## comands to run
``` sh
docker rm -f bess-sizer
docker run -d -p 8501:8501 --name bess-sizer victron-bess-sizer
```

after that
``` sh
docker logs bess-sizer
docker ps
```


``` sh
podman rm -f bess-sizer
podman run -d \
  --name bess-sizer \
  -p 127.0.0.1:8501:8501 \
  victron-bess-sizer \
  streamlit run app.py \
    --server.port=8501 \
    --server.address=0.0.0.0 \
    --server.headless=true \
    --server.enableCORS=false \
    --server.enableXsrfProtection=false
```

## with docker-compose
``` sh
podman compose up -d --build
```

or 
``` sh
docker compose up -d --build
```


## restart 
``` sh
podman stop bess-sizer
podman rm bess-sizer
podman build -t victron-bess-sizer .
podman run -d --name bess-sizer -p 8501:8501 victron-bess-sizer
```



## test
``` sh
pytest -v test_bess_suite.py
```
