import pytest

from lodging_model.capex import InitialInvestment
from lodging_model.config import BuildingSpec
from lodging_model.depreciation import depreciation_schedule, used_building_life
from lodging_model.provenance import Sourced


def test_used_building_life_simplified_method():
    assert used_building_life(22, 0) == 22
    assert used_building_life(22, 10) == 14
    assert used_building_life(22, 30) == 4
    assert used_building_life(22, 100) == 4
    assert used_building_life(2, 50) == 2


def test_depreciation_schedule_components():
    inv = InitialInvestment(Sourced(20e6, "input", ""), Sourced(10e6, "input", ""), 10e6, 10e6,
                            Sourced(1e6, "input", ""))
    d = depreciation_schedule(inv, BuildingSpec(structure="wood", age_years=30), horizon=6)
    assert len(d) == 6
    assert d[0] == pytest.approx(10e6 / 4 + 7e6 / 22 + 3e6 / 15 + 1e6 / 5)
    assert d[5] == pytest.approx(7e6 / 22 + 3e6 / 15)
    half = depreciation_schedule(inv, BuildingSpec(structure="wood", age_years=30), horizon=6,
                                 renovation_multiplier=0.5)
    assert half[5] == pytest.approx(3.5e6 / 22 + 1.5e6 / 15)
