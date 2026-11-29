"""コマンドライン: lodging-model evaluate PROPERTY_YAML --comps ... --out report.html"""
import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from .comps import CsvCompSource
from .config import load_property
from .pipeline import evaluate
from .report import render_html, render_summary_html
from .screening import load_candidates, reference_ceilings, screen, write_summary_csv
from .selection import InsufficientCompsError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lodging-model", description="宿泊施設の開業前投資判断モデル")
    sub = parser.add_subparsers(dest="command", required=True)
    ev = sub.add_parser("evaluate", help="物件 1 件を評価して HTML レポートを出力する")
    ev.add_argument("property", type=Path, help="物件条件 YAML")
    ev.add_argument("--comps", type=Path, required=True, help="比較物件 CSV")
    ev.add_argument("--seasonality", type=Path, required=True, help="季節係数用の月別稼働率 CSV")
    ev.add_argument("--unit-prices", type=Path, required=True, help="取得単価 CSV")
    ev.add_argument("--out", type=Path, required=True, help="出力する HTML のパス")
    sc = sub.add_parser("screen", help="候補物件 CSV をまとめて判定し、一覧と各物件のレポートを出力する")
    sc.add_argument("candidates", type=Path, help="候補物件 CSV（1 行 = 1 物件）")
    sc.add_argument("--base", type=Path, required=True, help="共通設定 YAML（借入条件・開業時期など）")
    sc.add_argument("--comps", type=Path, required=True, help="比較物件 CSV")
    sc.add_argument("--seasonality", type=Path, required=True, help="季節係数用の月別稼働率 CSV")
    sc.add_argument("--unit-prices", type=Path, required=True, help="取得単価 CSV")
    sc.add_argument("--out-dir", type=Path, required=True, help="出力先フォルダ")
    sc.add_argument("--target-budget", type=float, default=20_000_000, help="総投資額の目安（円）")
    sc.add_argument("--max-budget", type=float, default=30_000_000, help="総投資額の上限（円）")
    sc.add_argument("--ref-capacity", type=int, default=6, help="目安の逆算に使う定員")
    sc.add_argument("--ref-floor-area", type=float, default=100, help="目安の逆算に使う延床面積（m²）")
    args = parser.parse_args(argv)
    if args.command == "screen":
        return _screen(args)

    try:
        spec = load_property(args.property)
        result = evaluate(spec, CsvCompSource(args.comps), args.seasonality, args.unit_prices)
    except (InsufficientCompsError, ValueError, ValidationError, KeyError, FileNotFoundError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_html(result), encoding="utf-8")
    verdict = "Go" if result.decision.go else "No-Go"
    print(f"{spec.name}: {verdict} → {args.out}")
    return 0


def _screen(args) -> int:
    import yaml

    try:
        base = yaml.safe_load(args.base.read_text(encoding="utf-8"))
        cands = load_candidates(args.candidates, base)
        source = CsvCompSource(args.comps)
        rows = screen(cands, source, args.seasonality, args.unit_prices, args.target_budget, args.max_budget)
        refs = reference_ceilings(base, source, args.seasonality, args.unit_prices, args.ref_capacity,
                                  args.ref_floor_area, upper=args.max_budget * 1.5)
    except (ValueError, ValidationError, KeyError, FileNotFoundError, yaml.YAMLError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for row in rows:
        if row.result is not None:
            (args.out_dir / f"{row.candidate.candidate_id}.html").write_text(render_html(row.result), encoding="utf-8")
    write_summary_csv(rows, args.out_dir / "summary.csv")
    (args.out_dir / "summary.html").write_text(
        render_summary_html(rows, refs, args.target_budget, args.max_budget, args.ref_capacity, args.ref_floor_area),
        encoding="utf-8")
    n_go = sum(1 for r in rows if r.result is not None and r.result.decision.go)
    print(f"{len(rows)} 件を判定（Go {n_go} 件） → {args.out_dir / 'summary.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
