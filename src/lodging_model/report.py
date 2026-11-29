"""根拠付き HTML レポート（外部ファイルに依存しない 1 枚の HTML）。"""
import base64
import io
import logging
from importlib import resources

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from jinja2 import Environment  # noqa: E402

from .capex import GRADE_LABELS  # noqa: E402
from .config import FACILITY_LABELS, SCENARIO_LABELS, SCENARIOS  # noqa: E402
from .decision import BASIS_LABELS, format_years  # noqa: E402
from .depreciation import (EQUIPMENT_LIFE, FIXTURES_LIFE, RENOVATION_BUILDING_SHARE,  # noqa: E402
                           combined_building_life)
from .opex import BASIS_LABELS as OPEX_BASIS_LABELS  # noqa: E402
from .pipeline import EvaluationResult  # noqa: E402
from .provenance import KIND_LABELS  # noqa: E402

FICTIONAL_MARKER = "架空"
JP_FONTS = ["IPAexGothic", "IPAGothic", "Noto Sans CJK JP", "Hiragino Sans", "Yu Gothic", "Meiryo",
            "WenQuanYi Zen Hei", "DejaVu Sans"]
SCENARIO_COLORS = {"pessimistic": "#c0392b", "base": "#2c6fbb", "optimistic": "#2e8b57"}


def _man(v: float | None) -> str:
    """円 → 万円表記。"""
    if v is None:
        return "—"
    return f"{v / 1e4:,.0f} 万円"


def _yen(v: float) -> str:
    return f"{v:,.0f} 円"


def _years(v: float | None, horizon: int) -> str:
    return f"{horizon}年以内に回収できず" if v is None else format_years(v)


def _pct(v: float) -> str:
    return f"{v * 100:.1f}%"


def _chart(result: EvaluationResult) -> str:
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    plt.rcParams["font.family"] = JP_FONTS
    fig, ax = plt.subplots(figsize=(8, 4), dpi=110)
    for s in SCENARIOS:
        rows = result.projections[s].rows
        ax.plot([0] + [r.year for r in rows], [0] + [r.cumulative_cash_flow / 1e4 for r in rows],
                marker="o", color=SCENARIO_COLORS[s], label=SCENARIO_LABELS[s])
    pess = result.projections["pessimistic"]
    ax.axhline(pess.equity / 1e4, color="#555", linestyle="--", linewidth=1, label="自己資金")
    ax.axhline(pess.total_investment / 1e4, color="#999", linestyle=":", linewidth=1, label="総投資額")
    ax.axvline(result.spec.assumptions.payback_limit_years, color="#e0a800", linewidth=1, label="回収期限")
    ax.set_xlabel("開業からの年数")
    ax.set_ylabel("累積手元資金（万円）")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _uses_fictional(result: EvaluationResult) -> bool:
    texts = [c.source for c in result.selection.comps] + [result.seasonal.source]
    texts += [result.investment.acquisition.source, result.investment.renovation.source]
    return any(FICTIONAL_MARKER in t for t in texts)


