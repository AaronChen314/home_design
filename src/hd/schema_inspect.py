"""On-demand progressive Schema inspector (`hd schema [topic]`) for low-context Harness lookups."""

from __future__ import annotations

import typing
from pydantic import BaseModel
from pydantic_core import PydanticUndefined

from hd import schema as sc
from hd import schema_ext as sx
from hd.blender.palettes import BUILTIN_PALETTES, PALETTE_ALIASES, STYLE_CHANNELS
from hd.millwork import spec as ms
from hd.quotation import profile as qp

TOPIC_SUMMARIES: dict[str, str] = {
    "base_shell": "Read-only structural ground truth (BaseShell, Wall, Opening, FixedObstacle, RoomPoly)",
    "variant_state": "Per-variant design diff & items (VariantState, SceneItem, StyleSpec)",
    "placement": "Deterministic relative & 3D surface-snap primitives (PlacementSpec, Transform3D)",
    "millwork_lod200": "Whole-home custom cabinet elevation, soffit-align, bays & ItemSymbol literals",
    "millwork_studio": "Standalone LOD-350 cabinet shop-drawing & board spec (MillworkUnitSpec, CabinetModuleSpec)",
    "mep": "Electrical, lighting, weak-current & plumbing points/circuits (MepSpec, MepPoint, MepCircuit)",
    "underlay_audit": "Image/PDF quality grade, dim chains, tiling & uncertainties (UnderlayMeta, DimChainSpec)",
    "style_channels": "7-channel reference-image material contract (wall/ceiling/floor/wood/stone/metal/fabric)",
    "quote_profile": "Decoupled quotation scope switches, craft factors & millwork pricing (QuoteProfile)",
}

_TOPIC_MODELS: dict[str, tuple[type[BaseModel], ...]] = {
    "base_shell": (sc.BaseShell, sc.Wall, sc.Opening, sc.FixedObstacle, sc.RoomPoly),
    "variant_state": (sc.VariantState, sc.SceneItem, sc.StyleSpec),
    "placement": (sc.PlacementSpec, sc.Transform3D),
    "millwork_lod200": (sc.CabinetLOD200, sc.MillworkBaySpec),
    "millwork_studio": (ms.MillworkUnitSpec, ms.CabinetModuleSpec, ms.LowerZoneSpec, ms.UpperZoneSpec, ms.WrapFrameSpec),
    "mep": (sx.MepSpec, sx.MepPoint, sx.MepCircuit, sx.RoomLightingSpec),
    "underlay_audit": (sx.UnderlayMeta, sx.DimChainSpec, sx.RoomTileSpec, sx.UncertaintyNote),
    "quote_profile": (qp.QuoteProfile, qp.ScopeSwitches, qp.CraftFactors, qp.MillworkPricingConfig, qp.CommercialTerms),
}


def _clean_type_repr(ann: object) -> str:
    origin = typing.get_origin(ann)
    args = typing.get_args(ann)
    if origin is typing.Literal:
        return "Literal[" + "|".join(repr(a) for a in args) + "]"
    if origin is typing.Union:
        non_none = [a for a in args if a is not type(None)]
        if len(non_none) == 1 and len(args) == 2:
            return f"Optional[{_clean_type_repr(non_none[0])}]"
        return " | ".join(_clean_type_repr(a) for a in args)
    if origin in (list, tuple, dict):
        oname = getattr(origin, "__name__", str(origin))
        inner = ", ".join(_clean_type_repr(a) for a in args)
        return f"{oname}[{inner}]" if inner else oname
    if isinstance(ann, type):
        return ann.__name__
    text = str(ann)
    for prefix in ("typing.", "hd.schema.", "hd.schema_ext.", "hd.millwork.spec.", "hd.quotation.profile.", "hd.quotation.models."):
        text = text.replace(prefix, "")
    return text


def _summarize_model(model_cls: type[BaseModel]) -> dict[str, str]:
    fields: dict[str, str] = {}
    for fname, finfo in model_cls.model_fields.items():
        t_str = _clean_type_repr(finfo.annotation)
        if finfo.is_required():
            fields[fname] = f"{t_str} (required)"
        elif finfo.default_factory is not None:
            fac_name = getattr(finfo.default_factory, "__name__", "factory")
            fields[fname] = f"{t_str} = {fac_name}()"
        elif finfo.default is not PydanticUndefined:
            fields[fname] = f"{t_str} = {finfo.default!r}"
        else:
            fields[fname] = t_str
    return fields


def inspect_schema_topic(topic: str | None = None) -> dict[str, object]:
    """Return Level-0 progressive Schema index or Level-1 topic field contract."""
    key = (topic or "outline").strip().lower()
    if key in {"", "outline", "index", "list"}:
        return {
            "ok": True,
            "topic": "outline",
            "topics": TOPIC_SUMMARIES,
            "usage": "hd schema <topic>",
        }
    if key == "style_channels":
        return {
            "ok": True,
            "topic": "style_channels",
            "channels": {k: list(v) for k, v in STYLE_CHANNELS.items()},
            "channel_fields": {"hex": "#RRGGBB", "rough": "0.02..0.96", "tex_stem": "texture stem or ''", "coat": "[weight, rough]", "sheen": "0.0..1.0", "tint": "0.0..1.0"},
            "builtin_palettes": list(BUILTIN_PALETTES),
            "aliases": PALETTE_ALIASES,
            "custom_palette_path": "<project>/assets/palettes/<name>.json",
        }
    if key not in _TOPIC_MODELS:
        raise ValueError(
            f"Unknown schema topic '{topic}'; valid topics: {['outline', *TOPIC_SUMMARIES]}"
        )
    payload: dict[str, object] = {
        "ok": True,
        "topic": key,
        "summary": TOPIC_SUMMARIES[key],
        "models": {m.__name__: _summarize_model(m) for m in _TOPIC_MODELS[key]},
    }
    if key == "millwork_lod200":
        payload["item_symbols"] = list(typing.get_args(sc.ItemSymbol))
    return payload
