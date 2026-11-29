import pytest

from lodging_model.breakeven import find_breakevens


def lever(results, name):
    return next(b for b in results if b.lever == name)


def test_breakeven_returns_four_levers_in_order():
    assert [b.lever for b in find_breakevens(lambda adj: False)] == [
        "occupancy_delta", "adr_multiplier", "renovation_multiplier", "equity_ratio"]


def test_breakeven_occupancy_threshold_found_on_grid():
    r = lever(find_breakevens(lambda adj: adj.occupancy_delta >= 0.073), "occupancy_delta")
    assert r.current_go is False and r.threshold == pytest.approx(0.075)
    assert r.unit == "ポイント"


def test_breakeven_none_when_unreachable():
    r = lever(find_breakevens(lambda adj: False), "adr_multiplier")
    assert r.threshold is None


def test_breakeven_renovation_reduction_threshold():
    r = lever(find_breakevens(lambda adj: adj.renovation_multiplier <= 0.7), "renovation_multiplier")
    assert r.threshold == pytest.approx(0.70)


def test_breakeven_margin_when_already_go():
    r = lever(find_breakevens(lambda adj: adj.occupancy_delta >= -0.12), "occupancy_delta")
    assert r.current_go and r.threshold == pytest.approx(-0.12)


def test_equity_ratio_range_reported_when_go():
    def is_go(adj):
        return adj.equity_ratio is None or 0.2 <= adj.equity_ratio <= 0.6
    r = lever(find_breakevens(is_go), "equity_ratio")
    assert r.current_go and r.threshold == pytest.approx(0.2)
    assert "20%" in r.label and "60%" in r.label
