"""コマンドライン: lodging-model evaluate PROPERTY_YAML --comps ... --out report.html"""
import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from .comps import CsvCompSource
from .config import load_property
from .pipeline import evaluate
from .selection import InsufficientCompsError


def _render(result) -> str:
    verdict = "Go" if result.decision.go else "No-Go"
    return f"<!doctype html><html lang='ja'><body><h1>{result.spec.name}: {verdict}</h1></body></html>"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lodging-model", description="宿泊施設の開業前投資判断モデル")
    sub = parser.add_subparsers(dest="command", required=True)
    ev = sub.add_parser("evaluate", help="物件 1 件を評価して HTML レポートを出力する")
    ev.add_argument("property", type=Path, help="物件条件 YAML")
    ev.add_argument("--comps", type=Path, required=True, help="比較物件 CSV")
    ev.add_argument("--seasonality", type=Path, required=True, help="季節係数用の月別稼働率 CSV")
    ev.add_argument("--unit-prices", type=Path, required=True, help="取得単価 CSV")
    ev.add_argument("--out", type=Path, required=True, help="出力する HTML のパス")
    args = parser.parse_args(argv)

    try:
        spec = load_property(args.property)
        result = evaluate(spec, CsvCompSource(args.comps), args.seasonality, args.unit_prices)
    except (InsufficientCompsError, ValueError, ValidationError, KeyError, FileNotFoundError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(_render(result), encoding="utf-8")
    verdict = "Go" if result.decision.go else "No-Go"
    print(f"{spec.name}: {verdict} → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
