"""初期投資（取得費・改修費・開業準備費）。入力値を優先し、なければ推計する。"""
import csv
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

import yaml

from .config import PropertySpec
from .provenance import Sourced

GRADE_LABELS = {"light": "軽微", "standard": "標準", "full": "全面"}
STRUCTURE_LABELS = {"wood": "木造", "steel": "鉄骨造", "rc": "鉄筋コンクリート造"}


@dataclass(frozen=True)
class InitialInvestment:
    acquisition: Sourced
    renovation: Sourced
    renovation_low: float
    renovation_high: float
    preopening: Sourced
    building_replacement_cost: Sourced | None = None  # 中古建物の耐用年数判定に使う再取得価額

    @property
    def total(self) -> float:
        return self.acquisition.value + self.renovation.value + self.preopening.value


def _capex_table() -> dict:
    text = (resources.files("lodging_model") / "templates" / "capex.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def _unit_price(path: Path, prefecture: str, facility_type: str) -> tuple[float, str] | None:
    with Path(path).open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["prefecture"] == prefecture and row["facility_type"] == facility_type:
                return float(row["price_per_m2"]), row["source"]
    return None


def estimate_investment(spec: PropertySpec, unit_prices_path: Path) -> InitialInvestment:
    table = _capex_table()
    tsrc = table["source"]
    area = spec.floor_area_m2
    ft = spec.facility_type

    if spec.acquisition_price is not None:
        acquisition = Sourced(spec.acquisition_price, "input", "物件条件ファイル")
    else:
        found = _unit_price(unit_prices_path, spec.location.prefecture, ft)
        if found is None:
            raise ValueError(
                f"{spec.location.prefecture} / {ft} の取得単価が {unit_prices_path} にありません。"
                "物件条件ファイルで取得価格を入力するか、単価表に行を追加してください。")
        price, src = found
        acquisition = Sourced(price * area, "estimate", f"取得単価 {price:,.0f} 円/m² × 延床 {area:g} m²（{src}）")

    if spec.renovation_cost is not None:
        renovation = Sourced(spec.renovation_cost, "input", "物件条件ファイル（見積もり）")
        low = high = spec.renovation_cost
    else:
        unit = table["renovation_per_m2"][ft][spec.renovation_grade]
        low, high = unit["low"] * area, unit["high"] * area
        renovation = Sourced(
            unit["mid"] * area, "estimate",
            f"改修グレード「{GRADE_LABELS[spec.renovation_grade]}」の中位単価 {unit['mid']:,} 円/m² × 延床 {area:g} m²（{tsrc}）")

    if spec.preopening_cost is not None:
        preopening = Sourced(spec.preopening_cost, "input", "物件条件ファイル")
    else:
        per_room = table["preopening_per_room"][ft]
        preopening = Sourced(per_room * spec.rooms, "estimate", f"1 室あたり {per_room:,} 円 × {spec.rooms} 室（{tsrc}）")

    if spec.building.replacement_cost is not None:
        replacement = Sourced(spec.building.replacement_cost, "input", "物件条件ファイル")
    else:
        unit_new = table["new_build_per_m2"][spec.building.structure]
        replacement = Sourced(
            unit_new * area, "estimate",
            f"{STRUCTURE_LABELS[spec.building.structure]}の新築単価 {unit_new:,} 円/m² × 延床 {area:g} m²（{tsrc}）")

    return InitialInvestment(acquisition, renovation, float(low), float(high), preopening, replacement)
