"""物件 1 件の評価を最初から最後まで実行する。"""
from dataclasses import dataclass
from pathlib import Path

from .breakeven import BreakevenResult, find_breakevens
from .capex import InitialInvestment, estimate_investment
from .cashflow import Adjustments, Projection, project
from .comps import CompSource
from .config import SCENARIOS, PropertySpec, Scenario
from .decision import Decision, decide
from .estimation import Estimator, QuantileEstimator, ScenarioDrivers
from .opex import OpexItem, apply_overrides, load_opex_template
from .seasonality import SeasonalIndex, load_seasonal_index
from .selection import CompSelection, select_comps
from .sensitivity import SensitivityRow, sensitivity


@dataclass(frozen=True)
class EvaluationResult:
    spec: PropertySpec
    selection: CompSelection
    seasonal: SeasonalIndex
    drivers: ScenarioDrivers
    opex_items: list[OpexItem]
    investment: InitialInvestment
    projections: dict[Scenario, Projection]
    decision: Decision
    breakevens: list[BreakevenResult]
    sensitivity: list[SensitivityRow]


def evaluate(spec: PropertySpec, source: CompSource, seasonality_path: Path, unit_prices_path: Path,
             estimator: Estimator | None = None) -> EvaluationResult:
    a = spec.assumptions
    selection = select_comps(spec, source.load())
    seasonal = load_seasonal_index(seasonality_path, spec.location.prefecture, spec.facility_type)
    drivers = (estimator or QuantileEstimator()).estimate(selection, spec, seasonal)
    opex_items = apply_overrides(load_opex_template(spec.facility_type), spec.opex_overrides)
    inv = estimate_investment(spec, unit_prices_path)
    projections = {s: project(spec, drivers[s], opex_items, inv, s) for s in SCENARIOS}
    decision = decide(projections["pessimistic"], spec.payback_basis, a.payback_limit_years)

    def judge(adj: Adjustments) -> Decision:
        p = project(spec, drivers["pessimistic"], opex_items, inv, "pessimistic", adj)
        return decide(p, spec.payback_basis, a.payback_limit_years)

    def payback(adj: Adjustments) -> float | None:
        d = judge(adj)
        return d.payback_equity if d.basis == "equity" else d.payback_total

    return EvaluationResult(
        spec, selection, seasonal, drivers, opex_items, inv, projections, decision,
        find_breakevens(lambda adj: judge(adj).go), sensitivity(payback))
