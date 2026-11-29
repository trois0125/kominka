"""施設タイプ別の運営費ひな型。"""
from dataclasses import dataclass, replace
from importlib import resources
from typing import Literal

import yaml

from .provenance import Sourced

Basis = Literal["fixed_annual", "per_booking", "per_occupied_room_night", "pct_of_revenue", "per_room_annual"]

BASIS_LABELS: dict[str, str] = {
    "fixed_annual": "年額",
    "per_booking": "1 予約あたり",
    "per_occupied_room_night": "1 室泊あたり",
    "pct_of_revenue": "純売上比",
    "per_room_annual": "1 室あたり年額",
}


@dataclass(frozen=True)
class OpexItem:
    key: str
    label: str
    basis: Basis
    amount: Sourced


def load_opex_template(facility_type: str) -> list[OpexItem]:
    text = (resources.files("lodging_model") / "templates" / "opex" / f"{facility_type}.yaml").read_text(
        encoding="utf-8")
    data = yaml.safe_load(text)
    source = data["source"]
    return [
        OpexItem(it["key"], it["label"], it["basis"], Sourced(float(it["amount"]), "assumption", source))
        for it in data["items"]
    ]


def apply_overrides(items: list[OpexItem], overrides: dict[str, float]) -> list[OpexItem]:
    keys = {i.key for i in items}
    unknown = set(overrides) - keys
    if unknown:
        raise KeyError(f"運営費の上書きに未知の項目があります: {sorted(unknown)}（使える項目: {sorted(keys)}）")
    return [
        replace(i, amount=Sourced(float(overrides[i.key]), "input", "物件条件ファイル")) if i.key in overrides else i
        for i in items
    ]


def annual_opex(items: list[OpexItem], rooms: int, net_revenue: float, occupied_room_nights: float,
                bookings: float, multiplier: float = 1.0) -> dict[str, float]:
    drivers = {
        "fixed_annual": 1.0,
        "per_booking": bookings,
        "per_occupied_room_night": occupied_room_nights,
        "pct_of_revenue": net_revenue,
        "per_room_annual": float(rooms),
    }
    return {i.key: i.amount.value * drivers[i.basis] * multiplier for i in items}
