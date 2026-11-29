from pathlib import Path

import pytest

from lodging_model.seasonality import load_seasonal_index

FIXTURES = Path(__file__).parent / "fixtures"


def test_seasonal_index_normalized_to_mean_one():
    idx = load_seasonal_index(FIXTURES / "seasonality_small.csv", "サンプル県", "vacation_rental")
    assert set(idx.factors) == set(range(1, 13))
    assert sum(idx.factors.values()) / 12 == pytest.approx(1.0)
    assert idx.factors[8] > idx.factors[1]
    assert "テスト用架空統計" in idx.source


def test_seasonal_index_missing_rows_raise():
    with pytest.raises(ValueError, match="ryokan"):
        load_seasonal_index(FIXTURES / "seasonality_small.csv", "サンプル県", "ryokan")
