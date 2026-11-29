"""減価償却（定額法）。

中古建物の耐用年数は、事業に使うための改修費（資本的支出）の大きさで決まる
（国税庁タックスアンサー 5404、法人税基本通達 1-5-2 等）:
  - 改修費 ≤ 取得価額の 50%            → 簡便法
  - 取得価額の 50% < 改修費 ≤ 再取得価額の 50% → 見積法の算式（取得価額と改修費で加重した年数）
  - 改修費 > 再取得価額の 50%            → 法定耐用年数
改修費の建物部分は取得した建物と合算して 1 つの資産として償却する。
"""
from dataclasses import dataclass
from typing import Literal

from .capex import InitialInvestment
from .config import BuildingSpec

USEFUL_LIFE = {"wood": 22, "steel": 34, "rc": 47}
EQUIPMENT_LIFE = 15  # 建物附属設備
FIXTURES_LIFE = 5  # 器具備品（開業準備費）
RENOVATION_BUILDING_SHARE = 0.7  # 改修費のうち建物本体に計上する割合（残りは建物附属設備）

LifeMethod = Literal["simplified", "weighted", "legal"]


@dataclass(frozen=True)
class BuildingLife:
    years: int
    method: LifeMethod
    detail: str


def used_building_life(legal: int, age: int) -> int:
    if age < legal:
        life = (legal - age) + age * 0.2
    else:
        life = legal * 0.2
    return max(2, int(life))


def building_life(acq: float, capex: float, replacement_cost: float | None, legal: int, age: int) -> BuildingLife:
    """取得した建物（acq）と改修費の建物部分（capex）を合算した資産の耐用年数。"""
    simple = used_building_life(legal, age)
    if capex <= acq * 0.5:
        return BuildingLife(simple, "simplified",
                            f"改修費（建物部分）が取得価額の 50% 以下のため簡便法（法定 {legal} 年・築 {age} 年 → {simple} 年）")
    if replacement_cost is None:
        return BuildingLife(legal, "legal",
                            f"改修費（建物部分）が取得価額の 50% を超え、再取得価額が不明のため簡便法は使わず法定耐用年数 {legal} 年")
    if capex > replacement_cost * 0.5:
        return BuildingLife(legal, "legal",
                            f"改修費（建物部分）が再取得価額の 50% を超えるため法定耐用年数 {legal} 年")
    years = max(2, int((acq + capex) / (acq / simple + capex / legal)))
    return BuildingLife(years, "weighted",
                        f"改修費（建物部分）が取得価額の 50% を超えるため簡便法は使えず、"
                        f"見積法の算式（取得価額 ÷ 簡便法 {simple} 年 と 改修費 ÷ 法定 {legal} 年 で加重）で {years} 年")


def _straight_line(amount: float, life: int, horizon: int) -> list[float]:
    return [amount / life if y < life else 0.0 for y in range(horizon)]


def combined_building_life(inv: InitialInvestment, building: BuildingSpec,
                           renovation_multiplier: float = 1.0) -> BuildingLife:
    acq = inv.acquisition.value * building.building_ratio
    capex = inv.renovation.value * renovation_multiplier * RENOVATION_BUILDING_SHARE
    rc = inv.building_replacement_cost.value if inv.building_replacement_cost is not None else None
    return building_life(acq, capex, rc, USEFUL_LIFE[building.structure], building.age_years)


def depreciation_schedule(inv: InitialInvestment, building: BuildingSpec, horizon: int,
                          renovation_multiplier: float = 1.0) -> list[float]:
    renovation = inv.renovation.value * renovation_multiplier
    building_cost = (inv.acquisition.value * building.building_ratio
                     + renovation * RENOVATION_BUILDING_SHARE)
    life = combined_building_life(inv, building, renovation_multiplier)
    parts = [
        _straight_line(building_cost, life.years, horizon),
        _straight_line(renovation * (1 - RENOVATION_BUILDING_SHARE), EQUIPMENT_LIFE, horizon),
        _straight_line(inv.preopening.value, FIXTURES_LIFE, horizon),
    ]
    return [sum(p[y] for p in parts) for y in range(horizon)]
