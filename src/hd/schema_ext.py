"""Extended optional Pydantic v2 data contracts for MEP, dim chains, tiling, lighting, and uncertainties."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Point2D = tuple[float, float]
QualityGrade = Literal["cad_1to1", "photo_ref", "sketch_dim_driven", "estimated_scale"]
MepSystem = Literal["power", "light", "weak", "cold", "hot", "drain"]
MepKind = Literal[
    "light",
    "pendant",
    "downlight",
    "spot",
    "wall_lamp",
    "strip",
    "track",
    "linear",
    "switch1",
    "switch2",
    "switch3",
    "dimmer",
    "socket",
    "socket_usb",
    "socket_wp",
    "socket_16a",
    "socket_ac",
    "socket_hood",
    "socket_floor",
    "socket_ev",
    "net",
    "tv",
    "smoke",
    "panel",
    "weak_panel",
    "water_in",
    "cold",
    "hot",
    "drain",
    "gas",
]
TilePattern = Literal["grid", "half", "third", "diag", "herring", "basket", "checker", "random"]


class UnderlayMeta(BaseModel):
    """Input image/PDF provenance and fidelity grade for downstream gating."""

    image_path: str
    quality_grade: QualityGrade = "cad_1to1"
    mm_per_px: Optional[float] = Field(default=None, gt=0.0)
    origin_mm: Optional[Point2D] = None
    scale_note: Optional[str] = None


class DimChainSpec(BaseModel):
    """Annotated drawing dimension chain for deterministic tick reconciliation."""

    name: str
    axis: Literal["x", "y"]
    scan_coord_mm: float
    start_mm: float = 0.0
    segments_mm: list[float] = Field(min_length=1)
    ref: Literal["center", "face", "any"] = "any"
    tolerance_mm: float = Field(default=30.0, gt=0.0)


class UncertaintyNote(BaseModel):
    """Explicit human-in-the-loop assumption or drawing conflict to confirm before construction."""

    id: str
    category: Literal["bearing", "height", "sill", "dim_conflict", "scale", "symbol", "other"]
    target_id: Optional[str] = None
    message: str
    assumption: Optional[str] = None
    confirmed: bool = False


class MepPoint(BaseModel):
    """Electrical, lighting, weak-current, or plumbing point in millimeter coordinates."""

    id: str
    kind: MepKind
    room_id: str
    position_mm: Point2D
    z_mm: float = Field(default=300.0, ge=0.0)
    wall_id: Optional[str] = None
    links: list[str] = Field(default_factory=list)
    circuit_id: Optional[str] = None
    pts_mm: Optional[list[Point2D]] = None
    label: Optional[str] = None


class MepCircuit(BaseModel):
    """Electrical or plumbing distribution circuit specification."""

    id: str
    system: MepSystem
    wire_spec: str = "BV 2.5mm²"
    breaker_spec: str = "C16 1P+N"
    routing: Literal["floor", "ceiling"] = "floor"
    notes: Optional[str] = None


class MepSpec(BaseModel):
    """Per-variant structured MEP points and circuits."""

    points: list[MepPoint] = Field(default_factory=list)
    circuits: list[MepCircuit] = Field(default_factory=list)


class RoomLightingSpec(BaseModel):
    """Parametric ceiling downlight/spot array specification for a room."""

    kind: Literal["downlight", "spot", "linear"] = "downlight"
    spacing_x_mm: float = Field(default=1200.0, gt=100.0)
    spacing_y_mm: float = Field(default=1200.0, gt=100.0)
    wall_offset_mm: float = Field(default=600.0, ge=100.0)
    fit: Literal["center", "even"] = "center"
    keep_main: bool = False


class RoomTileSpec(BaseModel):
    """Parametric floor tile layout specification for drawings and exact takeoff."""

    width_mm: float = Field(default=750.0, gt=20.0)
    height_mm: float = Field(default=1500.0, gt=20.0)
    gap_mm: float = Field(default=2.0, ge=0.0)
    pattern: TilePattern = "grid"
    angle_deg: float = 0.0
    origin: Literal["center", "corner"] = "center"
