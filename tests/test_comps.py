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
