"""感度分析（前提を一つずつ動かしたときの回収年数）。"""
from dataclasses import dataclass
from typing import Callable

from .cashflow import Adjustments


@dataclass(frozen=True)
class SensitivityRow:
    label: str
    payback_down: float | None  # 前提をマイナス側に動かしたとき
    payback_up: float | None  # 前提をプラス側に動かしたとき


CASES: list[tuple[str, Adjustments, Adjustments]] = [
    ("単価 ±10%", Adjustments(adr_multiplier=0.9), Adjustments(adr_multiplier=1.1)),
    ("稼働率 ±5pt", Adjustments(occupancy_delta=-0.05), Adjustments(occupancy_delta=0.05)),
    ("運営費 ±10%", Adjustments(opex_multiplier=0.9), Adjustments(opex_multiplier=1.1)),
    ("改修費 ±20%", Adjustments(renovation_multiplier=0.8), Adjustments(renovation_multiplier=1.2)),
    ("金利 ±1pt", Adjustments(annual_rate_delta=-0.01), Adjustments(annual_rate_delta=0.01)),
]


def sensitivity(payback: Callable[[Adjustments], float | None]) -> list[SensitivityRow]:
    return [SensitivityRow(label, payback(down), payback(up)) for label, down, up in CASES]
