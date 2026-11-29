"""比較物件データ。データソースは CompSource を満たせば差し替えられる。"""
import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol

COLUMNS = [
    "comp_id", "name", "lat", "lon", "prefecture", "facility_type", "rooms", "capacity",
    "floor_area_m2", "review_count", "rating", "source", "retrieved_on",
    "month", "adr_jpy", "occupancy", "occupancy_is_actual",
]
HEADER_COLUMNS = COLUMNS[:13]
WIDE_COLUMNS = HEADER_COLUMNS + ["occupancy_is_actual", "annual_adr_jpy", "annual_occupancy"]
WIDE_MONTHLY = [f"adr_m{m:02d}" for m in range(1, 13)] + [f"occ_m{m:02d}" for m in range(1, 13)]
FACILITY_TYPES = {"vacation_rental", "hotel", "ryokan"}
FEATURES = {"onsen", "sauna", "pool", "ocean_view"}


@dataclass(frozen=True)
class CompMonth:
    month: int
    adr: float  # 稼働した 1 客室 1 泊あたりの平均単価（円）
    occupancy: float  # 0〜1
    occupancy_is_actual: bool


@dataclass(frozen=True)
class Comp:
    comp_id: str
    name: str
    lat: float
    lon: float
    prefecture: str
    facility_type: str
    rooms: int
    capacity: int
    floor_area_m2: float
    review_count: int
    rating: float
    source: str
    retrieved_on: date
    months: dict[int, CompMonth]
    # 月別の値がない比較物件（年間平均のみ）用
    annual_adr: float | None = None
    annual_occupancy: float | None = None
    annual_occupancy_is_actual: bool = False
    features: frozenset[str] = frozenset()  # 温泉・サウナなど単価に効く設備（任意の features 列）

    def annual_mean(self, attr: str) -> float:
        if attr == "adr" and self.annual_adr is not None:
            return self.annual_adr
        if attr == "occupancy" and self.annual_occupancy is not None:
            return self.annual_occupancy
        values = [getattr(m, attr) for m in self.months.values()]
        return sum(values) / len(values)

    def has_estimated_occupancy(self) -> bool:
        if self.months:
            return any(not m.occupancy_is_actual for m in self.months.values())
        return not self.annual_occupancy_is_actual

    def occupancy_status(self) -> str:
        if not self.months:
            return "推計" if not self.annual_occupancy_is_actual else "実績"
        n_act = sum(m.occupancy_is_actual for m in self.months.values())
        if n_act == len(self.months):
            return "実績"
        return "推計" if n_act == 0 else "一部推計"


class CompSource(Protocol):
    def load(self) -> list[Comp]: ...


def _parse_bool(text: str) -> bool:
    t = text.strip().lower()
    if t in {"true", "1", "yes", "実績"}:
        return True
    if t in {"false", "0", "no", "推計", ""}:
        return False
    raise ValueError(f"真偽値として読めません: {text!r}")


def _check_adr(adr: float) -> float:
    if adr <= 0:
        raise ValueError(f"単価は正の値: {adr}")
    return adr


def _check_occ(occ: float) -> float:
    if not 0 <= occ <= 1:
        raise ValueError(f"稼働率は 0〜1: {occ}")
    return occ


def _parse_features(text: str | None) -> frozenset[str]:
    tags = frozenset(t.strip() for t in (text or "").replace(",", ";").split(";") if t.strip())
    unknown = tags - FEATURES
    if unknown:
        raise ValueError(f"features に未知の設備があります: {sorted(unknown)}（使えるもの: {sorted(FEATURES)}）")
    return tags


def _header(row: dict) -> dict:
    if row["facility_type"] not in FACILITY_TYPES:
        raise ValueError(f"facility_type が不正: {row['facility_type']}")
    return {
        "comp_id": row["comp_id"],
        "name": row["name"],
        "lat": float(row["lat"]),
        "lon": float(row["lon"]),
        "prefecture": row["prefecture"],
        "facility_type": row["facility_type"],
        "rooms": int(row["rooms"]),
        "capacity": int(row["capacity"]),
        "floor_area_m2": float(row["floor_area_m2"] or 0),
        "review_count": int(row["review_count"] or 0),
        "rating": float(row["rating"] or 0),
        "source": row["source"],
        "retrieved_on": date.fromisoformat(row["retrieved_on"]),
        "features": _parse_features(row.get("features")),
    }


class CsvCompSource:
    """比較物件 CSV を読み込む。列名から 2 つの形式を自動で見分ける。

    - 縦持ち（`month` 列あり）: 1 行 = 1 物件 × 1 か月
    - 横持ち（`month` 列なし）: 1 行 = 1 物件。月別の `adr_m01`〜`adr_m12`・`occ_m01`〜`occ_m12` は空欄可。
      月別が空なら `annual_adr_jpy`・`annual_occupancy`（年間平均）を使う。
    """

    def __init__(self, path: Path):
        self.path = Path(path)

    def load(self) -> list[Comp]:
        with self.path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            fields = set(reader.fieldnames or [])
            required = COLUMNS if "month" in fields else WIDE_COLUMNS
            missing = set(required) - fields
            if missing:
                raise ValueError(f"{self.path}: 列が不足しています: {sorted(missing)}")
            rows = list(enumerate(reader, start=2))
        if "month" in fields:
            return self._load_long(rows)
        return self._load_wide(rows)

    def _load_long(self, rows) -> list[Comp]:
        headers: dict[str, dict] = {}
        months: dict[str, dict[int, CompMonth]] = {}
        for line_no, row in rows:
            try:
                month = int(row["month"])
                if not 1 <= month <= 12:
                    raise ValueError(f"month は 1〜12: {month}")
                cid = row["comp_id"]
                headers.setdefault(cid, _header(row))
                months.setdefault(cid, {})[month] = CompMonth(
                    month, _check_adr(float(row["adr_jpy"])), _check_occ(float(row["occupancy"])),
                    _parse_bool(row["occupancy_is_actual"]))
            except (ValueError, KeyError) as e:
                raise ValueError(f"{self.path} の {line_no} 行目: {e}") from e
        return [Comp(**h, months=months[cid]) for cid, h in headers.items()]

    def _load_wide(self, rows) -> list[Comp]:
        comps = []
        for line_no, row in rows:
            try:
                header = _header(row)
                actual = _parse_bool(row["occupancy_is_actual"])
                months: dict[int, CompMonth] = {}
                for m in range(1, 13):
                    adr = (row.get(f"adr_m{m:02d}") or "").strip()
                    occ = (row.get(f"occ_m{m:02d}") or "").strip()
                    if adr and occ:
                        months[m] = CompMonth(m, _check_adr(float(adr)), _check_occ(float(occ)), actual)
                    elif adr or occ:
                        raise ValueError(f"{m} 月は単価と稼働率の両方が必要です")
                annual_adr = (row["annual_adr_jpy"] or "").strip()
                annual_occ = (row["annual_occupancy"] or "").strip()
                if not months and not (annual_adr and annual_occ):
                    raise ValueError("月別の値か、年間平均（annual_adr_jpy と annual_occupancy）の両方が必要です")
                comps.append(Comp(
                    **header, months=months,
                    annual_adr=_check_adr(float(annual_adr)) if annual_adr and not months else None,
                    annual_occupancy=_check_occ(float(annual_occ)) if annual_occ and not months else None,
                    annual_occupancy_is_actual=actual))
            except (ValueError, KeyError) as e:
                raise ValueError(f"{self.path} の {line_no} 行目: {e}") from e
        return comps
