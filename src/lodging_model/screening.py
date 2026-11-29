"""候補物件の一括判定（スクリーニング）。

候補 CSV（1 行 = 1 物件）と共通設定 YAML から物件条件を組み立て、すべて評価して順位付けする。
"""
import copy
import csv
from datetime import date
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from pydantic import ValidationError

from .comps import CompSource, _parse_features
from .cashflow import project
from .config import PropertySpec
from .decision import decide
from .pipeline import EvaluationResult, evaluate
from .provenance import Sourced
from .selection import InsufficientCompsError

CANDIDATE_COLUMNS = [
    "candidate_id", "name", "url", "price_jpy", "lat", "lon", "municipality", "capacity",
    "floor_area_m2", "structure", "built_year", "renovation_grade", "renovation_cost_jpy", "features", "notes",
]


@dataclass(frozen=True)
class Candidate:
    candidate_id: str
    name: str
    url: str
    notes: str
    spec: PropertySpec


@dataclass(frozen=True)
class ScreenRow:
    candidate: Candidate
    result: EvaluationResult | None
    error: str | None
    budget_status: str  # 目安内 / 上限内 / 予算超過 / 不明
    max_go_total: float | None  # 悲観シナリオで Go になる総投資額の上限（取得費と改修費を同じ比率で増減）


def load_candidates(path: Path, base: dict) -> list[Candidate]:
    cands: list[Candidate] = []
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = set(CANDIDATE_COLUMNS) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: 列が不足しています: {sorted(missing)}")
        for line_no, row in enumerate(reader, start=2):
            try:
                data = copy.deepcopy(base)
                opening_year = date.fromisoformat(str(data["opening"])).year
                data["name"] = row["name"]
                data["location"] = {**data.get("location", {}), "lat": float(row["lat"]), "lon": float(row["lon"]),
                                    "municipality": row["municipality"] or data.get("location", {}).get("municipality", "")}
                data["capacity"] = int(row["capacity"])
                data["floor_area_m2"] = float(row["floor_area_m2"])
                data["acquisition_price"] = float(row["price_jpy"])
                building = dict(data.get("building", {}))
                if row["structure"]:
                    building["structure"] = row["structure"]
                if row["built_year"]:
                    building["age_years"] = max(0, opening_year - int(row["built_year"]))
                data["building"] = building
                if row["renovation_grade"]:
                    data["renovation_grade"] = row["renovation_grade"]
                if row["renovation_cost_jpy"]:
                    data["renovation_cost"] = float(row["renovation_cost_jpy"])
                data["features"] = sorted(_parse_features(row["features"]))
                spec = PropertySpec.model_validate(data)
            except (ValueError, KeyError, ValidationError) as e:
                raise ValueError(f"{path} の {line_no} 行目（{row.get('candidate_id')}）: {e}") from e
            cands.append(Candidate(row["candidate_id"], row["name"], row["url"], row["notes"], spec))
    return cands


def max_go_total(is_go: Callable[[float], bool], upper: float, step: float) -> float | None:
    """総投資額を step 刻みで upper まで調べ、Go になる最大の総投資額を返す。"""
    best = None
    n = int(round(upper / step))
    for i in range(1, n + 1):
        total = round(i * step, 2)
        if is_go(total):
            best = total
    return best


def _candidate_ceiling(result: EvaluationResult, upper: float, step: float) -> float | None:
    spec, inv = result.spec, result.investment
    a = spec.assumptions
    scalable = inv.acquisition.value + inv.renovation.value
    if scalable <= 0:
        return None

    def is_go(total: float) -> bool:
        k = (total - inv.preopening.value) / scalable
        if k < 0:
            return False
        scaled = replace(inv, acquisition=Sourced(inv.acquisition.value * k, "estimate", ""),
                         renovation=Sourced(inv.renovation.value * k, "estimate", ""))
        p = project(spec, result.drivers["pessimistic"], result.opex_items, scaled, "pessimistic")
        return decide(p, spec.payback_basis, a.payback_limit_years).go

    return max_go_total(is_go, upper, step)


def _budget_status(total: float, target: float, maximum: float) -> str:
    if total <= target:
        return "目安内"
    if total <= maximum:
        return "上限内"
    return "予算超過"


