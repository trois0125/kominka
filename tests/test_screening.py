from pathlib import Path

import pytest
import yaml

from lodging_model.comps import CsvCompSource
from lodging_model.screening import load_candidates, max_go_total, screen

FIX = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "data" / "sample"


def base():
    return yaml.safe_load((FIX / "screen_base.yaml").read_text(encoding="utf-8"))


def run(target=20e6, maximum=30e6):
    cands = load_candidates(FIX / "candidates.csv", base())
    return screen(cands, CsvCompSource(SAMPLE / "comps.csv"), SAMPLE / "seasonality.csv",
                  SAMPLE / "acquisition_unit_prices.csv", target, maximum)


def test_load_candidates_maps_columns_to_spec():
    a, b, c = load_candidates(FIX / "candidates.csv", base())
    assert a.candidate_id == "A" and a.url == "https://example.com/a"
    assert a.spec.acquisition_price == 3e6 and a.spec.capacity == 6 and a.spec.floor_area_m2 == 80
    assert a.spec.building.age_years == 37  # 2027 開業 − 1990 築
    assert a.spec.renovation_grade == "light" and a.spec.renovation_cost is None
    assert b.spec.renovation_cost == 10e6 and b.spec.renovation_grade == "standard"
    assert a.spec.location.municipality == "サンプル市" and a.spec.features == []
    assert c.notes == "海から遠い"


def test_screen_ranks_and_flags_budget_and_errors():
    rows = run()
    ids = [r.candidate.candidate_id for r in rows]
    assert ids[-1] == "C"  # 比較物件なし → 最後
    c = rows[-1]
    assert c.result is None and "50 km" in c.error
    b = next(r for r in rows if r.candidate.candidate_id == "B")
    assert b.budget_status == "予算超過"
    a = next(r for r in rows if r.candidate.candidate_id == "A")
    assert a.budget_status == "目安内"
    assert a.max_go_total is None or a.max_go_total > 0


def test_go_candidates_rank_before_no_go():
    rows = [r for r in run() if r.result is not None]
    verdicts = [r.result.decision.go for r in rows]
    assert verdicts == sorted(verdicts, reverse=True)


def test_max_go_total_scans_scaled_investment():
    # 総投資額が 1,000 万円以下なら Go になる判定関数
    assert max_go_total(lambda total: total <= 10e6, upper=30e6, step=0.5e6) == pytest.approx(10e6)
    assert max_go_total(lambda total: False, upper=30e6, step=0.5e6) is None


def test_reference_ceilings_per_feature_tier():
    from lodging_model.screening import reference_ceilings
    refs = reference_ceilings(base(), CsvCompSource(SAMPLE / "comps.csv"), SAMPLE / "seasonality.csv",
                              SAMPLE / "acquisition_unit_prices.csv", capacity=6, floor_area_m2=100,
                              upper=30e6, step=1e6)
    assert refs[0].label == "設備なし" and refs[0].error is None
    onsen = next(r for r in refs if r.label == "温泉")
    assert onsen.ceiling is None and "見つかりません" in onsen.error  # サンプルデータに温泉物件はない


def test_cli_screen_writes_summary_and_reports(tmp_path):
    from lodging_model.cli import main
    out = tmp_path / "screen"
    code = main(["screen", str(FIX / "candidates.csv"), "--base", str(FIX / "screen_base.yaml"),
                 "--comps", str(SAMPLE / "comps.csv"), "--seasonality", str(SAMPLE / "seasonality.csv"),
                 "--unit-prices", str(SAMPLE / "acquisition_unit_prices.csv"), "--out-dir", str(out),
                 "--ref-capacity", "6", "--ref-floor-area", "100"])
    assert code == 0
    html = (out / "summary.html").read_text(encoding="utf-8")
    for text in ["安い平屋", "高い別荘", "予算超過", "遠すぎる", "Go になる総投資額の目安", "https://example.com/a"]:
        assert text in html
    rows = (out / "summary.csv").read_text(encoding="utf-8").splitlines()
    assert rows[0].startswith("rank,candidate_id") and len(rows) == 4
    assert (out / "A.html").exists() and not (out / "C.html").exists()


def test_reference_tier_with_too_few_comps_is_not_computed(tmp_path):
    import csv as _csv
    rows = list(_csv.DictReader((SAMPLE / "comps.csv").open(encoding="utf-8")))
    sauna_ids = {r["comp_id"] for r in rows if r["facility_type"] == "vacation_rental"}
    sauna_ids = set(sorted(sauna_ids)[:3])
    for r in rows:
        r["features"] = "sauna" if r["comp_id"] in sauna_ids else ""
    p = tmp_path / "comps.csv"
    with p.open("w", newline="", encoding="utf-8") as f:
        w = _csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    from lodging_model.screening import reference_ceilings
    refs = reference_ceilings(base(), CsvCompSource(p), SAMPLE / "seasonality.csv",
                              SAMPLE / "acquisition_unit_prices.csv", 6, 100, upper=30e6, step=1e6)
    sauna = next(r for r in refs if r.label == "サウナ")
    assert sauna.comps == 3 and sauna.ceiling is None and "少なすぎる" in sauna.error


def test_reference_ceiling_at_scan_limit_is_flagged():
    from lodging_model.screening import ReferenceCeiling
    from lodging_model.report import render_summary_html
    html = render_summary_html([], [ReferenceCeiling("設備なし", [], 45e6, 12, None, True)], 20e6, 30e6, 6, 100)
    assert "4,500 万円以上" in html
