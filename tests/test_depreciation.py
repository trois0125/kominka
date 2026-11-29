import pytest

from lodging_model.capex import InitialInvestment
from lodging_model.config import BuildingSpec
from lodging_model.depreciation import building_life, depreciation_schedule, used_building_life
from lodging_model.provenance import Sourced


def make_inv(acq, ren, pre, replacement=None):
    rc = None if replacement is None else Sourced(replacement, "input", "")
    return InitialInvestment(Sourced(acq, "input", ""), Sourced(ren, "input", ""), ren, ren,
                             Sourced(pre, "input", ""), rc)


def test_used_building_life_simplified_method():
    assert used_building_life(22, 0) == 22
    assert used_building_life(22, 10) == 14
    assert used_building_life(22, 30) == 4
    assert used_building_life(22, 100) == 4
    assert used_building_life(2, 50) == 2


def test_building_life_simplified_when_capex_at_most_half_of_acquisition():
    life = building_life(acq=10e6, capex=5e6, replacement_cost=22e6, legal=22, age=10)
    assert (life.years, life.method) == (14, "simplified")


def test_building_life_weighted_matches_nta_example():
    # 国税庁タックスアンサー5404 Q&A: 法定22年・経過10年・取得1,000万・資本的支出800万・再取得2,200万
    life = building_life(acq=10e6, capex=8e6, replacement_cost=22e6, legal=22, age=10)
    assert (life.years, life.method) == (16, "weighted")
    assert "簡便法" in life.detail


def test_building_life_legal_when_capex_exceeds_half_of_replacement_cost():
    life = building_life(acq=10e6, capex=12e6, replacement_cost=22e6, legal=22, age=10)
    assert (life.years, life.method) == (22, "legal")


def test_building_life_legal_when_replacement_cost_unknown_and_over_half():
    life = building_life(acq=10e6, capex=8e6, replacement_cost=None, legal=22, age=10)
    assert (life.years, life.method) == (22, "legal")


def test_depreciation_combines_renovation_with_building_simplified():
    # 取得 20e6（建物 10e6、木造築 30 年 → 簡便法 4 年）、改修 6e6（建物分 4.2e6 ≤ 5e6）、開業準備 1e6
    inv = make_inv(20e6, 6e6, 1e6, replacement=40e6)
    d = depreciation_schedule(inv, BuildingSpec(structure="wood", age_years=30), horizon=6)
    assert d[0] == pytest.approx((10e6 + 4.2e6) / 4 + 1.8e6 / 15 + 1e6 / 5)
    assert d[5] == pytest.approx(1.8e6 / 15)


def test_depreciation_weighted_life_applied_to_combined_building():
    # 建物 10e6、改修の建物分 7e6 > 5e6、再取得 40e6 の 50% 以下 → 見積法
    inv = make_inv(20e6, 10e6, 0, replacement=40e6)
    life = building_life(10e6, 7e6, 40e6, 22, 30)
    d = depreciation_schedule(inv, BuildingSpec(structure="wood", age_years=30), horizon=3)
    assert life.method == "weighted"
    assert d[0] == pytest.approx(17e6 / life.years + 3e6 / 15)


def test_renovation_multiplier_feeds_life_test():
    inv = make_inv(20e6, 10e6, 0, replacement=40e6)
    half = depreciation_schedule(inv, BuildingSpec(structure="wood", age_years=30), horizon=1,
                                 renovation_multiplier=0.5)
    # 改修の建物分 3.5e6 ≤ 5e6 → 簡便法 4 年に戻る
    assert half[0] == pytest.approx((10e6 + 3.5e6) / 4 + 1.5e6 / 15)
