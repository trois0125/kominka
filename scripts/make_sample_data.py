"""架空のサンプルデータを生成する（固定シード。何度実行しても同じ内容になる）。

出力:
  data/sample/comps.csv                    比較物件（架空）
  data/sample/seasonality.csv              月別稼働率の統計（架空）
  data/sample/acquisition_unit_prices.csv  取得単価表（架空）
"""
import csv
import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "sample"
SOURCE = "架空サンプルデータ"
PREF, CITY = "サンプル県", "サンプル市"
CENTER = (35.0, 135.0)
KM_PER_DEG_LAT = 111.195

# 月別の季節パターン（稼働率の相対値）。架空。
SEASON = {
    "vacation_rental": [0.70, 0.75, 1.00, 1.05, 1.15, 0.85, 1.10, 1.40, 0.95, 1.05, 1.15, 0.85],
    "hotel": [0.85, 0.90, 1.05, 1.05, 1.05, 0.95, 1.00, 1.15, 0.95, 1.05, 1.05, 0.95],
    "ryokan": [0.80, 0.80, 1.00, 1.05, 1.15, 0.80, 0.95, 1.30, 0.95, 1.10, 1.20, 0.90],
}
# 種別ごとの生成パラメータ: 件数, 客室数範囲, 1 室あたり定員, 単価範囲, 年平均稼働率範囲, 延床/室
TYPES = {
    "vacation_rental": (15, (1, 1), None, (22000, 38000), (0.35, 0.65), 130),
    "hotel": (12, (20, 60), 2, (9000, 16000), (0.55, 0.85), 30),
    "ryokan": (12, (8, 20), 3, (25000, 45000), (0.40, 0.70), 60),
}
NAME_LABELS = {"vacation_rental": "一棟貸し", "hotel": "ホテル", "ryokan": "旅館"}
COLUMNS = ["comp_id", "name", "lat", "lon", "prefecture", "facility_type", "rooms", "capacity",
           "floor_area_m2", "review_count", "rating", "source", "retrieved_on",
           "month", "adr_jpy", "occupancy", "occupancy_is_actual"]


def offset(rng: random.Random, max_km: float) -> tuple[float, float]:
    d = rng.uniform(0.5, max_km)
    theta = rng.uniform(0, 2 * math.pi)
    dlat = d * math.cos(theta) / KM_PER_DEG_LAT
    dlon = d * math.sin(theta) / (KM_PER_DEG_LAT * math.cos(math.radians(CENTER[0])))
    return round(CENTER[0] + dlat, 5), round(CENTER[1] + dlon, 5)


def write_comps(rng: random.Random) -> None:
    with (OUT / "comps.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLUMNS)
        for ft, (count, rooms_rng, cap_per_room, adr_rng, occ_rng, area_per_room) in TYPES.items():
            for i in range(count):
                cid = f"{ft[:2].upper()}{i + 1:03d}"
                rooms = rng.randint(*rooms_rng)
                capacity = rng.randint(4, 8) if cap_per_room is None else rooms * cap_per_room
                lat, lon = offset(rng, 15)
                base_adr = rng.uniform(*adr_rng)
                base_occ = rng.uniform(*occ_rng)
                for m in range(1, 13):
                    s = SEASON[ft][m - 1]
                    adr = round(base_adr * (0.85 + 0.15 * s) * rng.uniform(0.95, 1.05), -2)
                    occ = round(min(0.95, base_occ * s * rng.uniform(0.92, 1.08)), 3)
                    w.writerow([cid, f"架空の{NAME_LABELS[ft]}{i + 1}", lat, lon, PREF, ft, rooms, capacity,
                                rooms * area_per_room, rng.randint(5, 300), round(rng.uniform(4.0, 4.9), 2),
                                SOURCE, "2026-11-01", m, int(adr), occ, "false"])


def write_seasonality() -> None:
    base = {"vacation_rental": 0.45, "hotel": 0.70, "ryokan": 0.50}
    with (OUT / "seasonality.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["prefecture", "facility_type", "month", "occupancy", "source"])
        for ft, pattern in SEASON.items():
            for m, s in enumerate(pattern, 1):
                w.writerow([PREF, ft, m, round(min(0.95, base[ft] * s), 3), SOURCE])


def write_unit_prices() -> None:
    with (OUT / "acquisition_unit_prices.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["prefecture", "facility_type", "price_per_m2", "source"])
        for ft, price in [("vacation_rental", 80000), ("hotel", 250000), ("ryokan", 150000)]:
            w.writerow([PREF, ft, price, SOURCE])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    write_comps(random.Random(20261129))
    write_seasonality()
    write_unit_prices()


if __name__ == "__main__":
    main()
