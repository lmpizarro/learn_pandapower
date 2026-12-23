"""IEC 60617 / AEA 90364 Single-Line (Unifilar) SVG & PNG Diagram Generator for Victron + Pylontech BESS."""

from pathlib import Path
from xml.sax.saxutils import escape


def generate_unifilar_svg(report: dict, output_path: str = "bess_unifilar_iec60617.svg") -> str:
    """Generates an IEC 60617 / AEA 90364 single-line diagram (SVG) from the BESS sizing report."""
    lang = report.get("language", "en")
    is_es = lang == "es"

    bess = report["bess"]
    pv = report.get("solar_pv")
    prot = report.get("protection_and_conductors", {})
    sc = report.get("short_circuit_and_selectivity", {})
    ac_sc = sc.get("ac_short_circuit", {})
    dc_sc = sc.get("dc_short_circuit", {})

    phases = bess["phases"]
    u_phase = bess["units_per_phase"]
    u_total = bess["total_units"]
    model = bess["model"]
    is_quattro = model.startswith("Quattro")
    is_grid = bess["is_grid_tied"]
    svg_kvar = bess.get("svg_kvar", 0)
    modules = bess["uf5000_modules"]
    lv_hub = bess.get("lv_hub_needed", False)

    dc_bus_spec = prot.get("dc_busbar", {}).get("busbar_spec", "Cu Busbar")
    main_brk = prot.get("ac_main_collector", {}).get("breaker", "Main MCCB")
    main_cbl = prot.get("ac_main_collector", {}).get("cable", "AC Feeder")
    inv_dc_fuse = prot.get("inverter_dc_feeder", {}).get("per_unit_fuse", "DC Fuse")
    inv_dc_cbl = prot.get("inverter_dc_feeder", {}).get("per_unit_cable", "DC Cable")
    ac_icc_ka = ac_sc.get("ik_main_bus_total_ka", "-")
    ac_icu_ka = ac_sc.get("recommended_main_mccb_icu_ka", "-")
    dc_icc_ka = dc_sc.get("ik_dc_busbar_ka", "-")

    L = {
        "title": (
            "ESQUEMA UNIFILAR BESS — NORMA IEC 60617 / AEA 90364"
            if is_es else
            "BESS SINGLE-LINE DIAGRAM — IEC 60617 / AEA 90364"
        ),
        "subtitle": (
            f"{bess['system_kva']} kVA / {bess['system_kw']} kW | {phases}F ({'380/400V' if phases == 3 else '230V'}, 50Hz) | "
            f"{u_total}× {model} | {modules}× Pylontech UF5000 ({bess['usable_kwh']} kWh útiles)"
            if is_es else
            f"{bess['system_kva']} kVA / {bess['system_kw']} kW | {phases}Ph ({'380/400V' if phases == 3 else '230V'}, 50Hz) | "
            f"{u_total}× {model} | {modules}× Pylontech UF5000 ({bess['usable_kwh']} kWh usable)"
        ),
        "grid": "RED DISTRIBUIDORA" if is_es else "UTILITY GRID",
        "meter": "Medidor Bidireccional" if is_es else "Bidirectional Meter",
        "ct_svg": "TI Set 1 (SVG)" if is_es else "CT Set 1 (SVG)",
        "ct_em540": "TI Set 2 (EM540)" if is_es else "CT Set 2 (EM540)",
        "svg_title": f"SVG {svg_kvar} kVAr" if svg_kvar else ("Sin SVG" if is_es else "No SVG"),
        "svg_sub": "Compensación Reactiva" if is_es else "Reactive Compensation",
        "anti_isl": "Relé Anti-Isla (Ziehl UFR1001E)" if is_es else "Anti-Islanding Relay (Ziehl UFR1001E)",
        "contactor": "+ Contactor 4P" if is_es else "+ 4P Contactor",
        "main_mccb": "Interruptor Gral. CA" if is_es else "Main AC Collector MCCB",
        "rcd": "ID Tipo B 300mA" if is_es else "Type B RCD 300mA",
        "inv_cluster": f"Clúster Inversores ({u_phase}/fase)" if is_es else f"Inverter Cluster ({u_phase}/phase)",
        "gen": "Grupo Electrógeno (AC-In 2)" if is_es else "Backup Generator (AC-In 2)",
        "ac_out1": "AC-Out 1: Cargas Críticas (UPS <20ms)" if is_es else "AC-Out 1: Critical Loads (UPS <20ms)",
        "ac_out2": "AC-Out 2: Cargas No Esenciales" if is_es else "AC-Out 2: Non-Essential Loads",
        "dc_bus": f"BARRAS CC 48V (+ / -) — {dc_bus_spec} | Icc = {dc_icc_ka} kA" if is_es else f"48V DC BUSBARS (+ / -) — {dc_bus_spec} | Icc = {dc_icc_ka} kA",
        "bat_bank": f"Banco Pylontech UF5000 ({modules} mód.)" if is_es else f"Pylontech UF5000 Bank ({modules} mod.)",
        "bat_sub": f"{bess['nominal_kwh']} kWh nom. | Fusibles 125A gG/Clase-T" if is_es else f"{bess['nominal_kwh']} kWh nom. | 125A gG/Class-T Fuses",
        "ctrl": "Cerbo GX + LV-Hub" if lv_hub else "Cerbo GX (BMS-Can)",
        "pv_dc": f"FV CC: {pv['dc_coupled_kwp']} kWp ({pv['mppt_rs_450_100_units']}× MPPT RS)" if pv and pv.get("dc_coupled_kwp") else "",
        "pv_ac": f"FV CA: {pv['ac_coupled_kwp']} kWp (On-Grid)" if pv and pv.get("ac_coupled_kwp") else "",
        "legend_ac": "Línea CA (380/400V o 230V)" if is_es else "AC Power Bus (380/400V or 230V)",
        "legend_dc": "Barra / Cableado CC (48V)" if is_es else "DC Busbar / Cabling (48V)",
        "legend_com": "Control / Medición / BMS-Can" if is_es else "Control / Metering / BMS-Can",
    }

    W, H = 1400, 920
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        "<defs>",
        '  <style>',
        '    .title { font: bold 18px DejaVu Sans, Arial, sans-serif; fill: #0f172a; }',
        '    .subtitle { font: 12px DejaVu Sans, Arial, sans-serif; fill: #334155; }',
        '    .lbl-bold { font: bold 11px DejaVu Sans, Arial, sans-serif; fill: #0f172a; }',
        '    .lbl { font: 10px DejaVu Sans, Arial, sans-serif; fill: #1e293b; }',
        '    .lbl-sm { font: 9px DejaVu Sans, Arial, sans-serif; fill: #475569; }',
        '    .lbl-dc { font: bold 11px DejaVu Sans, Arial, sans-serif; fill: #9a3412; }',
        '    .lbl-com { font: 9.5px DejaVu Sans, Arial, sans-serif; fill: #15803d; }',
        '    .ac-line { stroke: #1d4ed8; stroke-width: 2.6; fill: none; }',
        '    .ac-thin { stroke: #1d4ed8; stroke-width: 1.8; fill: none; }',
        '    .dc-pos { stroke: #dc2626; stroke-width: 3.5; fill: none; }',
        '    .dc-neg { stroke: #1e293b; stroke-width: 3.5; fill: none; }',
        '    .dc-thin { stroke: #dc2626; stroke-width: 2.0; fill: none; }',
        '    .com-line { stroke: #16a34a; stroke-width: 1.5; stroke-dasharray: 5,4; fill: none; }',
        '    .box-ac { fill: #eff6ff; stroke: #1d4ed8; stroke-width: 2; rx: 6; }',
        '    .box-dc { fill: #fff7ed; stroke: #c2410c; stroke-width: 2; rx: 6; }',
        '    .box-svg { fill: #f5f3ff; stroke: #6d28d9; stroke-width: 2; rx: 6; }',
        '    .box-ctrl { fill: #f0fdf4; stroke: #15803d; stroke-width: 1.8; rx: 6; }',
        '    .box-warn { fill: #fefce8; stroke: #ca8a04; stroke-width: 1.8; rx: 5; }',
        '  </style>',
        "</defs>",
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>',
        f'<rect x="14" y="14" width="{W-28}" height="{H-28}" fill="none" stroke="#94a3b8" stroke-width="1.5"/>',
        f'<rect x="14" y="14" width="{W-28}" height="58" fill="#f8fafc" stroke="#94a3b8" stroke-width="1.2"/>',
        f'<text x="30" y="38" class="title">{escape(L["title"])}</text>',
        f'<text x="30" y="58" class="subtitle">{escape(L["subtitle"])}</text>',
        f'<text x="{W-30}" y="38" text-anchor="end" class="lbl-bold">Icc CA: {ac_icc_ka} kA | Icu: {ac_icu_ka} kA</text>',
        f'<text x="{W-30}" y="58" text-anchor="end" class="lbl-sm">AEA 90364-5-52 / IEC 60617</text>',
    ]

    def draw_breaker(cx: float, cy: float, vertical: bool = True, label: str = "", sublabel: str = ""):
        if vertical:
            parts.append(f'<line x1="{cx}" y1="{cy-18}" x2="{cx-10}" y2="{cy+12}" class="ac-thin"/>')
            parts.append(f'<line x1="{cx-5}" y1="{cy-22}" x2="{cx+5}" y2="{cy-12}" class="ac-thin"/>')
            parts.append(f'<line x1="{cx+5}" y1="{cy-22}" x2="{cx-5}" y2="{cy-12}" class="ac-thin"/>')
            if label:
                parts.append(f'<text x="{cx+14}" y="{cy-4}" class="lbl-bold">{escape(label)}</text>')
            if sublabel:
                parts.append(f'<text x="{cx+14}" y="{cy+9}" class="lbl-sm">{escape(sublabel)}</text>')
        else:
            parts.append(f'<line x1="{cx-18}" y1="{cy}" x2="{cx+12}" y2="{cy-10}" class="ac-thin"/>')
            parts.append(f'<line x1="{cx-22}" y1="{cy-5}" x2="{cx-12}" y2="{cy+5}" class="ac-thin"/>')
            parts.append(f'<line x1="{cx-22}" y1="{cy+5}" x2="{cx-12}" y2="{cy-5}" class="ac-thin"/>')
            if label:
                parts.append(f'<text x="{cx}" y="{cy-18}" text-anchor="middle" class="lbl-bold">{escape(label)}</text>')
            if sublabel:
                parts.append(f'<text x="{cx}" y="{cy+20}" text-anchor="middle" class="lbl-sm">{escape(sublabel)}</text>')

    def draw_fuse(cx: float, cy: float, label: str = ""):
        parts.append(f'<rect x="{cx-7}" y="{cy-16}" width="14" height="32" fill="#ffffff" stroke="#dc2626" stroke-width="1.8"/>')
        parts.append(f'<line x1="{cx}" y1="{cy-22}" x2="{cx}" y2="{cy+22}" class="dc-thin"/>')
        if label:
            parts.append(f'<text x="{cx+13}" y="{cy+4}" class="lbl-sm">{escape(label)}</text>')

    def draw_ct(cx: float, cy: float, label: str):
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="8" fill="none" stroke="#16a34a" stroke-width="2"/>')
        parts.append(f'<text x="{cx}" y="{cy-14}" text-anchor="middle" class="lbl-com">{escape(label)}</text>')

    def draw_phase_slashes(cx: float, cy: float, count: int):
        for i in range(count):
            offset = (i - (count - 1) / 2) * 5
            parts.append(f'<line x1="{cx+offset-4}" y1="{cy+6}" x2="{cx+offset+4}" y2="{cy-6}" class="ac-thin"/>')

    Y_AC = 210

    if is_grid:
        parts.append(f'<rect x="36" y="{Y_AC-32}" width="92" height="64" class="box-ac"/>')
        parts.append(f'<text x="82" y="{Y_AC-6}" text-anchor="middle" class="lbl-bold">{escape(L["grid"])}</text>')
        parts.append(f'<text x="82" y="{Y_AC+10}" text-anchor="middle" class="lbl-sm">{"380/400V 3F+N" if phases == 3 else "230V 1F+N"}</text>')
        parts.append(f'<line x1="128" y1="{Y_AC}" x2="185" y2="{Y_AC}" class="ac-line"/>')
        draw_phase_slashes(155, Y_AC, 4 if phases == 3 else 2)

        parts.append(f'<rect x="185" y="{Y_AC-24}" width="64" height="48" fill="#ffffff" stroke="#1d4ed8" stroke-width="2"/>')
        parts.append(f'<text x="217" y="{Y_AC-2}" text-anchor="middle" class="lbl-bold">kWh</text>')
        parts.append(f'<text x="217" y="{Y_AC+12}" text-anchor="middle" class="lbl-sm">BIDIR.</text>')
        parts.append(f'<text x="217" y="{Y_AC+38}" text-anchor="middle" class="lbl-sm">{escape(L["meter"])}</text>')
        parts.append(f'<line x1="249" y1="{Y_AC}" x2="430" y2="{Y_AC}" class="ac-line"/>')
    else:
        parts.append(f'<rect x="36" y="{Y_AC-28}" width="140" height="56" class="box-warn"/>')
        parts.append(f'<text x="106" y="{Y_AC-4}" text-anchor="middle" class="lbl-bold">OFF-GRID / ISLA</text>')
        parts.append(f'<text x="106" y="{Y_AC+12}" text-anchor="middle" class="lbl-sm">Sin Red Pública</text>')
        parts.append(f'<line x1="176" y1="{Y_AC}" x2="430" y2="{Y_AC}" class="ac-line"/>')

    if svg_kvar > 0 and phases == 3:
        draw_ct(285, Y_AC, L["ct_svg"])
        parts.append(f'<circle cx="335" cy="{Y_AC}" r="4" fill="#1d4ed8"/>')
        parts.append(f'<line x1="335" y1="{Y_AC}" x2="335" y2="275" class="ac-thin"/>')
        draw_breaker(335, 295, vertical=True, label=prot.get("svg_protection", {}).get("breaker", "MCCB SVG"))
        parts.append('<line x1="335" y1="312" x2="335" y2="345" class="ac-thin"/>')
        parts.append('<rect x="265" y="345" width="140" height="68" class="box-svg"/>')
        parts.append(f'<text x="335" y="370" text-anchor="middle" class="lbl-bold">{escape(L["svg_title"])}</text>')
        parts.append(f'<text x="335" y="386" text-anchor="middle" class="lbl-sm">{escape(L["svg_sub"])}</text>')
        parts.append('<text x="335" y="400" text-anchor="middle" class="lbl-sm">IGBT 3F 400V</text>')
        parts.append(f'<polyline points="285,{Y_AC+8} 285,378 265,378" class="com-line"/>')

    if is_grid:
        draw_ct(410, Y_AC, L["ct_em540"])
        parts.append('<rect x="372" y="102" width="76" height="44" class="box-ctrl"/>')
        parts.append('<text x="410" y="122" text-anchor="middle" class="lbl-bold">EM540</text>')
        parts.append('<text x="410" y="136" text-anchor="middle" class="lbl-com">Modbus RS485</text>')
        parts.append(f'<line x1="410" y1="{Y_AC-8}" x2="410" y2="146" class="com-line"/>')

    if is_grid and is_quattro:
        parts.append('<rect x="468" y="96" width="144" height="54" class="box-warn"/>')
        parts.append(f'<text x="540" y="116" text-anchor="middle" class="lbl-bold">{escape(L["anti_isl"])}</text>')
        parts.append(f'<text x="540" y="132" text-anchor="middle" class="lbl-sm">{escape(L["contactor"])} (IEC 62116)</text>')
        parts.append(f'<line x1="540" y1="150" x2="540" y2="{Y_AC-12}" class="com-line"/>')

    parts.append(f'<line x1="430" y1="{Y_AC}" x2="520" y2="{Y_AC}" class="ac-line"/>')
    draw_breaker(540, Y_AC, vertical=False, label=L["main_mccb"], sublabel=main_brk.split("(")[0].strip())
    parts.append(f'<line x1="555" y1="{Y_AC}" x2="660" y2="{Y_AC}" class="ac-line"/>')
    parts.append(f'<text x="608" y="{Y_AC+32}" text-anchor="middle" class="lbl-sm">{escape(L["rcd"])}</text>')
    parts.append(f'<text x="608" y="{Y_AC+45}" text-anchor="middle" class="lbl-sm">{escape(main_cbl[:32])}</text>')

    INV_X, INV_Y, INV_W, INV_H = 660, 155, 250, 175
    parts.append(f'<rect x="{INV_X}" y="{INV_Y}" width="{INV_W}" height="{INV_H}" class="box-ac"/>')
    parts.append(f'<text x="{INV_X + INV_W/2}" y="{INV_Y+24}" text-anchor="middle" class="lbl-bold">VICTRON {escape(model)}</text>')
    parts.append(f'<text x="{INV_X + INV_W/2}" y="{INV_Y+42}" text-anchor="middle" class="lbl">{escape(L["inv_cluster"])} — Total: {u_total}</text>')
    sym_x, sym_y = INV_X + INV_W/2 - 24, INV_Y + 62
    parts.append(f'<rect x="{sym_x}" y="{sym_y}" width="48" height="48" fill="#ffffff" stroke="#1d4ed8" stroke-width="1.8"/>')
    parts.append(f'<line x1="{sym_x}" y1="{sym_y+48}" x2="{sym_x+48}" y2="{sym_y}" class="ac-thin"/>')
    parts.append(f'<text x="{sym_x+12}" y="{sym_y+18}" class="lbl-bold">~</text>')
    parts.append(f'<text x="{sym_x+32}" y="{sym_y+40}" class="lbl-bold">=</text>')
    parts.append(f'<text x="{INV_X + INV_W/2}" y="{INV_Y+132}" text-anchor="middle" class="lbl-bold">{bess["system_kva"]} kVA / {bess["system_kw"]} kW (25°C)</text>')
    parts.append(f'<text x="{INV_X + INV_W/2}" y="{INV_Y+148}" text-anchor="middle" class="lbl-sm">Carga: {bess["max_charge_a"]} A | Desc.: {bess["max_discharge_a"]} A</text>')
    parts.append(f'<text x="{INV_X+8}" y="{Y_AC-6}" class="lbl-sm">AC-In 1</text>')

    if is_quattro:
        parts.append(f'<line x1="600" y1="295" x2="{INV_X}" y2="295" class="ac-thin"/>')
        parts.append(f'<text x="{INV_X+8}" y="289" class="lbl-sm">AC-In 2</text>')
        parts.append('<rect x="445" y="272" width="155" height="46" class="box-warn"/>')
        parts.append(f'<text x="522" y="292" text-anchor="middle" class="lbl-bold">{escape(L["gen"])}</text>')
        parts.append('<text x="522" y="308" text-anchor="middle" class="lbl-sm">ATS Nativo Quattro</text>')

    parts.append(f'<line x1="{INV_X+INV_W}" y1="205" x2="1080" y2="205" class="ac-line"/>')
    draw_phase_slashes(995, 205, 4 if phases == 3 else 2)
    parts.append(f'<text x="{INV_X+INV_W-8}" y="198" text-anchor="end" class="lbl-sm">AC-Out 1</text>')
    parts.append('<rect x="1080" y="178" width="275" height="52" class="box-ac"/>')
    parts.append(f'<text x="1217" y="201" text-anchor="middle" class="lbl-bold">{escape(L["ac_out1"])}</text>')
    parts.append(f'<text x="1217" y="217" text-anchor="middle" class="lbl-sm">{prot.get("ac_per_inverter", {}).get("breaker_ac_in_and_out", "")}</text>')

    parts.append(f'<line x1="{INV_X+INV_W}" y1="275" x2="1080" y2="275" class="ac-thin"/>')
    parts.append(f'<text x="{INV_X+INV_W-8}" y="268" text-anchor="end" class="lbl-sm">AC-Out 2</text>')
    parts.append('<rect x="1080" y="250" width="275" height="48" fill="#f8fafc" stroke="#64748b" stroke-width="1.6" rx="6"/>')
    parts.append(f'<text x="1217" y="272" text-anchor="middle" class="lbl-bold">{escape(L["ac_out2"])}</text>')
    parts.append('<text x="1217" y="287" text-anchor="middle" class="lbl-sm">Desconexión automática en corte</text>')

    if pv and pv.get("ac_coupled_kwp", 0) > 0:
        parts.append('<line x1="1010" y1="205" x2="1010" y2="132" class="ac-thin"/>')
        parts.append('<rect x="920" y="86" width="210" height="46" class="box-warn"/>')
        parts.append(f'<text x="1025" y="106" text-anchor="middle" class="lbl-bold">{escape(L["pv_ac"])}</text>')
        parts.append('<text x="1025" y="122" text-anchor="middle" class="lbl-sm">Regla 1:1 Victron (Frequency Shift)</text>')

    Y_DC_POS, Y_DC_NEG = 485, 502
    parts.append(f'<line x1="250" y1="{Y_DC_POS}" x2="1150" y2="{Y_DC_POS}" class="dc-pos"/>')
    parts.append(f'<line x1="250" y1="{Y_DC_NEG}" x2="1150" y2="{Y_DC_NEG}" class="dc-neg"/>')
    parts.append(f'<text x="242" y="{Y_DC_POS+4}" text-anchor="end" class="lbl-dc">+48V</text>')
    parts.append(f'<text x="242" y="{Y_DC_NEG+4}" text-anchor="end" class="lbl-bold">-48V</text>')
    parts.append(f'<text x="700" y="{Y_DC_POS-10}" text-anchor="middle" class="lbl-dc">{escape(L["dc_bus"])}</text>')

    INV_DC_X = INV_X + INV_W / 2
    parts.append(f'<line x1="{INV_DC_X}" y1="{INV_Y+INV_H}" x2="{INV_DC_X}" y2="{Y_DC_POS}" class="dc-thin"/>')
    draw_fuse(INV_DC_X, 405, label=f"{u_total}× {inv_dc_fuse.split('(')[0].strip()}")
    parts.append(f'<text x="{INV_DC_X+13}" y="422" class="lbl-sm">{escape(inv_dc_cbl.split("(")[0].strip())}</text>')

    BAT_X = 520
    parts.append(f'<line x1="{BAT_X}" y1="{Y_DC_POS}" x2="{BAT_X}" y2="625" class="dc-thin"/>')
    draw_fuse(BAT_X, 565, label=f"{modules}× 125A DC")
    parts.append('<rect x="370" y="625" width="300" height="84" class="box-dc"/>')
    parts.append(f'<text x="520" y="652" text-anchor="middle" class="lbl-dc">{escape(L["bat_bank"])}</text>')
    parts.append(f'<text x="520" y="670" text-anchor="middle" class="lbl">{escape(L["bat_sub"])}</text>')
    parts.append(f'<text x="520" y="688" text-anchor="middle" class="lbl-sm">{modules} pares × 25 mm² Cu (4 AWG) simétricos</text>')

    parts.append('<rect x="740" y="625" width="230" height="84" class="box-ctrl"/>')
    parts.append(f'<text x="855" y="652" text-anchor="middle" class="lbl-bold">{escape(L["ctrl"])}</text>')
    parts.append('<text x="855" y="670" text-anchor="middle" class="lbl-com">DVCC Activo | BMS-Can 500 kbps</text>')
    parts.append('<text x="855" y="688" text-anchor="middle" class="lbl-sm">VE.Bus + VRM Cloud Monitoring</text>')
    parts.append('<line x1="670" y1="667" x2="740" y2="667" class="com-line"/>')
    parts.append(f'<polyline points="855,625 855,540 940,540 940,240 {INV_X+INV_W},240" class="com-line"/>')
    if is_grid:
        parts.append('<polyline points="448,124 640,124 640,605 835,605 835,625" class="com-line"/>')

    if pv and pv.get("dc_coupled_kwp", 0) > 0:
        PV_X = 1100
        parts.append(f'<line x1="{PV_X}" y1="{Y_DC_POS}" x2="{PV_X}" y2="625" class="dc-thin"/>')
        draw_fuse(PV_X, 565, label=f"{pv['mppt_rs_450_100_units']}× 125A DC")
        parts.append('<rect x="995" y="625" width="240" height="84" class="box-dc"/>')
        parts.append(f'<text x="1115" y="652" text-anchor="middle" class="lbl-dc">{escape(L["pv_dc"])}</text>')
        parts.append(f'<text x="1115" y="670" text-anchor="middle" class="lbl">Carga Máx. MPPT: {pv["mppt_max_charge_a"]} A</text>')
        parts.append('<text x="1115" y="688" text-anchor="middle" class="lbl-sm">Fusibles gPV 1000VDC + DPS Tipo 2</text>')

    LEG_Y = H - 62
    parts.append(f'<rect x="36" y="{LEG_Y}" width="{W-72}" height="36" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>')
    parts.append(f'<line x1="56" y1="{LEG_Y+18}" x2="106" y2="{LEG_Y+18}" class="ac-line"/>')
    parts.append(f'<text x="114" y="{LEG_Y+22}" class="lbl">{escape(L["legend_ac"])}</text>')
    parts.append(f'<line x1="360" y1="{LEG_Y+18}" x2="410" y2="{LEG_Y+18}" class="dc-pos"/>')
    parts.append(f'<text x="418" y="{LEG_Y+22}" class="lbl">{escape(L["legend_dc"])}</text>')
    parts.append(f'<line x1="680" y1="{LEG_Y+18}" x2="730" y2="{LEG_Y+18}" class="com-line"/>')
    parts.append(f'<text x="738" y="{LEG_Y+22}" class="lbl">{escape(L["legend_com"])}</text>')
    parts.append(f'<text x="{W-52}" y="{LEG_Y+22}" text-anchor="end" class="lbl-sm">IEC 60617 / AEA 90364-7-712</text>')

    parts.append("</svg>")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    svg_text = "\n".join(parts)
    out.write_text(svg_text, encoding="utf-8")
    return str(out)


