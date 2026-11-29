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
FACILITY_TYPES = {"vacation_rental", "hotel", "ryokan"}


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

    def annual_mean(self, attr: str) -> float:
        values = [getattr(m, attr) for m in self.months.values()]
        return sum(values) / len(values)


class CompSource(Protocol):
    def load(self) -> list[Comp]: ...


def _parse_bool(text: str) -> bool:
    t = text.strip().lower()
    if t in {"true", "1", "yes", "実績"}:
        return True
    if t in {"false", "0", "no", "推計", ""}:
        return False
    raise ValueError(f"真偽値として読めません: {text!r}")


class CsvCompSource:
    """縦持ち CSV（1 行 = 1 物件 × 1 か月）から比較物件を読み込む。"""

    def __init__(self, path: Path):
        self.path = Path(path)

    def load(self) -> list[Comp]:
        headers: dict[str, dict] = {}
        months: dict[str, dict[int, CompMonth]] = {}
        with self.path.open(encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            missing = set(COLUMNS) - set(reader.fieldnames or [])
            if missing:
                raise ValueError(f"{self.path}: 列が不足しています: {sorted(missing)}")
            for line_no, row in enumerate(reader, start=2):
                try:
                    month = int(row["month"])
                    adr = float(row["adr_jpy"])
                    occ = float(row["occupancy"])
                    if not 1 <= month <= 12:
                        raise ValueError(f"month は 1〜12: {month}")
                    if adr <= 0:
                        raise ValueError(f"adr_jpy は正の値: {adr}")
                    if not 0 <= occ <= 1:
                        raise ValueError(f"occupancy は 0〜1: {occ}")
                    if row["facility_type"] not in FACILITY_TYPES:
                        raise ValueError(f"facility_type が不正: {row['facility_type']}")
                    cid = row["comp_id"]
                    headers.setdefault(cid, {
                        "comp_id": cid,
                        "name": row["name"],
                        "lat": float(row["lat"]),
                        "lon": float(row["lon"]),
                        "prefecture": row["prefecture"],
                        "facility_type": row["facility_type"],
                        "rooms": int(row["rooms"]),
                        "capacity": int(row["capacity"]),
                        "floor_area_m2": float(row["floor_area_m2"]),
                        "review_count": int(row["review_count"] or 0),
                        "rating": float(row["rating"] or 0),
                        "source": row["source"],
                        "retrieved_on": date.fromisoformat(row["retrieved_on"]),
                    })
                    months.setdefault(cid, {})[month] = CompMonth(
                        month, adr, occ, _parse_bool(row["occupancy_is_actual"]))
                except (ValueError, KeyError) as e:
                    raise ValueError(f"{self.path} の {line_no} 行目: {e}") from e
        return [Comp(**h, months=months[cid]) for cid, h in headers.items()]
