"""減価償却（定額法）。中古建物は簡便法で耐用年数を求める。"""
from .capex import InitialInvestment
from .config import BuildingSpec

USEFUL_LIFE = {"wood": 22, "steel": 34, "rc": 47}
EQUIPMENT_LIFE = 15  # 建物附属設備
FIXTURES_LIFE = 5  # 器具備品（開業準備費）
RENOVATION_BUILDING_SHARE = 0.7  # 改修費のうち建物本体に計上する割合（残りは建物附属設備）


def used_building_life(legal: int, age: int) -> int:
    if age < legal:
        life = (legal - age) + age * 0.2
    else:
        life = legal * 0.2
    return max(2, int(life))


def _straight_line(amount: float, life: int, horizon: int) -> list[float]:
    return [amount / life if y < life else 0.0 for y in range(horizon)]


def depreciation_schedule(inv: InitialInvestment, building: BuildingSpec, horizon: int,
                          renovation_multiplier: float = 1.0) -> list[float]:
    legal = USEFUL_LIFE[building.structure]
    renovation = inv.renovation.value * renovation_multiplier
    parts = [
        _straight_line(inv.acquisition.value * building.building_ratio,
                       used_building_life(legal, building.age_years), horizon),
        _straight_line(renovation * RENOVATION_BUILDING_SHARE, legal, horizon),
        _straight_line(renovation * (1 - RENOVATION_BUILDING_SHARE), EQUIPMENT_LIFE, horizon),
        _straight_line(inv.preopening.value, FIXTURES_LIFE, horizon),
    ]
    return [sum(p[y] for p in parts) for y in range(horizon)]
