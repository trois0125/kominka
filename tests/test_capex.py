from pathlib import Path

import pytest

from lodging_model.capex import estimate_investment
from lodging_model.config import PropertySpec

PRICES = Path(__file__).parent / "fixtures" / "acquisition_unit_prices_small.csv"


def spec(**overrides) -> PropertySpec:
    data = {
        "name": "候補", "facility_type": "vacation_rental", "rooms": 1, "capacity": 6, "floor_area_m2": 120,
        "location": {"prefecture": "サンプル県", "municipality": "サンプル市", "lat": 35.0, "lon": 135.0},
        "building": {"structure": "wood", "age_years": 40},
        "financing": {"equity_ratio": 0.3, "annual_rate": 0.01, "years": 10},
        "opening": "2027-04-01",
    }
    data.update(overrides)
    return PropertySpec.model_validate(data)


def test_inputs_take_precedence_and_are_marked_input():
    inv = estimate_investment(spec(acquisition_price=30e6, renovation_cost=20e6, preopening_cost=3e6), PRICES)
    assert inv.total == 53e6
    assert inv.acquisition.kind == inv.renovation.kind == inv.preopening.kind == "input"
    assert inv.renovation_low == inv.renovation_high == 20e6


def test_estimates_from_unit_tables():
    inv = estimate_investment(spec(renovation_grade="standard"), PRICES)
    assert inv.acquisition.value == 12e6 and inv.acquisition.kind == "estimate"
    assert "テスト用架空単価" in inv.acquisition.source
    assert (inv.renovation_low, inv.renovation.value, inv.renovation_high) == pytest.approx((12e6, 18e6, 26.4e6))
    assert inv.renovation.kind == "estimate"
    assert inv.preopening.value == 2e6 and inv.preopening.kind == "estimate"


def test_missing_unit_price_row_raises_helpful_error():
    s = spec(location={"prefecture": "未登録県", "municipality": "x", "lat": 35.0, "lon": 135.0})
    with pytest.raises(ValueError, match="取得価格を入力"):
        estimate_investment(s, PRICES)


def test_replacement_cost_estimated_from_new_build_unit_price():
    inv = estimate_investment(spec(), PRICES)  # 木造 250,000 円/m² × 120 m²
    assert inv.building_replacement_cost.value == 30e6
    assert inv.building_replacement_cost.kind == "estimate"


def test_replacement_cost_input_takes_precedence():
    s = spec(building={"structure": "wood", "age_years": 40, "replacement_cost": 50e6})
    inv = estimate_investment(s, PRICES)
    assert inv.building_replacement_cost.value == 50e6 and inv.building_replacement_cost.kind == "input"
