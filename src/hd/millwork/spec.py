"""Pydantic schemas for standalone LOD-350 custom millwork specs and compiled 3D board parts."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

PartRole = Literal[
    "carcass",
    "back_panel",
    "wrap_pilaster",
    "wrap_trim",
    "shelf",
    "glass_shelf",
    "divider",
    "ledge",
    "toe_kick",
    "door_front",
    "flute_slat",
    "brass_rail",
    "led_channel",
    "hinge_hw",
    "power_box",
]


class WrapFrameSpec(BaseModel):
    """Outer decorative wrap-around frame / rounded pilaster & wall/ceiling scribe settings."""

    style: Literal["pilaster_round", "miter_frame", "flush"] = "pilaster_round"
    pilaster_diam_mm: float = Field(default=64.0, ge=24.0)
    shared_inner_pilaster_diam_mm: float = Field(default=72.0, ge=24.0)
    frame_thick_mm: float = Field(default=25.0, ge=12.0)
    finish: str = "door"
    top_scribe_mm: float = Field(default=18.0, ge=0.0)
    wall_scribe_mm: float = Field(default=12.0, ge=0.0)


class LowerZoneSpec(BaseModel):
    """Lower closed base cabinet zone (fluted tambour doors or shaker doors + adjustable shelves)."""

    height_mm: float = Field(default=560.0, ge=0.0)
    door_style: Literal["fluted_champagne", "fluted_mixed", "shaker", "none"] = "fluted_champagne"
    door_count: int = Field(default=2, ge=1)
    internal_shelves: int = Field(default=1, ge=0)
    ledge_thick_mm: float = Field(default=26.0, ge=15.0)
    ledge_overhang_mm: float = Field(default=14.0, ge=0.0)
    ledge_finish: str = "door"


class UpperTierSpec(BaseModel):
    """Single horizontal open display tier with optional staggered vertical curio sub-ratios."""

    height_mm: Optional[float] = Field(default=None, gt=80.0)
    sub_ratios: list[float] = Field(default_factory=list)


class UpperZoneSpec(BaseModel):
    """Upper display / curio / bookcase zone above the base cabinet ledge."""

    back_finish: Literal["walnut", "pearl_mosaic", "door"] = "walnut"
    shelf_style: Literal["wood_led", "glass_brass_rail"] = "wood_led"
    shelf_thick_mm: float = Field(default=25.0, ge=8.0)
    led_front_offset_mm: float = Field(default=45.0, ge=15.0)
    top_valance_mm: float = Field(default=36.0, ge=18.0)
    tiers: list[UpperTierSpec] = Field(default_factory=list)


class CabinetModuleSpec(BaseModel):
    """One vertical bay column inside a standalone or multi-module wrapped cabinet unit."""

    id: str
    name: str
    width_mm: Optional[float] = Field(default=None, gt=200.0)
    carcass_finish: str = "walnut"
    lower: LowerZoneSpec = Field(default_factory=LowerZoneSpec)
    upper: UpperZoneSpec = Field(default_factory=UpperZoneSpec)


class MillworkUnitSpec(BaseModel):
    """Declarative input specification for a standalone cabinet or multi-bay cabinet assembly."""

    unit_id: str
    title: str
    room_id: str = "r_living"
    overall_mm: tuple[float, float, float]
    carcass_thick_mm: float = Field(default=18.0, ge=12.0)
    back_thick_mm: float = Field(default=9.0, ge=5.0)
    back_void_mm: float = Field(default=18.0, ge=0.0)
    toe_kick_mm: float = Field(default=80.0, ge=40.0)
    toe_recess_mm: float = Field(default=42.0, ge=10.0)
    toe_finish: str = "brass"
    door_gap_mm: float = Field(default=2.0, ge=1.0)
    wrap: WrapFrameSpec = Field(default_factory=WrapFrameSpec)
    modules: list[CabinetModuleSpec] = Field(min_length=1)


class PanelPart(BaseModel):
    """Compiled millimeter-accurate 3D board, molding, LED bar, or hardware component.

    Coordinate frame: X in [-W/2, +W/2] (left->right), Y in [-D/2, +D/2] (+Y is FRONT face), Z in [0, H] (0 is floor).
    """

    code: str
    name: str
    module_id: str
    role: PartRole
    layer_group: Literal["carcass", "fronts"] = "carcass"
    material: str
    grain_axis: Literal["X", "Y", "Z", "NONE"] = "Z"
    center_mm: tuple[float, float, float]
    size_mm: tuple[float, float, float]
    cyl_axis: Optional[Literal["Z", "X"]] = None
    edge_band: str = ""
    include_in_cutlist: bool = True


class ClearOpeningTag(BaseModel):
    """Internal clear compartment opening dimensions for shop-drawing internal elevation callouts."""

    module_id: str
    label: str
    zone: Literal["lower", "upper"]
    x0_mm: float
    x1_mm: float
    z0_mm: float
    z1_mm: float


class HardwareSummary(BaseModel):
    """Exact board areas (m2) and hardware counts compiled directly from parts."""

    board_18mm_m2: float
    board_25mm_m2: float
    back_9mm_m2: float
    door_front_m2: float
    glass_shelf_m2: float
    edge_banding_m: float
    soft_close_hinges: int
    shelf_pins: int
    led_strip_m: float
    led_drivers_24v: int


class CompiledMillwork(BaseModel):
    """Deterministic board-level compiled cabinet ready for 4-in-1 CAD/SVG, standalone Blender, and cutlist."""

    spec: MillworkUnitSpec
    module_spans_x_mm: list[tuple[str, float, float]]
    parts: list[PanelPart]
    clear_openings: list[ClearOpeningTag]
    mep_points: list[dict[str, object]]
    hardware: HardwareSummary
