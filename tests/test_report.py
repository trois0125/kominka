from dataclasses import replace
from pathlib import Path

import pytest

from lodging_model.comps import CsvCompSource
from lodging_model.config import load_property
from lodging_model.pipeline import evaluate
from lodging_model.report import render_html

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "data" / "sample"


@pytest.fixture(scope="module")
def result_vr():
    return evaluate(load_property(ROOT / "examples" / "properties" / "vacation_rental.yaml"),
                    CsvCompSource(SAMPLE / "comps.csv"), SAMPLE / "seasonality.csv",
                    SAMPLE / "acquisition_unit_prices.csv")


def test_report_contains_all_sections_and_verdict(result_vr):
    html = render_html(result_vr)
    for heading in ["判定", "シナリオ別収支", "根拠", "逆算", "感度分析"]:
        assert heading in html
    assert "No-Go" in html
    assert "<img" in html and "data:image/png;base64," in html


def test_go_verdict_rendered(result_vr):
    go = replace(result_vr, decision=replace(result_vr.decision, go=True))
    html = render_html(go)
    assert 'class="verdict go"' in html


def test_estimates_and_assumptions_are_visually_marked(result_vr):
    html = render_html(result_vr)
    assert 'class="kind-estimate' in html and 'class="kind-assumption' in html
    assert 'class="kind-comps' in html


def test_fictional_banner_shown_for_sample_data(result_vr):
    assert "架空のサンプルデータに基づく試算です" in render_html(result_vr)


def test_insufficient_comps_warning_rendered(result_vr):
    sel = replace(result_vr.selection, comps=result_vr.selection.comps[:3], insufficient=True)
    assert "件数不足" in render_html(replace(result_vr, selection=sel))


def test_unrecovered_payback_rendered_as_text(result_vr):
    assert result_vr.decision.payback_equity is None
    assert "10年以内に回収できず" in render_html(result_vr)


def test_both_payback_bases_and_chosen_basis_shown(result_vr):
    html = render_html(result_vr)
    assert "自己資金基準" in html and "総投資額基準" in html and "判定に使用" in html


def test_depreciation_tax_and_loan_assumptions_disclosed(result_vr):
    html = render_html(result_vr)
    for text in ["取得価格のうち建物の割合", "改修費のうち建物本体", "簡便法", "欠損", "借入額"]:
        assert text in html


def test_estimated_occupancy_flag_shown_in_comps_table(result_vr):
    html = render_html(result_vr)
    assert "稼働率の種類" in html and "推計" in html


def test_building_life_method_and_replacement_cost_disclosed(result_vr):
    html = render_html(result_vr)
    assert "再取得価額" in html and "見積法" in html
