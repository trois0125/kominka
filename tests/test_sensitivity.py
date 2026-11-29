import pytest

from lodging_model.sensitivity import sensitivity


def test_sensitivity_rows_and_order():
    rows = sensitivity(lambda adj: 4.0 / adj.adr_multiplier)
    assert [r.label for r in rows] == ["単価 ±10%", "稼働率 ±5pt", "運営費 ±10%", "改修費 ±20%", "金利 ±1pt"]
    assert rows[0].payback_down == pytest.approx(4.0 / 0.9)
    assert rows[0].payback_up == pytest.approx(4.0 / 1.1)


def test_sensitivity_passes_through_none():
    rows = sensitivity(lambda adj: None if adj.annual_rate_delta > 0 else 3.0)
    assert rows[4].payback_up is None and rows[4].payback_down == 3.0