def generate_unifilar_png(report: dict, output_path: str = "bess_unifilar_iec60617.png") -> str:
    """Renders the IEC 60617 SVG single-line diagram to a high-DPI PNG via CairoSVG or WeasyPrint+PyMuPDF/pdftoppm."""
    import shutil
    import subprocess
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".svg", delete=False) as tmp_svg:
        svg_path = generate_unifilar_svg(report, tmp_svg.name)
    svg_bytes = Path(svg_path).read_bytes()

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    # 1. Try CairoSVG directly (cleanest vector-to-PNG rasterizer)
    try:
        import cairosvg
        cairosvg.svg2png(bytestring=svg_bytes, write_to=str(out), scale=1.5)
        return str(out)
    except ImportError:
        pass

    # 2. Fallback: Render 1-page PDF via WeasyPrint and convert via PyMuPDF (fitz) or pdftoppm
    from weasyprint import HTML

    svg_markup = svg_bytes.decode("utf-8")
    html_wrapper = f"""<!DOCTYPE html>
<html>
<head><style>@page {{ size: 1400px 920px; margin: 0; }} body {{ margin: 0; padding: 0; background: #fff; }}</style></head>
<body>{svg_markup}</body>
</html>"""

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_pdf:
        pdf_path = tmp_pdf.name
    HTML(string=html_wrapper).write_pdf(pdf_path)

    try:
        import fitz  # PyMuPDF
        doc = fitz.open(pdf_path)
        pix = doc[0].get_pixmap(dpi=150)
        pix.save(str(out))
        return str(out)
    except ImportError:
        pass

    if shutil.which("pdftoppm"):
        prefix = str(out.with_suffix(""))
        subprocess.run(["pdftoppm", "-png", "-r", "150", "-singlefile", pdf_path, prefix], check=True)
        return str(out)

    raise RuntimeError(
        "PNG rasterization requires 'cairosvg' (pip install cairosvg) or 'pymupdf' / 'pdftoppm'."
    )
