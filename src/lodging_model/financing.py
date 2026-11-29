"""借入額と返済表。"""
from dataclasses import dataclass
from typing import Literal

from .config import FinancingSpec


@dataclass(frozen=True)
class LoanYear:
    interest: float
    principal: float


def resolve_loan_amount(fin: FinancingSpec, total_investment: float,
                        equity_ratio_override: float | None = None) -> float:
    if equity_ratio_override is not None:
        loan = total_investment * (1 - equity_ratio_override)
    elif fin.equity_ratio is not None:
        loan = total_investment * (1 - fin.equity_ratio)
    else:
        loan = float(fin.loan_amount)
    if loan > total_investment + 1e-6:
        raise ValueError(f"借入額 {loan:,.0f} 円が総投資額 {total_investment:,.0f} 円を超えています")
    return loan


def loan_schedule(principal: float, annual_rate: float, years: int,
                  method: Literal["annuity", "equal_principal"], horizon: int) -> list[LoanYear]:
    """月次で返済を計算し、年ごとに集計する。完済後と計算期間外は 0。"""
    n = years * 12
    r = annual_rate / 12
    balance = principal
    if method == "annuity":
        payment = principal / n if r == 0 else principal * r / (1 - (1 + r) ** -n)
    interest_y = [0.0] * horizon
    principal_y = [0.0] * horizon
    for k in range(min(n, horizon * 12)):
        interest = balance * r
        if method == "annuity":
            repay = payment - interest
        else:
            repay = principal / n
        if k == n - 1:
            repay = balance
        balance -= repay
        interest_y[k // 12] += interest
        principal_y[k // 12] += repay
    return [LoanYear(i, p) for i, p in zip(interest_y, principal_y)]
