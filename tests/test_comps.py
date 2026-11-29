import csv
from pathlib import Path

import pytest

from lodging_model.comps import CsvCompSource

FIXTURES = Path(__file__).parent / "fixtures"


def test_csv_source_groups_rows_into_comps_with_12_months():
    comps = CsvCompSource(FIXTURES / "comps_small.csv").load()
    assert {c.comp_id for c in comps} == {"VR001", "HT001"}
    c = next(c for c in comps if c.comp_id == "VR001")
    assert set(c.months) == set(range(1, 13))
    assert c.months[8].adr == 32000
    assert c.months[8].occupancy_is_actual is False
    assert c.facility_type == "vacation_rental" and c.capacity == 6


def test_csv_source_rejects_occupancy_outside_0_1(tmp_path):
    src = (FIXTURES / "comps_small.csv").read_text(encoding="utf-8").splitlines()
    header, first = src[0], src[1].split(",")
    first[15] = "1.4"
    bad = tmp_path / "bad.csv"
    bad.write_text(header + "\n" + ",".join(first) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="2 行目"):
        CsvCompSource(bad).load()


def test_wide_csv_with_monthly_values():
    comps = {c.comp_id: c for c in CsvCompSource(FIXTURES / "comps_wide.csv").load()}
    w1 = comps["W001"]
    assert set(w1.months) == set(range(1, 13))
    assert w1.months[3].adr == 25300 and w1.months[3].occupancy == 0.4
    assert w1.occupancy_status() == "推計"


def test_wide_csv_annual_only_row():
    w2 = {c.comp_id: c for c in CsvCompSource(FIXTURES / "comps_wide.csv").load()}["W002"]
    assert w2.months == {}
    assert w2.annual_mean("adr") == 30000 and w2.annual_mean("occupancy") == 0.45
    assert w2.occupancy_status() == "推計"


def test_wide_csv_row_without_any_values_rejected(tmp_path):
    lines = (FIXTURES / "comps_wide.csv").read_text(encoding="utf-8").splitlines()
    cells = lines[2].split(",")
    cells[14] = ""  # annual_adr_jpy を空に
    bad = tmp_path / "bad.csv"
    bad.write_text(lines[0] + "\n" + ",".join(cells) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="2 行目"):
        CsvCompSource(bad).load()


def test_features_column_parsed_and_optional():
    comps = {c.comp_id: c for c in CsvCompSource(FIXTURES / "comps_wide_features.csv").load()}
    assert comps["W001"].features == frozenset({"onsen", "ocean_view"})
    assert comps["W002"].features == frozenset()
    plain = {c.comp_id: c for c in CsvCompSource(FIXTURES / "comps_wide.csv").load()}
    assert plain["W001"].features == frozenset()


def test_unknown_feature_rejected(tmp_path):
    text = (FIXTURES / "comps_wide_features.csv").read_text(encoding="utf-8").replace("onsen;ocean_view", "jacuzzi")
    bad = tmp_path / "bad.csv"
    bad.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="jacuzzi"):
        CsvCompSource(bad).load()
