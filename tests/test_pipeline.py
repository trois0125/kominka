from pathlib import Path

import pytest

from lodging_model.comps import CsvCompSource
from lodging_model.config import load_property
from lodging_model.estimation import MonthlyDrivers
from lodging_model.pipeline import evaluate
from lodging_model.provenance import Sourced

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples" / "properties"
SAMPLE = ROOT / "data" / "sample"


def run(name, estimator=None):
    return evaluate(load_property(EXAMPLES / f"{name}.yaml"), CsvCompSource(SAMPLE / "comps.csv"),
                    SAMPLE / "seasonality.csv", SAMPLE / "acquisition_unit_prices.csv", estimator)


@pytest.mark.parametrize("name", ["vacation_rental", "hotel", "ryokan"])
def test_evaluate_examples_end_to_end(name):
    r = run(name)
    assert set(r.projections) == {"pessimistic", "base", "optimistic"}
    assert r.projections["pessimistic"].rows[2].room_revenue <= r.projections["base"].rows[2].room_revenue
    assert r.projections["base"].rows[2].room_revenue <= r.projections["optimistic"].rows[2].room_revenue
    assert len(r.breakevens) == 4 and len(r.sensitivity) == 5
    assert r.decision.basis == "equity"
    assert len(r.selection.comps) >= 1


def test_ryokan_override_marked_as_input():
    r = run("ryokan")
    staff = next(i for i in r.opex_items if i.key == "staff")
    assert staff.amount.kind == "input"


class StubEstimator:
    def estimate(self, selection, spec, seasonal):
        d = MonthlyDrivers({m: Sourced(12345, "estimate", "stub") for m in range(1, 13)},
                           {m: Sourced(0.5, "estimate", "stub") for m in range(1, 13)})
        return {"pessimistic": d, "base": d, "optimistic": d}


def test_custom_estimator_is_used():
    r = run("hotel", StubEstimator())
    assert r.drivers["base"].adr[1].value == 12345 and r.drivers["base"].adr[1].source == "stub"