def screen(cands: list[Candidate], source: CompSource, seasonality_path: Path, unit_prices_path: Path,
           target_budget: float, max_budget: float, step: float = 500_000) -> list[ScreenRow]:
    rows: list[ScreenRow] = []
    for c in cands:
        try:
            r = evaluate(c.spec, source, seasonality_path, unit_prices_path)
        except (InsufficientCompsError, ValueError) as e:
            rows.append(ScreenRow(c, None, str(e), "不明", None))
            continue
        total = r.investment.total
        ceiling = _candidate_ceiling(r, upper=max(max_budget, total) * 1.5, step=step)
        rows.append(ScreenRow(c, r, None, _budget_status(total, target_budget, max_budget), ceiling))

    def key(row: ScreenRow):
        if row.result is None:
            return (2, 0, 0, 0)
        d = row.result.decision
        pb = d.payback_equity if d.basis == "equity" else d.payback_total
        return (0 if d.go else 1, 0 if row.budget_status != "予算超過" else 1,
                pb if pb is not None else float("inf"), row.result.investment.total)

    return sorted(rows, key=key)


@dataclass(frozen=True)
class ReferenceCeiling:
    label: str
    features: list[str]
    ceiling: float | None
    comps: int
    error: str | None
    at_limit: bool = False  # 調べた範囲の上端でも Go（実際の上限はさらに上）


MIN_COMPS_FOR_REFERENCE = 5

REFERENCE_TIERS: list[tuple[str, list[str]]] = [
    ("設備なし", []), ("温泉", ["onsen"]), ("サウナ", ["sauna"]), ("プール", ["pool"]), ("海の眺望", ["ocean_view"]),
]


def reference_ceilings(base: dict, source: CompSource, seasonality_path: Path, unit_prices_path: Path,
                       capacity: int, floor_area_m2: float, upper: float, step: float = 500_000,
                       acquisition_share: float = 0.4) -> list[ReferenceCeiling]:
    """設備の種類ごとに、基準となる物件で Go になる総投資額の上限を求める（物件探しの目安）。"""
    out: list[ReferenceCeiling] = []
    for label, features in REFERENCE_TIERS:
        data = copy.deepcopy(base)
        data.update({"name": f"目安（{label}）", "capacity": capacity, "floor_area_m2": floor_area_m2,
                     "features": features, "acquisition_price": upper / 2 * acquisition_share,
                     "renovation_cost": upper / 2 * (1 - acquisition_share)})
        spec = PropertySpec.model_validate(data)
        try:
            r = evaluate(spec, source, seasonality_path, unit_prices_path)
        except (InsufficientCompsError, ValueError) as e:
            out.append(ReferenceCeiling(label, features, None, 0, str(e)))
            continue
        n = len(r.selection.comps)
        if n < MIN_COMPS_FOR_REFERENCE:
            out.append(ReferenceCeiling(label, features, None, n,
                                        f"比較物件が {n} 件と少なすぎるため算出しない（{MIN_COMPS_FOR_REFERENCE} 件以上で算出）"))
            continue
        ceiling = _candidate_ceiling(r, upper, step)
        out.append(ReferenceCeiling(label, features, ceiling, n, None,
                                    ceiling is not None and ceiling >= upper - step / 2))
    return out


SUMMARY_COLUMNS = ["rank", "candidate_id", "name", "url", "verdict", "budget_status", "total_investment",
                   "max_go_total", "payback_pessimistic", "payback_base", "comps", "features", "error", "notes"]


def write_summary_csv(rows: list[ScreenRow], path: Path) -> None:
    with Path(path).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(SUMMARY_COLUMNS)
        for i, row in enumerate(rows, start=1):
            c, r = row.candidate, row.result
            if r is None:
                w.writerow([i, c.candidate_id, c.name, c.url, "判定不能", row.budget_status, "", "", "", "", "",
                            ";".join(c.spec.features), row.error, c.notes])
                continue
            d = r.decision
            base_d = decide(r.projections["base"], d.basis, r.spec.assumptions.payback_limit_years)
            pb = d.payback_equity if d.basis == "equity" else d.payback_total
            pb_base = base_d.payback_equity if d.basis == "equity" else base_d.payback_total
            w.writerow([i, c.candidate_id, c.name, c.url, "Go" if d.go else "No-Go", row.budget_status,
                        round(r.investment.total), "" if row.max_go_total is None else round(row.max_go_total),
                        "" if pb is None else round(pb, 2), "" if pb_base is None else round(pb_base, 2),
                        len(r.selection.comps), ";".join(c.spec.features), "", c.notes])
