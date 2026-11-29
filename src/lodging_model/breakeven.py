"""逆算（損益分岐）。判定関数の単調性を仮定せず、格子を総当たりする。"""
from dataclasses import dataclass
from typing import Callable

from .cashflow import Adjustments


@dataclass(frozen=True)
class BreakevenResult:
    lever: str
    label: str
    current_go: bool
    threshold: float | None
    unit: str


def _grid(start: float, stop: float, step: float) -> list[float]:
    n = round(abs(stop - start) / step)
    sign = 1 if stop >= start else -1
    return [round(start + sign * i * step, 6) for i in range(n + 1)]


def _first(values: list[float], pred: Callable[[float], bool]) -> float | None:
    return next((v for v in values if pred(v)), None)


def _last_consecutive(values: list[float], pred: Callable[[float], bool]) -> float | None:
    last = None
    for v in values:
        if not pred(v):
            break
        last = v
    return last


def find_breakevens(is_go: Callable[[Adjustments], bool]) -> list[BreakevenResult]:
    current = is_go(Adjustments())
    results: list[BreakevenResult] = []

    # (lever, 名称, 単位, 改善方向の格子, 悪化方向の格子, Adjustments の作り方)
    levers = [
        ("occupancy_delta", "稼働率", "ポイント", _grid(0, 0.5, 0.005), _grid(0, -0.5, 0.005),
         lambda v: Adjustments(occupancy_delta=v)),
        ("adr_multiplier", "単価", "%", _grid(1.0, 3.0, 0.01), _grid(1.0, 0.0, 0.01),
         lambda v: Adjustments(adr_multiplier=v)),
        ("renovation_multiplier", "改修費", "%", _grid(1.0, 0.0, 0.01), _grid(1.0, 3.0, 0.01),
         lambda v: Adjustments(renovation_multiplier=v)),
    ]
    for key, name, unit, improve, worsen, make in levers:
        pred = lambda v, make=make: is_go(make(v))
        if current:
            threshold = _last_consecutive(worsen, pred)
            label = f"{name}がここまで悪化しても Go を保てる"
        else:
            threshold = _first(improve, pred)
            label = f"{name}がここまで改善すれば Go"
        results.append(BreakevenResult(key, label, current, threshold, unit))

    ratios = _grid(0.0, 1.0, 0.01)
    passing = [v for v in ratios if is_go(Adjustments(equity_ratio=v))]
    if passing:
        label = f"自己資金比率 {passing[0] * 100:.0f}%〜{passing[-1] * 100:.0f}% で Go"
        threshold = passing[0]
    else:
        label = "自己資金比率をどう変えても Go にならない"
        threshold = None
    results.append(BreakevenResult("equity_ratio", label, current, threshold, "%"))
    return results