def render_html(result: EvaluationResult) -> str:
    env = Environment(autoescape=True, trim_blocks=True, lstrip_blocks=True)
    env.filters.update(man=_man, yen=_yen, pct=_pct)
    template = env.from_string(
        (resources.files("lodging_model") / "templates" / "report.html.j2").read_text(encoding="utf-8"))
    spec = result.spec
    a = spec.assumptions
    horizon = a.horizon_years
    d = result.decision
    rc = result.investment.building_replacement_cost
    life = combined_building_life(result.investment, spec.building)
    pess = result.projections["pessimistic"]
    assumptions = [
        ("悲観・基本・楽観の分位点", f"{a.pessimistic_quantile:g} / {a.base_quantile:g} / {a.optimistic_quantile:g}"),
        ("立ち上がり期の掛け目（稼働率に適用）",
         " / ".join(f"{i + 1}年目{'以降' if i == len(a.ramp_up) - 1 else ''} {v * 100:.0f}%"
                    for i, v in enumerate(a.ramp_up))),
        ("予約サイト手数料率", _pct(a.ota_commission_rate)),
        ("決済手数料率", _pct(a.payment_fee_rate)),
        ("平均宿泊日数", f"{a.avg_length_of_stay_nights:g} 泊"),
        ("1 予約あたりのその他売上", _yen(a.other_revenue_per_booking)),
        ("営業可能日数（年）", f"{spec.available_nights_per_year} 日"),
        ("計算期間 / 回収期限", f"{horizon} 年 / {a.payback_limit_years} 年"),
        ("税", f"{'法人' if spec.tax.entity == 'corporate' else '個人'}・実効税率"
               f"{' ' + _pct(spec.tax.effective_rate) if spec.tax.effective_rate is not None else ' 30%（既定値）'}"),
        ("取得価格のうち建物の割合（減価償却の対象）",
         f"{spec.building.building_ratio * 100:.0f}%"
         + ("" if "building_ratio" in spec.building.model_fields_set else "（未入力のため既定値。仮定値）")),
        ("改修費のうち建物本体に計上する割合",
         f"{RENOVATION_BUILDING_SHARE * 100:.0f}%（残り {(1 - RENOVATION_BUILDING_SHARE) * 100:.0f}% は建物附属設備）"),
        ("再取得価額（同じ建物を新築したときの価額）",
         f"{_man(rc.value)}（{KIND_LABELS[rc.kind]}：{rc.source}）" if rc is not None else "不明"),
        ("耐用年数（定額法）",
         f"建物（取得した建物＋改修費の建物部分） {life.years} 年：{life.detail}／"
         f"建物附属設備 {EQUIPMENT_LIFE} 年／開業準備費（器具備品） {FIXTURES_LIFE} 年。"
         "中古建物の耐用年数の判定は簡易計算のため、税理士に確認してください"),
        ("欠損金の扱い", "赤字は計算期間内で無期限に繰り越し、翌年以降の利益と相殺（簡易計算）"),
        ("借入額 / 自己資金",
         f"{_man(pess.total_investment - pess.equity)} / {_man(pess.equity)}（総投資額 {_man(pess.total_investment)}）"),
        ("借入条件",
         (f"借入額 {_man(spec.financing.loan_amount)}" if spec.financing.loan_amount is not None
          else f"自己資金比率 {_pct(spec.financing.equity_ratio)}")
         + f"・金利 {_pct(spec.financing.annual_rate)}・{spec.financing.years} 年・"
         + ("元利均等" if spec.financing.method == "annuity" else "元金均等")),
    ]
    return template.render(
        r=result, spec=spec, d=d, horizon=horizon, limit=a.payback_limit_years,
        facility_label=FACILITY_LABELS[spec.facility_type], grade_label=GRADE_LABELS[spec.renovation_grade],
        scenarios=SCENARIOS, scenario_labels=SCENARIO_LABELS, basis_labels=BASIS_LABELS,
        opex_basis_labels=OPEX_BASIS_LABELS, kind_labels=KIND_LABELS,
        payback_equity=_years(d.payback_equity, horizon), payback_total=_years(d.payback_total, horizon),
        chart=_chart(result), fictional=_uses_fictional(result), assumptions=assumptions,
        sens_years=lambda v: _years(v, horizon), months=range(1, 13),
    )


def render_summary_html(rows, refs, target_budget: float, max_budget: float, ref_capacity: int,
                        ref_floor_area: float) -> str:
    """候補物件の一括判定の一覧ページ。"""
    from .config import FEATURE_LABELS
    from .decision import decide as _decide

    env = Environment(autoescape=True, trim_blocks=True, lstrip_blocks=True)
    env.filters.update(man=_man, pct=_pct)
    template = env.from_string(
        (resources.files("lodging_model") / "templates" / "summary.html.j2").read_text(encoding="utf-8"))
    items = []
    for i, row in enumerate(rows, start=1):
        r = row.result
        item = {"rank": i, "row": row, "features": "・".join(FEATURE_LABELS[f] for f in row.candidate.spec.features)}
        if r is not None:
            d = r.decision
            base_d = _decide(r.projections["base"], d.basis, r.spec.assumptions.payback_limit_years)
            horizon = r.spec.assumptions.horizon_years
            item.update(
                go=d.go, total=r.investment.total, comps=len(r.selection.comps),
                insufficient=r.selection.insufficient,
                payback=_years(d.payback_equity if d.basis == "equity" else d.payback_total, horizon),
                payback_base=_years(base_d.payback_equity if d.basis == "equity" else base_d.payback_total, horizon),
                estimated_renovation=r.investment.renovation.kind == "estimate",
            )
        items.append(item)
    fictional = any(FICTIONAL_MARKER in c.source for row in rows if row.result for c in row.result.selection.comps)
    return template.render(items=items, refs=refs, target=target_budget, maximum=max_budget,
                           ref_capacity=ref_capacity, ref_floor_area=ref_floor_area, fictional=fictional)
