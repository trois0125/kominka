from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from lodging_model.config import FinancingSpec, PropertySpec, load_property

FIXTURES = Path(__file__).parent / "fixtures"


def make_spec(**overrides) -> PropertySpec:
    data = yaml.safe_load((FIXTURES / "property_minimal.yaml").read_text(encoding="utf-8"))
    data.update(overrides)
    return PropertySpec.model_validate(data)


def test_load_minimal_property_uses_spec_defaults():
    spec = load_property(FIXTURES / "property_minimal.yaml")
    a = spec.assumptions
    assert (a.pessimistic_quantile, a.base_quantile, a.optimistic_quantile) == (0.25, 0.5, 0.75)
    assert a.min_comps == 10
    assert a.ramp_up == [0.6, 0.8, 1.0]
    assert (a.horizon_years, a.payback_limit_years) == (10, 5)
    assert spec.payback_basis == "equity"
    assert spec.available_nights_per_year == 365


def test_financing_requires_exactly_one_of_loan_amount_or_equity_ratio():
    with pytest.raises(ValidationError):
        FinancingSpec(loan_amount=1e7, equity_ratio=0.3, annual_rate=0.01, years=10)
    with pytest.raises(ValidationError):
        FinancingSpec(annual_rate=0.01, years=10)


def test_equity_ratio_must_be_between_0_and_1():
    with pytest.raises(ValidationError):
        FinancingSpec(equity_ratio=1.2, annual_rate=0.01, years=10)


def test_available_nights_must_be_1_to_365():
    with pytest.raises(ValidationError):
        make_spec(available_nights_per_year=0)
    with pytest.raises(ValidationError):
        make_spec(available_nights_per_year=366)
