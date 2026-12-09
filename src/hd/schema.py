"""Canonical Pydantic v2 schemas for BaseShell and VariantState."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from hd.schema_ext import (
    DimChainSpec,
    MepCircuit,
    MepKind,
    MepPoint,
    MepSpec,
    MepSystem,
    QualityGrade,
    RoomLightingSpec,
    RoomTileSpec,
    TilePattern,
    UncertaintyNote,
    UnderlayMeta,
)

Point2D = tuple[float, float]
ItemSymbol = Literal[
    "curtain",
    "sheer",
    "feature_wall",
    "sill",
    "sink_cabinet",
    "cooktop_cabinet",
    "shower_3panel",
    "shower_l",
    "shower_arc",
    "fireplace",
    "screen",
    "tatami",
    "open_shelf",
    "wall_cabinet",
    "hood_wall_cab",
    "study_wall_cab",
    "tatami_wardrobe",
    "integrated_study_desk",
]


class Wall(BaseModel):
    """Straight wall segment in millimeter coordinates."""

    id: str
    start: Point2D
    end: Point2D
    thickness_mm: float = Field(default=200.0, gt=0)
    height_mm: float = Field(default=2800.0, gt=0)
    load_bearing: bool = False
    room_ids: list[str] = Field(default_factory=list)
    polygon_mm: Optional[list[Point2D]] = None
    flush: Optional[Literal["left", "right", "center"]] = None
    bearing_source: Optional[Literal["cad_hatch", "inferred", "confirmed"]] = None


class Opening(BaseModel):
    """Door or window opening hosted on a wall segment."""

    id: str
    kind: Literal["door", "window", "sliding_door", "arch"]
    wall_id: str
    offset_mm: float = Field(ge=0.0)
    width_mm: float = Field(gt=0.0)
    height_mm: float = Field(gt=0.0)
    sill_mm: float = Field(default=0.0, ge=0.0)
    swing: Literal["in_left", "in_right", "out_left", "out_right", "none"] = "none"
    style: Optional[Literal["standard", "center_open", "folding"]] = None
    panels: Optional[int] = Field(default=None, ge=1)
    unsure: Optional[bool] = None


class FixedObstacle(BaseModel):
    """Immovable structural/MEP obstacle such as pipe shaft, column, or beam."""

    id: str
    kind: Literal["pipe", "column", "beam", "shaft"]
    room_id: Optional[str] = None
    center: Point2D
    width_mm: float = Field(gt=0.0)
    depth_mm: float = Field(gt=0.0)
    height_mm: float = Field(default=2800.0, gt=0.0)
    soffit_z_mm: Optional[float] = None


class RoomPoly(BaseModel):
    """Closed room boundary polygon in millimeter coordinates."""

    id: str
    name: str
    polygon: list[Point2D] = Field(min_length=3)
    floor_material: Optional[str] = None
    expected_area_m2: Optional[float] = Field(default=None, gt=0.0)
    lighting: Optional[RoomLightingSpec] = None
    tile: Optional[RoomTileSpec] = None


class BaseShell(BaseModel):
    """Read-only structural ground truth shared across all design variants."""

    schema_version: str = "1.0"
    unit: Literal["mm"] = "mm"
    project_name: str = "untitled"
    ceiling_height_mm: float = Field(default=2800.0, gt=0.0)
    outer_boundary: list[Point2D] = Field(min_length=3)
    walls: list[Wall] = Field(default_factory=list)
    openings: list[Opening] = Field(default_factory=list)
    fixed_obstacles: list[FixedObstacle] = Field(default_factory=list)
    rooms: list[RoomPoly] = Field(default_factory=list)
    dim_chains: Optional[list[DimChainSpec]] = None
    uncertainties: Optional[list[UncertaintyNote]] = None
    underlay_meta: Optional[UnderlayMeta] = None


class Transform3D(BaseModel):
    """Solved global millimeter center position and CCW rotation in XY plane."""

    x_mm: float
    y_mm: float
    z_mm: float = 0.0
    rot_deg: float = 0.0


class MillworkBaySpec(BaseModel):
    """Vertical compartment in a custom cabinet stack (bottom-to-top)."""

    kind: Literal[
        "base_doors",
        "drawers",
        "open_niche",
        "upper_doors",
        "appliance_slot",
        "mirror_cabinet",
    ] = "base_doors"
    height_mm: Optional[float] = Field(default=None, gt=0.0)
    depth_mm: Optional[float] = Field(default=None, gt=0.0)
    door_count: Optional[int] = Field(default=None, ge=1)
    appliance: Optional[
        Literal["oven", "steam_oven", "microwave", "coffee", "hood", "fridge"]
    ] = None
    backlit: bool = False
    stone_backsplash: bool = False


class CabinetLOD200(BaseModel):
    """Appearance-level custom millwork parameters (LOD 200)."""

    door_count: int = Field(default=2, ge=1)
    door_gap_mm: float = Field(default=2.5, ge=0.0)
    toe_kick_mm: float = Field(default=100.0, ge=0.0)
    handle_style: Literal["hidden_j", "long_bar", "knob", "push"] = "hidden_j"
    front_style: Literal["solid_doors", "open_shelf", "glass_doors", "middle_open", "curio_grid"] = "solid_doors"
    finish: str = "warm_walnut"
    align_top: Optional[Literal["none", "soffit", "ceiling"]] = None
    bays: Optional[list[MillworkBaySpec]] = None


class PlacementSpec(BaseModel):
    """Relative placement intent resolved deterministically by spatial.solver."""

    mode: Literal[
        "against_wall",
        "in_front_of",
        "beside_left",
        "beside_right",
        "behind",
        "on_top_of",
        "corner",
        "fill_wall",
        "center",
        "in_opening",
        "absolute",
    ]
    wall_id: Optional[str] = None
    secondary_wall_id: Optional[str] = None
    opening_id: Optional[str] = None
    target_item_id: Optional[str] = None
    align: Literal["start", "center", "end"] = "center"
    offset_mm: float = 0.0
    gap_mm: float = 0.0
    position_mm: Optional[tuple[float, float, float]] = None
    rot_deg: float = 0.0


class SceneItem(BaseModel):
    """Furniture piece, appliance, sanitary fixture, or custom cabinet."""

    id: str
    name: str
    category: Literal[
        "sofa",
        "table",
        "bed",
        "wardrobe",
        "cabinet",
        "desk",
        "chair",
        "appliance",
        "sanitary",
        "other",
    ]
    room_id: str
    shape: Literal["rect", "circle"] = "rect"
    group_id: Optional[str] = None
    size_mm: tuple[float, float, float]
    placement: PlacementSpec
    computed_transform: Optional[Transform3D] = None
    lod200: Optional[CabinetLOD200] = None
    symbol: Optional[ItemSymbol] = None
    asset_id: Optional[str] = None
    min_front_clearance_mm: Optional[float] = None
    locked_by_user: bool = False
    polygon_mm: Optional[list[Point2D]] = None


class CameraPreset(BaseModel):
    """Camera target/view preset for headless Blender rendering."""

    id: str
    room_id: Optional[str] = None
    kind: Literal["eye_level", "birdseye"] = "eye_level"
    focal_mm: float = Field(default=28.0, gt=0.0)


class StyleSpec(BaseModel):
    """Global palette, PBR materials, and lighting configuration."""

    palette_name: str = "midcentury_walnut"
    wall_color: str = "#F5F2EB"
    floor_material: str = "oak_parquet"
    wood_tone: str = "walnut_natural"
    color_temp_k: int = Field(default=3500, ge=2000, le=6500)
    camera_presets: list[CameraPreset] = Field(default_factory=list)


class VariantState(BaseModel):
    """Per-variant design state referencing a shared read-only BaseShell."""

    schema_version: str = "1.0"
    variant_id: str
    base_shell_path: str
    demolished_wall_ids: list[str] = Field(default_factory=list)
    demolished_opening_ids: list[str] = Field(default_factory=list)
    new_walls: list[Wall] = Field(default_factory=list)
    new_openings: list[Opening] = Field(default_factory=list)
    room_overrides: dict[str, str] = Field(default_factory=dict)
    rooms: list[RoomPoly] = Field(default_factory=list)
    style: StyleSpec = Field(default_factory=StyleSpec)
    items: list[SceneItem] = Field(default_factory=list)
    mep: Optional[MepSpec] = None
    uncertainties: Optional[list[UncertaintyNote]] = None


class DiagnosticIssue(BaseModel):
    """Actionable geometric/code diagnostic with exact millimeter suggestions."""

    code: str
    severity: Literal["error", "warning"] = "error"
    room: Optional[str] = None
    items: list[str] = Field(default_factory=list)
    actual_mm: Optional[float] = None
    required_mm: Optional[float] = None
    message: str
    fix_suggestions: list[str] = Field(default_factory=list)
