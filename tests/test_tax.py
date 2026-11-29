import pytest

from lodging_model.tax import annual_taxes


def test_tax_loss_carryforward():
    assert annual_taxes([-1_000_000, 600_000, 1_000_000], 0.3) == pytest.approx([0, 0, 180_000])


def test_tax_no_losses():
    assert annual_taxes([1_000_000, 0], 0.3) == pytest.approx([300_000, 0])
