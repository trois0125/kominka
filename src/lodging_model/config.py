"""物件条件と前提値の定義・読み込み。"""
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

FacilityType = Literal["vacation_rental", "hotel", "ryokan"]
Feature = Literal["onsen", "sauna", "pool", "ocean_view"]
FEATURE_LABELS: dict[str, str] = {"onsen": "温泉", "sauna": "サウナ", "pool": "プール", "ocean_view": "海の眺望"}
Scenario = Literal["pessimistic", "base", "optimistic"]
SCENARIOS: tuple[Scenario, ...] = ("pessimistic", "base", "optimistic")

FACILITY_LABELS: dict[str, str] = {
    "vacation_rental": "一棟貸し・民泊",
    "hotel": "ホテル",
    "ryokan": "旅館",
}
SCENARIO_LABELS: dict[str, str] = {
    "pessimistic": "悲観",
    "base": "基本",
    "optimistic": "楽観",
}


class Location(BaseModel):
    prefecture: str
    municipality: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class BuildingSpec(BaseModel):
    structure: Literal["wood", "steel", "rc"]
    age_years: int = Field(ge=0)
    building_ratio: float = Field(default=0.5, ge=0, le=1)
    replacement_cost: float | None = Field(default=None, gt=0)  # 再取得価額（同じ建物を新築した場合の価額）


class FinancingSpec(BaseModel):
    loan_amount: float | None = Field(default=None, ge=0)
    equity_ratio: float | None = Field(default=None, ge=0, le=1)
    annual_rate: float = Field(ge=0)
    years: int = Field(ge=1)
    method: Literal["annuity", "equal_principal"] = "annuity"

    @model_validator(mode="after")
    def _exactly_one_loan_spec(self) -> "FinancingSpec":
        if (self.loan_amount is None) == (self.equity_ratio is None):
            raise ValueError("loan_amount と equity_ratio はどちらか一方だけを指定してください")
        return self


class TaxSpec(BaseModel):
    entity: Literal["corporate", "individual"] = "corporate"
    effective_rate: float | None = Field(default=None, ge=0, le=1)


class Assumptions(BaseModel):
    pessimistic_quantile: float = Field(default=0.25, ge=0, le=1)
    base_quantile: float = Field(default=0.5, ge=0, le=1)
    optimistic_quantile: float = Field(default=0.75, ge=0, le=1)
    min_comps: int = Field(default=10, ge=1)
    radius_steps_km: list[float] = Field(default_factory=lambda: [5, 10, 20, 50], min_length=1)
    band_ratio: float = Field(default=2.0, ge=1)
    min_comps_per_month: int = Field(default=5, ge=1)
    ramp_up: list[float] = Field(default_factory=lambda: [0.6, 0.8, 1.0], min_length=1)
    horizon_years: int = Field(default=10, ge=1)
    payback_limit_years: int = Field(default=5, ge=1)
    ota_commission_rate: float = Field(default=0.15, ge=0, le=1)
    payment_fee_rate: float = Field(default=0.03, ge=0, le=1)
    avg_length_of_stay_nights: float = Field(default=2.0, gt=0)
    other_revenue_per_booking: float = Field(default=0.0, ge=0)

    def quantile_for(self, scenario: Scenario) -> float:
        return {
            "pessimistic": self.pessimistic_quantile,
            "base": self.base_quantile,
            "optimistic": self.optimistic_quantile,
        }[scenario]


class PropertySpec(BaseModel):
    name: str
    location: Location
    facility_type: FacilityType
    rooms: int = Field(ge=1)
    capacity: int = Field(ge=1)
    floor_area_m2: float = Field(gt=0)
    available_nights_per_year: int = Field(default=365, ge=1, le=365)
    acquisition_price: float | None = Field(default=None, ge=0)
    renovation_cost: float | None = Field(default=None, ge=0)
    renovation_grade: Literal["light", "standard", "full"] = "standard"
    preopening_cost: float | None = Field(default=None, ge=0)
    building: BuildingSpec
    financing: FinancingSpec
    tax: TaxSpec = Field(default_factory=TaxSpec)
    payback_basis: Literal["equity", "total"] = "equity"
    opening: date
    opex_overrides: dict[str, float] = Field(default_factory=dict)
    # 単価に効く設備。比較物件は同じ設備をすべて持つものに絞る（空なら設備なしの比較物件と比べる）
    features: list[Feature] = Field(default_factory=list)
    assumptions: Assumptions = Field(default_factory=Assumptions)


def load_property(path: Path) -> PropertySpec:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return PropertySpec.model_validate(data)
