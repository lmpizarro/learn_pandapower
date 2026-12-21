# learn_pandapower

## done with the help of [google gemini](https://gemini.google.com/)

this is a demo only about [pandapower](https://www.pandapower.org/) capabilities
[github pandapower](https://github.com/e2nIEE/pandapower)

by no means is a real electrical engineering system

## Refs
[Electrisim](https://electrisim.com/), Electrisim [github](https://github.com/electrisim)



## BESS Operating Mode State Machine & EMS / Modbus TCP Interface

The custom controller (`LoadFollowingTOUBESSController` in `controller.py`) implements a deterministic 4-state Time-of-Use (TOU) dispatch algorithm aligned with Argentine large-user tariff periods (**Valle / Resto / Pico**), paired with continuous four-quadrant Static Var Generator (SVG) reactive power compensation.

### 1. Operating Mode State Machine

| State | Time Window | Entry Condition | Active Power Setpoint ($P_{\text{BESS}}$) | Reactive Power Setpoint ($Q_{\text{BESS}}$) | Exit / Guard Condition |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Mode 1: Off-Peak Grid Charge** (*Valle*) | `01:00 – 05:00` | $\text{SoC} < 50.0\%$ | Charge up to $+0.12\text{ MW}$ from `13.2 kV` grid | Compensate load $Q$ within $\sqrt{S_{\text{rated}}^2 - P_{\text{BESS}}^2}$ | $\text{SoC} \ge 50.0\%$ or `t >= 05:00` |
| **Mode 2: Peak Shaving** (*Pico*) | `18:00 – 23:00` | $(P_{\text{load}} - P_{\text{PV}}) > 0.48\text{ MW}$ | Discharge $-\min(0.25, P_{\text{net}} - 0.48)\text{ MW}$ | Compensate load $Q$ within remaining kVA headroom | $\text{SoC} \le 10.0\%$ or `t >= 23:00` |
| **Mode 3: Solar Peak Clipping** (*Resto*) | `06:30 – 16:00` | $P_{\text{PV}} > 0.16\text{ MW}$ | Charge $+(P_{\text{PV}} - 0.16)\text{ MW}$ up to $+0.25\text{ MW}$ | Compensate load $Q$ within remaining kVA headroom | $\text{SoC} \ge 90.0\%$ or $P_{\text{PV}} \le 0.16\text{ MW}$ |
| **Mode 4: Standby / Hold SoC** | `16:00 – 18:00` & `23:00 – 01:00` | Default / Afternoon reserve hold | $0.00\text{ MW}$ (preserves charge for *Pico* window) | Full $0.25\text{ Mvar}$ SVG reactive compensation | Entry into Mode 1, 2, or 3 |

*(Note: Active power follows the `pandapower` load sign convention: $+P$ = charging, $-P$ = discharging, and $-Q$ = capacitive injection.)*

---

### 2. EMS / PCS Modbus TCP Register Map (SunSpec / Field Commissioning Reference)

To deploy the `controller.py` dispatch logic onto a physical `250 kW / 270 kVA` (`0.4 kV`, `50 Hz`) commercial PCS, the local Energy Management System (EMS) exchanges telemetry and setpoints over **Modbus TCP** using the following register map:

| Register (4xxxx) | Access | Parameter Name | Data Type | Scale / Unit | `pandapower` Variable Mapping |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **40001** | Read | `BESS_State_Of_Charge` | `UINT16` | `0.1 %` | `net.storage.at[idx, "soc_percent"]` |
| **40002** | Read | `BESS_State_Of_Health` | `UINT16` | `0.1 %` | `soh_pct` (`100.0%` Yr 1 → `85.0%` Yr 10) |
| **40003** | Read | `PCS_Active_Power_Meas` | `INT16` | `0.1 kW` | `net.res_storage.at[idx, "p_mw"] * 1000` |
| **40004** | Read | `PCS_Reactive_Power_Meas` | `INT16` | `0.1 kVAr` | `net.res_storage.at[idx, "q_mvar"] * 1000` |
| **40005** | Read | `AC_Bus_Voltage_LL` | `UINT16` | `0.1 V` | `net.res_bus.at[n_pv_inv, "vm_pu"] * 400.0` |
| **40006** | Read | `PCS_Fault_Status_Word` | `UINT16` | Bitmask | `net.storage.at[idx, "in_service"]` |
| **40101** | Write | `EMS_Operating_Mode` | `UINT16` | Enum (`1–4`) | `Mode 1..4` in `control_step()` |
| **40102** | Write | `EMS_Active_Power_Ref` | `INT16` | `0.1 kW` | `net.storage.at[idx, "p_mw"] * 1000` (`±250 kW`) |
| **40103** | Write | `EMS_Reactive_Power_Ref` | `INT16` | `0.1 kVAr` | `net.storage.at[idx, "q_mvar"] * 1000` (`±250 kVAr`) |
| **40104** | Write | `EMS_Heartbeat_Watchdog` | `UINT16` | Counter (`1 s`) | Reverts PCS to `0 kW` safe standby on timeout |

### Commercial C&I BESS Examples Under 1,000 kWh

| Manufacturer & Model | Modular Capacity | Inverter (PCS) Rating | Reactive Power & Grid Support Capabilities |
| :--- | :--- | :--- | :--- |
| **Huawei LUNA2000-200KWH-2H1** | 200 kWh per cabinet (3–4 units = **600–800 kWh**) | 100 kW per cabinet (300–400 kW parallel) | Full four-quadrant P/Q control; power factor adjustable **0.8 leading to 0.8 lagging**; operates as an active VAR compensator even at 0 kW active power. |
| **Sungrow PowerStack (ST225kWh / ST500)** | **225 kWh to 896 kWh** configurations | 100 kW to 250 kW integrated PCS | Built-in **Static Var Generator (SVG)** mode, Volt-VAr droop, and fixed Q/PF dispatch via Modbus TCP/SunSpec. |
| **BYD C&I (Chess Plus / Cube-T28)** | **233 kWh to 932 kWh** modular LFP racks | 100 kW to 250 kW bidirectional PCS | Four-quadrant reactive power injection/absorption within the inverter kVA circle; compliant with IEC 62109 and IEEE 1547. |
| **Sinexcel / Dynapower 250 kW PCS + LFP Rack** | Custom **500 kWh to 800 kWh** LFP battery bank | **250 kW / 275 kVA** standalone PCS | Exact nameplate match to your `pandapower` model (`0.25 MW / 0.27 MVA`); supports real-time power-factor correction ($\cos\phi \ge 0.99$). |

