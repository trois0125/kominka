import pytest

from lodging_model.config import FinancingSpec
from lodging_model.financing import LoanYear, loan_schedule, resolve_loan_amount


def test_annuity_hand_calculated_10m_1pct_10y():
    s = loan_schedule(10_000_000, 0.01, 10, "annuity", horizon=12)
    assert s[0].interest == pytest.approx(95_627.97, abs=1)
    assert s[0].principal == pytest.approx(955_621.48, abs=1)
    assert sum(y.principal for y in s) == pytest.approx(10_000_000, abs=1)
    assert s[10] == LoanYear(0, 0) and len(s) == 12


def test_equal_principal_year1():
    s = loan_schedule(12_000_000, 0.012, 10, "equal_principal", horizon=10)
    assert s[0].principal == pytest.approx(1_200_000)
    assert sum(y.principal for y in s) == pytest.approx(12_000_000)


def test_zero_rate_annuity():
    s = loan_schedule(1_200_000, 0.0, 1, "annuity", horizon=2)
    assert s[0] == LoanYear(pytest.approx(0), pytest.approx(1_200_000))


def test_loan_term_longer_than_horizon_is_truncated():
    s = loan_schedule(10_000_000, 0.01, 30, "annuity", horizon=10)
    assert len(s) == 10 and s[9].principal > 0


def test_loan_from_equity_ratio_and_overflow_rejected():
    assert resolve_loan_amount(FinancingSpec(equity_ratio=0.3, annual_rate=0.01, years=10), 50e6) == pytest.approx(35e6)
    assert resolve_loan_amount(FinancingSpec(loan_amount=10e6, annual_rate=0.01, years=10), 50e6,
                               equity_ratio_override=0.5) == pytest.approx(25e6)
    with pytest.raises(ValueError):
        resolve_loan_amount(FinancingSpec(loan_amount=60e6, annual_rate=0.01, years=10), 50e6)
