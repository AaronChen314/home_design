"""Clean quad-only Collada (.dae) and SketchUp Ruby (.rb) bridge exporter."""

from __future__ import annotations

from html import escape
from pathlib import Path

from hd.spatial.geom import item_polygon, wall_polygon
from hd.spatial.solver import ResolvedScene

QUAD_FACE_INDEX_SETS = [
    (0, 3, 2, 1),  # bottom (-Z)
    (4, 5, 6, 7),  # top (+Z)
    (0, 1, 5, 4),  # side 0
    (1, 2, 6, 5),  # side 1
    (2, 3, 7, 6),  # side 2
    (3, 0, 4, 7),  # side 3
]


def _quad_prism_geom_xml(geom_id: str, corners_xy: list[tuple[float, float]], z0: float, z1: float) -> str:
    """Emit a pure-quad 6-face Collada <geometry> block in millimeter coordinates."""
    pts = [(x, y, z0) for x, y in corners_xy[:4]] + [(x, y, z1) for x, y in corners_xy[:4]]
    pos_str = " ".join(f"{x:.2f} {y:.2f} {z:.2f}" for x, y, z in pts)
    p_indices = " ".join(str(idx) for quad in QUAD_FACE_INDEX_SETS for idx in quad)
    vcounts = "4 4 4 4 4 4"
    return (
        f'    <geometry id="{escape(geom_id)}" name="{escape(geom_id)}">\n'
        f'      <mesh>\n'
        f'        <source id="{escape(geom_id)}-pos">\n'
        f'          <float_array id="{escape(geom_id)}-pos-arr" count="24">{pos_str}</float_array>\n'
        f'          <technique_common><accessor source="#{escape(geom_id)}-pos-arr" count="8" stride="3">'
        f'<param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/>'
        f'</accessor></technique_common>\n'
        f'        </source>\n'
        f'        <vertices id="{escape(geom_id)}-vtx"><input semantic="POSITION" source="#{escape(geom_id)}-pos"/></vertices>\n'
        f'        <polylist count="6">\n'
        f'          <input semantic="VERTEX" source="#{escape(geom_id)}-vtx" offset="0"/>\n'
        f'          <vcount>{vcounts}</vcount>\n'
        f'          <p>{p_indices}</p>\n'
        f'        </polylist>\n'
        f'      </mesh>\n'
        f'    </geometry>'
    )


def export_skp_bridge(scene: ResolvedScene, out_dir: Path) -> dict[str, object]:
    """Export clean quad-only Collada (.dae) and SketchUp Ruby (.rb) converter script."""
    out_dir.mkdir(parents=True, exist_ok=True)
    geoms: list[str] = []
    nodes: list[str] = []

    for wall in scene.active_walls:
        coords = list(wall_polygon(wall).exterior.coords)[:-1]
        if len(coords) < 4:
            continue
        gid = f"Wall_{wall.id}"
        geoms.append(_quad_prism_geom_xml(gid, coords, 0.0, wall.height_mm))
        nodes.append(f'      <node id="{escape(gid)}" name="{escape(gid)}"><instance_geometry url="#{escape(gid)}"/></node>')

    for item in scene.items:
        coords = list(item_polygon(item).exterior.coords)[:-1]
        if len(coords) < 4:
            continue
        gid = f"Item_{item.id}"
        z0 = item.computed_transform.z_mm if item.computed_transform else 0.0
        geoms.append(_quad_prism_geom_xml(gid, coords, z0, z0 + item.size_mm[2]))
        nodes.append(f'      <node id="{escape(gid)}" name="{escape(gid)}"><instance_geometry url="#{escape(gid)}"/></node>')

    dae_path = out_dir / f"{scene.variant.variant_id}_model.dae"
    dae_xml = "\n".join([
        '<?xml version="1.0" encoding="utf-8"?>',
        '<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">',
        '  <asset>',
        '    <unit name="millimeter" meter="0.001"/>',
        '    <up_axis>Z_UP</up_axis>',
        '  </asset>',
        '  <library_geometries>',
        *geoms,
        '  </library_geometries>',
        '  <library_visual_scenes>',
        '    <visual_scene id="Scene" name="Scene">',
        *nodes,
        '    </visual_scene>',
        '  </library_visual_scenes>',
        '  <scene><instance_visual_scene url="#Scene"/></scene>',
        '</COLLADA>',
    ])
    dae_path.write_text(dae_xml, encoding="utf-8")

    skp_path = out_dir / f"{scene.variant.variant_id}_model.skp"
    rb_path = out_dir / "import_to_skp.rb"
    rb_script = (
        f'# Run inside SketchUp Ruby Console or headless SketchUp\n'
        f'model = Sketchup.active_model\n'
        f'model.import("{dae_path.resolve()}", false)\n'
        f'model.save("{skp_path.resolve()}")\n'
    )
    rb_path.write_text(rb_script, encoding="utf-8")

    return {
        "dae_path": str(dae_path),
        "skp_ruby_bridge": str(rb_path),
        "target_skp_path": str(skp_path),
        "quad_component_count": len(nodes),
    }
