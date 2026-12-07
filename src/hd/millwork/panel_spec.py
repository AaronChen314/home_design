"""Pydantic contracts for deduplicated single-panel CNC machining drawings and 1220x2440 sheet nesting."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class BoardGroove(BaseModel):
    """Routed linear groove on a flat 2D panel face (local X in [0, length_mm], Y in [0, width_mm])."""

    kind: Literal["led_slot", "back_rabbet", "flute_array"]
    face: Literal["front_top", "back_bottom"] = "front_top"
    x0_mm: float
    y0_mm: float
    x1_mm: float
    y1_mm: float
    groove_width_mm: float
    groove_depth_mm: float
    label: str


class BoardDrillHole(BaseModel):
    """Drilled hole or joint line in 2D panel coordinates (X along cut_length_mm, Y along cut_width_mm)."""

    kind: Literal["cam_dowel", "hinge_cup_35", "hinge_base", "shelf_pin_5"]
    face: Literal["front_top", "back_bottom", "edge"] = "front_top"
    x_mm: float
    y_mm: float
    diam_mm: float
    depth_mm: float
    label: str = ""


class EdgeBandFlags(BaseModel):
    """Four-edge banding specification in 2D panel view (top/bottom run along length_mm; left/right along width_mm)."""

    top_mm: float = 0.0
    bottom_mm: float = 0.0
    left_mm: float = 0.0
    right_mm: float = 0.0
    code: str = ""


class MachinedBoardType(BaseModel):
    """Deduplicated factory board type with exact cut size, grain, 4-edge banding, grooves, and drill holes."""

    board_type_id: str
    part_codes: list[str] = Field(min_length=1)
    quantity: int = Field(ge=1)
    name: str
    module_names: list[str] = Field(default_factory=list)
    role: str
    material: str
    material_label: str
    length_mm: float = Field(gt=0.0)
    width_mm: float = Field(gt=0.0)
    thick_mm: float = Field(gt=0.0)
    grain_along_length: bool = True
    unit_area_m2: float
    total_area_m2: float
    edges: EdgeBandFlags = Field(default_factory=EdgeBandFlags)
    grooves: list[BoardGroove] = Field(default_factory=list)
    holes: list[BoardDrillHole] = Field(default_factory=list)


class PlacedNestRect(BaseModel):
    """Single board instance placed onto a standard master sheet (origin bottom-left in mm)."""

    board_type_id: str
    part_code: str
    name: str
    x_mm: float
    y_mm: float
    w_mm: float
    h_mm: float
    rotated_90: bool = False
    grain_along_x: bool = True


class NestedMasterSheet(BaseModel):
    """One standard raw board sheet (1220x2440mm or 1220x2745mm) with packed rectangles and yield %."""

    sheet_id: str
    material: str
    material_label: str
    thick_mm: float
    sheet_length_mm: float = 2440.0
    sheet_width_mm: float = 1220.0
    trim_mm: float = 5.0
    kerf_mm: float = 4.0
    utilization_pct: float
    used_area_m2: float
    placements: list[PlacedNestRect] = Field(default_factory=list)


class CompiledPanelPackage(BaseModel):
    """Complete single-part fabrication + master-sheet nesting package for a CompiledMillwork unit."""

    unit_id: str
    title: str
    overall_mm: tuple[float, float, float]
    total_cut_parts: int
    unique_board_types: int
    total_sheets: int
    overall_utilization_pct: float
    board_types: list[MachinedBoardType]
    nested_sheets: list[NestedMasterSheet]
