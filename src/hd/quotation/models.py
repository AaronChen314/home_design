"""Pydantic data contracts for Shanghai residential renovation quotation & takeoff."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

QuoteTier = Literal["standard", "premium", "luxury"]
QuotePillar = Literal["hardscape", "main_material", "millwork"]


class TierPriceTriplet(BaseModel):
    """Per-unit price split into (labor, auxiliary_material, main_material) in RMB (元)."""

    labor: float = Field(default=0.0, ge=0.0)
    aux: float = Field(default=0.0, ge=0.0)
    main: float = Field(default=0.0, ge=0.0)

    @property
    def unit_total(self) -> float:
        return round(self.labor + self.aux + self.main, 2)


class RateEntry(BaseModel):
    """Shanghai market rate-card definition across 3 quality tiers."""

    rate_key: str
    pillar: QuotePillar
    category: str
    title: str
    unit: str
    tiers: dict[QuoteTier, TierPriceTriplet]
    spec_notes: dict[QuoteTier, str] = Field(default_factory=dict)


class RawTakeoffLine(BaseModel):
    """Geometry-traced physical quantity line before multiplying by rate card."""

    line_id: str
    pillar: QuotePillar
    room_id: str
    room_name: str
    rate_key: str
    custom_title: Optional[str] = None
    quantity: float = Field(ge=0.0)
    unit: str
    formula: str
    source_ids: list[str] = Field(default_factory=list)


class CabinetAddonTakeoff(BaseModel):
    """Hardware, lighting, stone, glass, or craft add-on on a single custom cabinet."""

    rate_key: str
    label: str
    quantity: float = Field(gt=0.0)
    unit: str
    formula: str


class CabinetUnitTakeoff(BaseModel):
    """Per-cabinet projection base + craft/hardware/lighting/stone add-on takeoff."""

    item_id: str
    name: str
    room_id: str
    room_name: str
    width_mm: float
    depth_mm: float
    height_mm: float
    base_rate_key: str
    projection_kind: Literal["vertical_wh", "horizontal_wd"] = "vertical_wh"
    projection_area_m2: float = Field(ge=0.0)
    unfolded_est_m2: float = Field(ge=0.0)
    projection_formula: str
    elevation_svg_rel: Optional[str] = None
    addons: list[CabinetAddonTakeoff] = Field(default_factory=list)
    factory_sheet_ref: Optional[dict[str, object]] = None


class PricedLineItem(BaseModel):
    """Priced line item carrying 3-tier prices and active-tier subtotals."""

    line_id: str
    pillar: QuotePillar
    category: str
    room_id: str
    room_name: str
    rate_key: str
    title: str
    unit: str
    quantity: float
    formula: str
    labor_unit: float
    aux_unit: float
    main_unit: float
    unit_price: float
    labor_total: float
    aux_total: float
    main_total: float
    subtotal: float
    spec_note: str
    tier_prices: dict[QuoteTier, TierPriceTriplet]
    tier_notes: dict[QuoteTier, str] = Field(default_factory=dict)
    cabinet_id: Optional[str] = None
    is_addon: bool = False


class PricedCabinetScheduleRow(BaseModel):
    """Aggregated per-cabinet summary row (base projection cost + itemized add-on cost)."""

    item_id: str
    name: str
    room_id: str
    room_name: str
    dimensions_mm: tuple[int, int, int]
    projection_area_m2: float
    unfolded_est_m2: float
    projection_formula: str
    base_rate_key: str
    base_unit_price: float
    base_cost: float
    addon_cost: float
    total_cost: float
    addon_summary: str
    elevation_svg_rel: Optional[str] = None
    factory_sheet_ref: Optional[dict[str, object]] = None


class ProjectQuotation(BaseModel):
    """Complete residential hardscape + main-material + custom millwork project quotation."""

    city: str = "上海"
    currency: str = "CNY"
    variant_id: str
    profile_name: str = "default"
    active_tier: QuoteTier = "premium"
    palette_name: str
    net_floor_area_m2: float
    hardscape_half_pack_total: float
    main_material_total: float
    millwork_base_total: float
    millwork_addon_total: float
    millwork_total: float
    direct_engineering_total: float
    management_fee_pct: float = 6.0
    management_fee: float
    tax_pct: float = 3.38
    tax_amount: float
    grand_total: float
    unit_cost_per_m2: float
    scope_notes: dict[str, list[str]] = Field(default_factory=dict)
    tier_direct_totals: dict[QuoteTier, dict[str, float]] = Field(default_factory=dict)
    room_totals: list[dict[str, object]] = Field(default_factory=list)
    cabinets: list[PricedCabinetScheduleRow] = Field(default_factory=list)
    lines: list[PricedLineItem] = Field(default_factory=list)
