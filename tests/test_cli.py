from pathlib import Path

from lodging_model.cli import main

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples" / "properties"
SAMPLE = ROOT / "data" / "sample"


def args(prop, out):
    return ["evaluate", str(prop), "--comps", str(SAMPLE / "comps.csv"),
            "--seasonality", str(SAMPLE / "seasonality.csv"),
            "--unit-prices", str(SAMPLE / "acquisition_unit_prices.csv"), "--out", str(out)]


def test_cli_writes_html_and_returns_0(tmp_path):
    out = tmp_path / "r.html"
    assert main(args(EXAMPLES / "hotel.yaml", out)) == 0
    assert out.exists() and "<html" in out.read_text(encoding="utf-8")


def test_cli_returns_2_on_no_comps(tmp_path, capsys):
    far = tmp_path / "far.yaml"
    text = (EXAMPLES / "hotel.yaml").read_text(encoding="utf-8").replace("lat: 34.99", "lat: 35.9")
    far.write_text(text, encoding="utf-8")
    assert main(args(far, tmp_path / "r.html")) == 2
    assert "50 km" in capsys.readouterr().err
