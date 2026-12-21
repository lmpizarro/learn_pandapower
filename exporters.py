import xml.etree.ElementTree as ET
from xml.dom import minidom
import pandapower as pp

def export_net_to_mxgraph_xml(net: pp.pandapowerNet, filepath: str = "images/hybrid_sld.xml") -> str:
    """Export a pandapowerNet into an mxGraph / draw.io / Electrisim XML SLD."""
    mxfile = ET.Element("mxfile", host="app.diagrams.net", type="device")
    diagram = ET.SubElement(mxfile, "diagram", id="electrisim-sld", name="5-Bus Hybrid PV + BESS")
    model = ET.SubElement(
        diagram, "mxGraphModel", dx="1200", dy="800", grid="1", gridSize="10",
        guides="1", tooltips="1", connect="1", arrows="1", fold="1", page="1",
        pageScale="1", pageWidth="1169", pageHeight="827",
    )
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", id="0")
    ET.SubElement(root, "mxCell", id="1", parent="0")

    cell_id = 2
    def next_id() -> str:
        nonlocal cell_id
        cid = str(cell_id)
        cell_id += 1
        return cid

    # Auto-layout coordinates (x, y) per bus
    bus_coords: dict[int, tuple[int, int]] = {}
    mv_buses = [int(idx) for idx, row in net.bus.iterrows() if row["vn_kv"] >= 1.0]
    lv_buses = [int(idx) for idx, row in net.bus.iterrows() if row["vn_kv"] < 1.0]

    for i, b_idx in enumerate(mv_buses):
        bus_coords[b_idx] = (240 + i * 260, 440)
    for b_idx in lv_buses:
        trafo_row = net.trafo[net.trafo["lv_bus"] == b_idx]
        if not trafo_row.empty:
            hv_idx = int(trafo_row.iloc[0]["hv_bus"])
            hx, hy = bus_coords.get(hv_idx, (500, 440))
            is_gen_bus = (not net.sgen[net.sgen["bus"] == b_idx].empty) or (not net.storage[net.storage["bus"] == b_idx].empty)
            bus_coords[b_idx] = (hx, hy - 220) if is_gen_bus else (hx + 240, hy)
        else:
            bus_coords[b_idx] = (980, 440)

    bus_cell_ids: dict[int, str] = {}

    # 1. Buses (Vertical Busbars)
    for b_idx, row in net.bus.iterrows():
        bid = next_id()
        bus_cell_ids[int(b_idx)] = bid
        x, y = bus_coords[int(b_idx)]
        is_horizontal = (int(b_idx) in lv_buses) and (y < 440)
        style = (
            "shape=line;strokeWidth=4;fillColor=#000000;strokeColor=#000000;"
            "perimeter=backbonePerimeter;backboneSize=20;fontStyle=1;"
            + ("verticalLabelPosition=right;align=left;" if is_horizontal else "direction=south;verticalLabelPosition=bottom;verticalAlign=top;")
        )
        obj = ET.SubElement(
            root, "object", id=bid, label=f"{row['name']} ({row['vn_kv']} kV)",
            elementType="Bus", name=str(row["name"]), vn_kv=str(row["vn_kv"])
        )
        cell = ET.SubElement(obj, "mxCell", style=style, vertex="1", parent="1")
        if is_horizontal:
            ET.SubElement(cell, "mxGeometry", x=str(x - 50), y=str(y), width="100", height="10", **{"as": "geometry"})
        else:
            ET.SubElement(cell, "mxGeometry", x=str(x), y=str(y - 40), width="10", height="80", **{"as": "geometry"})

    # 2. External Grid
    for idx, row in net.ext_grid.iterrows():
        eid = next_id()
        b_cell = bus_cell_ids[int(row["bus"])]
        bx, by = bus_coords[int(row["bus"])]
        obj = ET.SubElement(
            root, "object", id=eid, label=f"{row['name']}\nVm={row['vm_pu']} pu",
            elementType="External Grid", name=str(row["name"]), vm_pu=str(row["vm_pu"])
        )
        cell = ET.SubElement(
            obj, "mxCell",
            style="shape=mxgraph.electrical.signal_sources.source;aspect=fixed;strokeWidth=2;verticalLabelPosition=top;verticalAlign=bottom;",
            vertex="1", parent="1"
        )
        ET.SubElement(cell, "mxGeometry", x=str(bx - 120), y=str(by - 25), width="50", height="50", **{"as": "geometry"})
        e = ET.SubElement(root, "mxCell", id=next_id(), edge="1", parent="1", source=eid, target=b_cell, style="strokeWidth=2;endArrow=none;")
        ET.SubElement(e, "mxGeometry", relative="1", **{"as": "geometry"})

    # 3. Lines
    for idx, row in net.line.iterrows():
        lid = next_id()
        src = bus_cell_ids[int(row["from_bus"])]
        dst = bus_cell_ids[int(row["to_bus"])]
        obj = ET.SubElement(
            root, "object", id=lid, label=f"{row['name']}\n{row['length_km']} km ({row['std_type']})",
            elementType="Line", name=str(row["name"]), length_km=str(row["length_km"]), std_type=str(row["std_type"])
        )
        edge = ET.SubElement(obj, "mxCell", edge="1", parent="1", source=src, target=dst, style="strokeWidth=2;strokeColor=#000000;endArrow=none;")
        ET.SubElement(edge, "mxGeometry", relative="1", **{"as": "geometry"})

    # 4. Two-Winding Transformers
    for idx, row in net.trafo.iterrows():
        tid = next_id()
        hv_cell = bus_cell_ids[int(row["hv_bus"])]
        lv_cell = bus_cell_ids[int(row["lv_bus"])]
        hx, hy = bus_coords[int(row["hv_bus"])]
        lx, ly = bus_coords[int(row["lv_bus"])]
        mx, my = (hx + lx) // 2, (hy + ly) // 2
        is_vertical = (hx == lx)
        t_style = (
            "shape=mxgraph.electrical.inductors.transformer_1;aspect=fixed;strokeWidth=2;"
            + ("direction=north;verticalLabelPosition=right;align=left;" if is_vertical else "verticalLabelPosition=bottom;verticalAlign=top;")
        )
        obj = ET.SubElement(
            root, "object", id=tid,
            label=f"{row['name']}\n{row['sn_mva']} MVA | uk={row['vk_percent']}% | {row['vector_group']}",
            elementType="Transformer", name=str(row["name"]),
            sn_mva=str(row["sn_mva"]), vn_hv_kv=str(row["vn_hv_kv"]), vn_lv_kv=str(row["vn_lv_kv"]),
            vk_percent=str(row["vk_percent"]), vkr_percent=str(row["vkr_percent"]),
            pfe_kw=str(row["pfe_kw"]), i0_percent=str(row["i0_percent"]),
            vector_group=str(row["vector_group"]), shift_degree=str(row["shift_degree"])
        )
        cell = ET.SubElement(obj, "mxCell", style=t_style, vertex="1", parent="1")
        ET.SubElement(cell, "mxGeometry", x=str(mx - 25), y=str(my - 25), width="50", height="50", **{"as": "geometry"})

        for target_cell in (hv_cell, lv_cell):
            e = ET.SubElement(root, "mxCell", id=next_id(), edge="1", parent="1", source=tid, target=target_cell, style="strokeWidth=2;endArrow=none;")
            ET.SubElement(e, "mxGeometry", relative="1", **{"as": "geometry"})

    # 5. Static Generators (Solar PV)
    for idx, row in net.sgen.iterrows():
        sid = next_id()
        b_cell = bus_cell_ids[int(row["bus"])]
        bx, by = bus_coords[int(row["bus"])]
        obj = ET.SubElement(
            root, "object", id=sid, label=f"{row['name']} ({row['type']})\nP={row['p_mw']} MW",
            elementType="Static Generator", name=str(row["name"]),
            p_mw=str(row["p_mw"]), q_mvar=str(row["q_mvar"]), type=str(row["type"])
        )
        cell = ET.SubElement(
            obj, "mxCell",
            style="shape=mxgraph.electrical.opto_electronics.solar_cell;aspect=fixed;strokeWidth=2;verticalLabelPosition=top;verticalAlign=bottom;",
            vertex="1", parent="1"
        )
        ET.SubElement(cell, "mxGeometry", x=str(bx - 75), y=str(by - 110), width="50", height="50", **{"as": "geometry"})
        e = ET.SubElement(root, "mxCell", id=next_id(), edge="1", parent="1", source=sid, target=b_cell, style="strokeWidth=2;endArrow=none;")
        ET.SubElement(e, "mxGeometry", relative="1", **{"as": "geometry"})

    # 6. Storage (BESS)
    for idx, row in net.storage.iterrows():
        bid = next_id()
        b_cell = bus_cell_ids[int(row["bus"])]
        bx, by = bus_coords[int(row["bus"])]
        obj = ET.SubElement(
            root, "object", id=bid, label=f"{row['name']}\n{row['max_p_mw']} MW / {row['max_e_mwh']} MWh",
            elementType="Storage", name=str(row["name"]),
            p_mw=str(row["p_mw"]), max_e_mwh=str(row["max_e_mwh"]),
            soc_percent=str(row["soc_percent"]), max_p_mw=str(row["max_p_mw"]), min_p_mw=str(row["min_p_mw"])
        )
        cell = ET.SubElement(
            obj, "mxCell",
            style="shape=mxgraph.electrical.misc.accumulator;aspect=fixed;strokeWidth=2;verticalLabelPosition=top;verticalAlign=bottom;",
            vertex="1", parent="1"
        )
        ET.SubElement(cell, "mxGeometry", x=str(bx + 25), y=str(by - 110), width="50", height="50", **{"as": "geometry"})
        e = ET.SubElement(root, "mxCell", id=next_id(), edge="1", parent="1", source=bid, target=b_cell, style="strokeWidth=2;endArrow=none;")
        ET.SubElement(e, "mxGeometry", relative="1", **{"as": "geometry"})

    # 7. Loads
    for idx, row in net.load.iterrows():
        ld_id = next_id()
        b_cell = bus_cell_ids[int(row["bus"])]
        bx, by = bus_coords[int(row["bus"])]
        obj = ET.SubElement(
            root, "object", id=ld_id, label=f"{row['name']}\nP={row['p_mw']} MW, Q={row['q_mvar']} Mvar",
            elementType="Load", name=str(row["name"]), p_mw=str(row["p_mw"]), q_mvar=str(row["q_mvar"])
        )
        cell = ET.SubElement(
            obj, "mxCell",
            style="shape=triangle;direction=south;fillColor=#000000;strokeColor=#000000;verticalLabelPosition=bottom;verticalAlign=top;",
            vertex="1", parent="1"
        )
        ET.SubElement(cell, "mxGeometry", x=str(bx + 70), y=str(by - 15), width="30", height="30", **{"as": "geometry"})
        e = ET.SubElement(root, "mxCell", id=next_id(), edge="1", parent="1", source=b_cell, target=ld_id, style="strokeWidth=2;endArrow=none;")
        ET.SubElement(e, "mxGeometry", relative="1", **{"as": "geometry"})

    pretty_xml = minidom.parseString(ET.tostring(mxfile, encoding="utf-8")).toprettyxml(indent="  ")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(pretty_xml)
    return filepath
