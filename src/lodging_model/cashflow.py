"""シナリオ別の年次収支（開業月起点の 12 か月 = 1 年）。"""
from dataclasses import dataclass

from .capex import InitialInvestment
from .config import PropertySpec, Scenario
from .depreciation import depreciation_schedule
from .estimation import MonthlyDrivers
from .financing import loan_schedule, resolve_loan_amount
from .opex import OpexItem, annual_opex
from .revenue import month_revenue, operating_days
from .tax import DEFAULT_TAX_RATES, annual_taxes


@dataclass(frozen=True)
class Adjustments:
    adr_multiplier: float = 1.0
    occupancy_delta: float = 0.0
    opex_multiplier: float = 1.0
    renovation_multiplier: float = 1.0
    equity_ratio: float | None = None
    annual_rate_delta: float = 0.0


@dataclass(frozen=True)
class YearRow:
    year: int
    room_revenue: float
    net_revenue: float
    opex: float
    depreciation: float
    operating_profit: float
    interest: float
    principal: float
    pretax: float
    tax: float
    cash_flow: float
    cumulative_cash_flow: float


@dataclass(frozen=True)
class Projection:
    scenario: Scenario
    rows: list[YearRow]
    equity: float
    total_investment: float


def _month_iter(start_year: int, start_month: int, count: int):
    y, m = start_year, start_month
    for _ in range(count):
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def project(spec: PropertySpec, drivers: MonthlyDrivers, opex_items: list[OpexItem],
            inv: InitialInvestment, scenario: Scenario, adj: Adjustments = Adjustments()) -> Projection:
    a = spec.assumptions
    horizon = a.horizon_years

    total = inv.acquisition.value + inv.renovation.value * adj.renovation_multiplier + inv.preopening.value
    if adj.renovation_multiplier != 1.0 and adj.equity_ratio is None and spec.financing.loan_amount is not None:
        # 借入額固定の物件で改修費を下げる調整をしたとき、借入は総投資額を上限とする
        loan = min(spec.financing.loan_amount, total)
    else:
        loan = resolve_loan_amount(spec.financing, total, equity_ratio_override=adj.equity_ratio)
    equity = total - loan
    rate = max(0.0, spec.financing.annual_rate + adj.annual_rate_delta)
    loans = loan_schedule(loan, rate, spec.financing.years, spec.financing.method, horizon)
    dep = depreciation_schedule(inv, spec.building, horizon, adj.renovation_multiplier)

    months = list(_month_iter(spec.opening.year, spec.opening.month, horizon * 12))
    yearly = []
    for y in range(horizon):
        ramp = a.ramp_up[min(y, len(a.ramp_up) - 1)]
        room = net = occupied = bookings = 0.0
        for cal_year, m in months[y * 12:(y + 1) * 12]:
            occ = min(1.0, max(0.0, drivers.occupancy[m].value + adj.occupancy_delta))
            r = month_revenue(spec.rooms, drivers.adr[m].value * adj.adr_multiplier, occ,
                              operating_days(cal_year, m, spec.available_nights_per_year), ramp, a)
            room += r.room_revenue
            net += r.net_revenue
            occupied += r.occupied_room_nights
            bookings += r.bookings
        opex = sum(annual_opex(opex_items, spec.rooms, net, occupied, bookings, adj.opex_multiplier).values())
        yearly.append((room, net, opex))

    pretax = [net - opex - dep[y] - loans[y].interest for y, (_, net, opex) in enumerate(yearly)]
    rate_tax = spec.tax.effective_rate if spec.tax.effective_rate is not None else DEFAULT_TAX_RATES[spec.tax.entity]
    taxes = annual_taxes(pretax, rate_tax)

    rows: list[YearRow] = []
    cumulative = 0.0
    for y, (room, net, opex) in enumerate(yearly):
        op = net - opex - dep[y]
        cf = op + dep[y] - loans[y].interest - loans[y].principal - taxes[y]
        cumulative += cf
        rows.append(YearRow(y + 1, room, net, opex, dep[y], op, loans[y].interest, loans[y].principal,
                            pretax[y], taxes[y], cf, cumulative))
    return Projection(scenario, rows, equity, total)
