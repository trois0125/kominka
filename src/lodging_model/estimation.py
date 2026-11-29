"""比較物件から悲観・基本・楽観の単価・稼働率を推計する。

Estimator を満たすクラスを渡せば推計方法を差し替えられる（第 2 段階の予測モデル用）。
"""
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from .config import SCENARIOS, PropertySpec, Scenario
from .provenance import Sourced
from .seasonality import SeasonalIndex
from .selection import CompSelection


@dataclass(frozen=True)
class MonthlyDrivers:
    adr: dict[int, Sourced]  # 1 客室 1 泊あたり
    occupancy: dict[int, Sourced]


ScenarioDrivers = dict[Scenario, MonthlyDrivers]


class Estimator(Protocol):
    def estimate(self, selection: CompSelection, spec: PropertySpec,
                 seasonal: SeasonalIndex) -> ScenarioDrivers: ...


def _pct_label(q: float) -> str:
    if q == 0.5:
        return "中央値"
    if q < 0.5:
        return f"下位 {q * 100:g}%"
    return f"上位 {(1 - q) * 100:g}%"


class QuantileEstimator:
    """比較物件の分布の分位点を、そのまま各シナリオの値にする（第 1 段階）。"""

    def estimate(self, selection: CompSelection, spec: PropertySpec,
                 seasonal: SeasonalIndex) -> ScenarioDrivers:
        a = spec.assumptions
        comps = selection.comps
        annual_adr = [c.annual_mean("adr") for c in comps]
        annual_occ = [c.annual_mean("occupancy") for c in comps]
        result: ScenarioDrivers = {}
        for scenario in SCENARIOS:
            q = a.quantile_for(scenario)
            label = _pct_label(q)
            adr: dict[int, Sourced] = {}
            occ: dict[int, Sourced] = {}
            for m in range(1, 13):
                month_comps = [c.months[m] for c in comps if m in c.months]
                if len(month_comps) >= a.min_comps_per_month:
                    src = f"比較物件 {len(month_comps)} 件の {m} 月の{label}"
                    n_est = sum(not x.occupancy_is_actual for x in month_comps)
                    occ_note = f"（{len(month_comps)} 件中 {n_est} 件が推計稼働率）" if n_est else "（稼働率はすべて実績）"
                    adr[m] = Sourced(float(np.quantile([x.adr for x in month_comps], q)), "comps", src)
                    occ[m] = Sourced(float(np.quantile([x.occupancy for x in month_comps], q)),
                                     "estimate" if n_est else "comps", src + occ_note)
                else:
                    base_src = f"比較物件 {len(comps)} 件の年間平均の{label}"
                    n_est = sum(any(not x.occupancy_is_actual for x in c.months.values()) for c in comps)
                    occ_note = f"（{len(comps)} 件中 {n_est} 件が推計稼働率を含む）" if n_est else ""
                    adr[m] = Sourced(float(np.quantile(annual_adr, q)), "comps",
                                     f"{base_src}（{m} 月は比較物件データ不足のため季節補正なし）")
                    value = min(1.0, float(np.quantile(annual_occ, q)) * seasonal.factors[m])
                    occ[m] = Sourced(value, "estimate" if n_est else "statistic",
                                     f"{base_src} × 季節係数 {seasonal.factors[m]:.2f}（{seasonal.source}）{occ_note}")
            result[scenario] = MonthlyDrivers(adr, occ)
        return result


