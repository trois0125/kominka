from datetime import date

import pytest

from lodging_model.capex import InitialInvestment
from lodging_model.cashflow import Adjustments, project
from lodging_model.config import PropertySpec
from lodging_model.estimation import MonthlyDrivers
from lodging_model.opex import load_opex_template
from lodging_model.provenance import Sourced


def make_spec(**overrides) -> PropertySpec:
    data = {
        "name": "候補", "facility_type": "vacation_rental", "rooms": 1, "capacity": 6, "floor_area_m2": 120,
        "location": {"prefecture": "サンプル県", "municipality": "サンプル市", "lat": 35.0, "lon": 135.0},
        "building": {"structure": "wood", "age_years": 40},
        "financing": {"equity_ratio": 1.0, "annual_rate": 0.0, "years": 10},
        "opening": "2025-01-01",
        "assumptions": {"ota_commission_rate": 0.0, "payment_fee_rate": 0.0},
    }
    data.update(overrides)
    return PropertySpec.model_validate(data)


def drivers(adr_by_month, occ_by_month) -> MonthlyDrivers:
    return MonthlyDrivers({m: Sourced(adr_by_month[m], "comps", "t") for m in range(1, 13)},
                          {m: Sourced(occ_by_month[m], "comps", "t") for m in range(1, 13)})


def flat_drivers(adr, occ):
    return drivers({m: adr for m in range(1, 13)}, {m: occ for m in range(1, 13)})


def inv(acq=0.0, ren=0.0, pre=0.0) -> InitialInvestment:
    return InitialInvestment(Sourced(acq, "input", ""), Sourced(ren, "input", ""), ren, ren, Sourced(pre, "input", ""))


def test_ramp_up_applies_06_08_10_by_year():
    p = project(make_spec(), flat_drivers(10000, 0.5), [], inv(), "base")
    assert [r.room_revenue for r in p.rows[:4]] == pytest.approx(
        [365 * 5000 * 0.6, 365 * 5000 * 0.8, 365 * 5000 * 1.0, 366 * 5000 * 1.0])


def test_july_opening_year1_spans_july_to_june():
    jul_dec = {m: (1.0 if m >= 7 else 0.0) for m in range(1, 13)}
    p = project(make_spec(opening="2027-07-01"), drivers({m: 10000 for m in range(1, 13)}, jul_dec),
                [], inv(), "base")
    assert p.rows[0].room_revenue == pytest.approx(184 * 10000 * 0.6)


def test_cash_flow_identity_holds_every_year():
    s = make_spec(financing={"equity_ratio": 0.3, "annual_rate": 0.015, "years": 15},
                  assumptions={})
    p = project(s, flat_drivers(25000, 0.55), load_opex_template("vacation_rental"),
                inv(15e6, 18e6, 2e6), "pessimistic")
    assert len(p.rows) == 10 and p.scenario == "pessimistic"
    for r in p.rows:
        assert r.cash_flow == pytest.approx(r.operating_profit + r.depreciation - r.interest - r.principal - r.tax)
        assert r.operating_profit == pytest.approx(r.net_revenue - r.opex - r.depreciation)
        assert r.pretax == pytest.approx(r.operating_profit - r.interest)
    assert p.rows[-1].cumulative_cash_flow == pytest.approx(sum(r.cash_flow for r in p.rows))
    assert p.equity == pytest.approx(35e6 * 0.3) and p.total_investment == pytest.approx(35e6)


def test_equity_and_total_reflect_adjustments():
    s = make_spec(financing={"equity_ratio": 0.3, "annual_rate": 0.01, "years": 10})
    p = project(s, flat_drivers(10000, 0.5), [], inv(25e6, 20e6, 5e6), "base",
                Adjustments(renovation_multiplier=0.5, equity_ratio=0.5))
    assert (p.total_investment, p.equity) == pytest.approx((40e6, 20e6))


def test_adr_and_occupancy_adjustments():
    base = project(make_spec(), flat_drivers(10000, 0.5), [], inv(), "base")
    adj = project(make_spec(), flat_drivers(10000, 0.5), [], inv(), "base",
                  Adjustments(adr_multiplier=1.1, occupancy_delta=0.1))
    assert adj.rows[2].room_revenue == pytest.approx(base.rows[2].room_revenue * 1.1 * 0.6 / 0.5)


def test_fixed_loan_capped_when_renovation_adjustment_shrinks_total():
    s = make_spec(financing={"loan_amount": 40e6, "annual_rate": 0.01, "years": 10})
    p = project(s, flat_drivers(10000, 0.5), [], inv(25e6, 20e6, 5e6), "base",
                Adjustments(renovation_multiplier=0.4))
    assert p.total_investment == pytest.approx(38e6)
    assert p.equity == pytest.approx(0)


def test_adjusted_occupancy_capped_before_ramp():
    p = project(make_spec(), flat_drivers(10000, 0.9), [], inv(), "base", Adjustments(occupancy_delta=0.3))
    assert p.rows[0].room_revenue == pytest.approx(365 * 10000 * 1.0 * 0.6)
    assert p.rows[1].room_revenue == pytest.approx(365 * 10000 * 1.0 * 0.8)
