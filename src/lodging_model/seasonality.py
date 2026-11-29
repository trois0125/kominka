"""公的統計（宿泊旅行統計調査など）から月別の季節係数を作る。"""
import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SeasonalIndex:
    factors: dict[int, float]  # 月 → 係数（12 か月平均 1.0）
    source: str


def load_seasonal_index(path: Path, prefecture: str, facility_type: str) -> SeasonalIndex:
    occ: dict[int, float] = {}
    sources: set[str] = set()
    with Path(path).open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["prefecture"] == prefecture and row["facility_type"] == facility_type:
                occ[int(row["month"])] = float(row["occupancy"])
                sources.add(row["source"])
    if set(occ) != set(range(1, 13)):
        raise ValueError(
            f"{path} に {prefecture} / {facility_type} の 12 か月分の稼働率がありません"
            f"（見つかった月: {sorted(occ)}）")
    mean = sum(occ.values()) / 12
    if mean <= 0:
        raise ValueError(f"{prefecture} / {facility_type} の平均稼働率が 0 です")
    factors = {m: v / mean for m, v in occ.items()}
    return SeasonalIndex(factors, f"{'・'.join(sorted(sources))}（{prefecture}・{facility_type} の月別稼働率）")
