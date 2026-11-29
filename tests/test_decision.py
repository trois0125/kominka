import pytest

from lodging_model.cashflow import Projection, YearRow
from lodging_model.decision import decide, payback_years


def proj(cash, equity, total) -> Projection:
    rows, cum = [], 0.0
    for i, c in enumerate(cash):
        cum += c
        rows.append(YearRow(i + 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, c, cum))
    return Projection("pessimistic", rows, equity, total)


def test_payback_interpolates_within_year():
    assert payback_years([-1, 4, 4, 4], 10) == pytest.approx(3.75)


def test_payback_none_when_not_reached():
    assert payback_years([1, 1, 1], 10) is None


def test_payback_zero_target_is_zero():
    assert payback_years([1, 1], 0) == 0


def test_year1_loss_allowed_but_later_loss_fails():
    ok = decide(proj([-5e6] + [6e6] * 9, equity=10e6, total=30e6), "equity", 5)
    assert ok.checks[0].passed
    ng = decide(proj([1e6, -1e5] + [6e6] * 8, equity=10e6, total=30e6), "equity", 5)
    assert not ng.checks[0].passed and "2年目" in ng.checks[0].detail
    assert not ng.go


def test_basis_switch_changes_verdict():
    p = proj([-5e6] + [6e6] * 9, equity=10e6, total=30e6)
    assert decide(p, "equity", 5).go is True
    total = decide(p, "total", 5)
    assert total.go is False and total.basis == "total"
    assert total.payback_equity == pytest.approx(3.5)
    assert total.payback_total == pytest.approx(6 + 5 / 6)


def test_never_paid_back_is_no_go_with_message():
    d = decide(proj([1e5] * 10, equity=10e6, total=30e6), "equity", 5)
    assert not d.go and d.checks[1].detail == "10年以内に回収できず"
    assert d.payback_equity is None


def test_zero_target_still_requires_recovering_losses():
    assert payback_years([-1e6] + [1e5] * 9, 0) is None
    assert payback_years([-1e6, 2e6], 0) == pytest.approx(1.5)


def test_zero_equity_with_unrecovered_loss_is_no_go():
    d = decide(proj([-1e6] + [1e5] * 9, equity=0, total=30e6), "equity", 5)
    assert d.payback_equity is None and not d.go


def test_payback_display_never_contradicts_check():
    # 累積 0,2,4,6,8 → 10 に届くのは 5 年目の後、6 年目に 0.04 年分
    d = decide(proj([0, 2, 2, 2, 2, 50] + [1] * 4, equity=10.08, total=100), "equity", 5)
    assert not d.checks[1].passed
    assert "5.1 年" in d.checks[1].detail
