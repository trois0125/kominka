"""回収年数と Go/No-Go 判定（悲観シナリオで判定する）。"""
import math
from dataclasses import dataclass
from typing import Literal

from .cashflow import Projection

Basis = Literal["equity", "total"]
BASIS_LABELS = {"equity": "自己資金", "total": "総投資額"}


def payback_years(cash_flows: list[float], target: float) -> float | None:
    """累積手元資金が初めて target 以上になる時点（年、年内は線形補間）。届かなければ None。

    target が 0 以下（自己資金ゼロ）でも、途中の赤字を取り戻すまでは回収とみなさない。
    """
    cumulative = 0.0
    for i, cf in enumerate(cash_flows):
        prev = cumulative
        cumulative += cf
        if cumulative >= target:
            if prev >= target or cf <= 0:
                return float(i)
            return i + (target - prev) / cf
    return None


def format_years(v: float) -> str:
    """回収年数の表示。0.1 年単位で切り上げ、判定（≤ 期限）と表示が食い違わないようにする。"""
    return f"{math.ceil(v * 10 - 1e-9) / 10:.1f} 年"


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class Decision:
    go: bool
    checks: list[Check]
    payback_equity: float | None
    payback_total: float | None
    basis: Basis


def decide(pessimistic: Projection, basis: Basis, limit_years: int) -> Decision:
    rows = pessimistic.rows
    flows = [r.cash_flow for r in rows]
    negatives = [r for r in rows[1:] if r.cash_flow <= 0]
    if negatives:
        detail = "、".join(f"{r.year}年目 {r.cash_flow:,.0f} 円" for r in negatives) + " がマイナス"
    else:
        detail = f"2年目〜{len(rows)}年目のすべての年でプラス"
    cf_check = Check("2年目以降の手元資金がプラス", not negatives, detail)

    pb_equity = payback_years(flows, pessimistic.equity)
    pb_total = payback_years(flows, pessimistic.total_investment)
    chosen = pb_equity if basis == "equity" else pb_total
    if chosen is None:
        pb_detail = f"{len(rows)}年以内に回収できず"
    else:
        pb_detail = f"{BASIS_LABELS[basis]}基準で {format_years(chosen)}（基準 {limit_years} 年以内）"
    pb_check = Check("回収年数", chosen is not None and chosen <= limit_years, pb_detail)

    checks = [cf_check, pb_check]
    return Decision(all(c.passed for c in checks), checks, pb_equity, pb_total, basis)
