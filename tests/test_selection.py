from datetime import date

import pytest

from lodging_model.comps import Comp, CompMonth
from lodging_model.config import PropertySpec
from lodging_model.selection import InsufficientCompsError, haversine_km, select_comps

KM_PER_DEG_LAT = 111.195


def spec_at(lat: float, lon: float, capacity: int = 6, facility_type: str = "vacation_rental",
            features=()) -> PropertySpec:
    return PropertySpec.model_validate({
        "features": list(features),
        "name": "候補", "facility_type": facility_type, "rooms": 1, "capacity": capacity, "floor_area_m2": 100,
        "location": {"prefecture": "サンプル県", "municipality": "サンプル市", "lat": lat, "lon": lon},
        "building": {"structure": "wood", "age_years": 40},
        "financing": {"equity_ratio": 0.3, "annual_rate": 0.01, "years": 10},
        "opening": "2027-04-01",
    })


def make_comp(i: int, dist_km: float, capacity: int = 6, facility_type: str = "vacation_rental",
              features=()) -> Comp:
    months = {m: CompMonth(m, 20000, 0.5, False) for m in range(1, 13)}
    return Comp(f"C{i:03d}", f"比較{i}", 35.0 + dist_km / KM_PER_DEG_LAT, 135.0, "サンプル県",
                facility_type, 1, capacity, 100, 10, 4.5, "テスト", date(2026, 11, 1), months,
                features=frozenset(features))


def comps_at_distances(dists, **kw):
    return [make_comp(i, d, **kw) for i, d in enumerate(dists)]


def test_haversine_tokyo_osaka_about_400km():
    assert haversine_km(35.6812, 139.7671, 34.7025, 135.4959) == pytest.approx(403, abs=5)


def test_selection_stops_at_first_radius_with_enough_comps():
    sel = select_comps(spec_at(35.0, 135.0), comps_at_distances([3] * 4 + [8] * 7 + [15] * 3))
    assert sel.radius_km == 10 and sel.widened and not sel.insufficient and len(sel.comps) == 11


def test_selection_not_widened_when_first_radius_suffices():
    sel = select_comps(spec_at(35.0, 135.0), comps_at_distances([2] * 10))
    assert sel.radius_km == 5 and not sel.widened


def test_selection_filters_facility_type_and_capacity_band():
    comps = (comps_at_distances([1] * 10)
             + [make_comp(100, 1, capacity=2)]
             + [make_comp(101, 1, facility_type="hotel")])
    sel = select_comps(spec_at(35.0, 135.0), comps)
    ids = {c.comp_id for c in sel.comps}
    assert "C100" not in ids and "C101" not in ids and len(ids) == 10
    assert "定員" in sel.criteria


def test_selection_flags_insufficient_when_under_min_at_max_radius():
    sel = select_comps(spec_at(35.0, 135.0), comps_at_distances([30] * 3))
    assert sel.insufficient and sel.radius_km == 50 and len(sel.comps) == 3


def test_selection_raises_when_no_comps_match():
    with pytest.raises(InsufficientCompsError, match="50 km"):
        select_comps(spec_at(35.0, 135.0), comps_at_distances([80] * 5))


def test_property_with_features_compared_only_to_comps_having_them():
    comps = ([make_comp(i, 1, features=["onsen"]) for i in range(10)]
             + [make_comp(100 + i, 1, features=["onsen", "sauna"]) for i in range(2)]
             + [make_comp(200 + i, 1) for i in range(10)])
    sel = select_comps(spec_at(35.0, 135.0, features=["onsen"]), comps)
    assert len(sel.comps) == 12 and all("onsen" in c.features for c in sel.comps)
    assert "温泉" in sel.criteria


def test_plain_property_compared_only_to_plain_comps():
    comps = [make_comp(i, 1, features=["sauna"]) for i in range(5)] + [make_comp(100 + i, 1) for i in range(10)]
    sel = select_comps(spec_at(35.0, 135.0), comps)
    assert len(sel.comps) == 10 and all(not c.features for c in sel.comps)
    assert "設備なし" in sel.criteria
