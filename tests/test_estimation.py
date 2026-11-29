from datetime import date

import pytest

from lodging_model.comps import Comp, CompMonth
from lodging_model.config import PropertySpec
from lodging_model.estimation import QuantileEstimator
from lodging_model.seasonality import SeasonalIndex
from lodging_model.selection import CompSelection

SPEC = PropertySpec.model_validate({
    "name": "候補", "facility_type": "vacation_rental", "rooms": 1, "capacity": 6, "floor_area_m2": 100,
    "location": {"prefecture": "サンプル県", "municipality": "サンプル市", "lat": 35.0, "lon": 135.0},
    "building": {"structure": "wood", "age_years": 40},
    "financing": {"equity_ratio": 0.3, "annual_rate": 0.01, "years": 10},
    "opening": "2027-04-01",
})
FLAT = SeasonalIndex({m: 1.0 for m in range(1, 13)}, "フラット")


def comp(i, adr_by_month, occ=0.5, actual=True):
    months = {m: CompMonth(m, a, occ, actual) for m, a in adr_by_month.items()}
    return Comp(f"C{i}", f"比較{i}", 35.0, 135.0, "サンプル県", "vacation_rental", 1, 6, 100, 10, 4.5,
                "テスト", date(2026, 11, 1), months)


def selection(comps):
    return CompSelection(comps, 5, False, False, "テスト条件")


def test_quantile_estimator_uses_monthly_quantiles_when_enough_comps():
    comps = [comp(i, {m: a for m in range(1, 13)}) for i, a in enumerate([10000, 20000, 30000, 40000, 50000])]
    d = QuantileEstimator().estimate(selection(comps), SPEC, FLAT)
    assert d["pessimistic"].adr[8].value == 20000
    assert d["base"].adr[8].value == 30000
    assert d["optimistic"].adr[8].value == 40000
    assert d["pessimistic"].adr[8].kind == "comps"
    assert "5 件" in d["pessimistic"].adr[8].source and "8 月" in d["pessimistic"].adr[8].source


def test_quantile_estimator_falls_back_to_seasonal_index_for_sparse_month():
    full = {m: 20000 for m in range(1, 13)}
    no_feb = {m: 20000 for m in range(1, 13) if m != 2}
    comps = [comp(i, full) for i in range(2)] + [comp(i + 2, no_feb) for i in range(5)]
    idx = SeasonalIndex({m: (0.6 if m == 2 else 1.0) for m in range(1, 13)}, "テスト統計")
    d = QuantileEstimator().estimate(selection(comps), SPEC, idx)
    assert d["base"].occupancy[2].value == pytest.approx(0.30)
    assert d["base"].occupancy[2].kind == "statistic"
    assert "テスト統計" in d["base"].occupancy[2].source
    assert d["base"].adr[2].value == pytest.approx(20000)
    assert d["base"].occupancy[3].kind == "comps"


def test_fallback_occupancy_is_capped_at_one():
    comps = [comp(i, {1: 20000}, occ=0.8) for i in range(5)]
    idx = SeasonalIndex({m: 1.5 for m in range(1, 13)}, "テスト統計")
    d = QuantileEstimator().estimate(selection(comps), SPEC, idx)
    assert d["base"].occupancy[7].value == 1.0


def test_estimated_comp_occupancy_is_labelled_estimate_not_actual():
    comps = [comp(i, {m: 20000 for m in range(1, 13)}, actual=(i < 2)) for i in range(5)]
    d = QuantileEstimator().estimate(selection(comps), SPEC, FLAT)
    occ = d["base"].occupancy[5]
    assert occ.kind == "estimate"
    assert "5 件中 3 件が推計稼働率" in occ.source
    assert d["base"].adr[5].kind == "comps"


def test_all_actual_comp_occupancy_stays_comps():
    comps = [comp(i, {m: 20000 for m in range(1, 13)}) for i in range(5)]
    assert QuantileEstimator().estimate(selection(comps), SPEC, FLAT)["base"].occupancy[5].kind == "comps"


def test_fallback_adr_is_comps_derived_not_statistic():
    comps = [comp(i, {1: 20000}) for i in range(5)]
    d = QuantileEstimator().estimate(selection(comps), SPEC, FLAT)
    assert d["base"].adr[7].kind == "comps"


def test_annual_only_comps_use_seasonal_fallback_and_are_estimates():
    comps = [Comp(f"A{i}", "年間のみ", 35.0, 135.0, "サンプル県", "vacation_rental", 1, 6, 100, 10, 4.5,
                  "テスト", date(2026, 12, 1), {}, annual_adr=20000 + i * 1000, annual_occupancy=0.5,
                  annual_occupancy_is_actual=False) for i in range(5)]
    idx = SeasonalIndex({m: (1.4 if m == 8 else 1.0) for m in range(1, 13)}, "AirROI 市場")
    d = QuantileEstimator().estimate(selection(comps), SPEC, idx)
    assert d["base"].adr[8].value == pytest.approx(22000)
    assert d["base"].occupancy[8].value == pytest.approx(0.7)
    assert d["base"].occupancy[8].kind == "estimate"
