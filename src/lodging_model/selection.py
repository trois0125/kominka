"""候補物件と条件の近い比較物件を選ぶ。"""
import math
from dataclasses import dataclass

from .comps import Comp
from .config import FACILITY_LABELS, FEATURE_LABELS, PropertySpec


@dataclass(frozen=True)
class CompSelection:
    comps: list[Comp]
    radius_km: float
    widened: bool
    insufficient: bool
    criteria: str


class InsufficientCompsError(Exception):
    pass


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _in_band(value: float, target: float, ratio: float) -> bool:
    return target / ratio <= value <= target * ratio


def _features_match(comp: Comp, spec: PropertySpec) -> bool:
    """候補に設備があれば、その設備をすべて持つ比較物件。設備がなければ、設備のない比較物件。"""
    if spec.features:
        return set(spec.features) <= comp.features
    return not comp.features


def select_comps(spec: PropertySpec, comps: list[Comp]) -> CompSelection:
    a = spec.assumptions
    ratio = a.band_ratio
    loc = spec.location
    candidates = [
        (haversine_km(loc.lat, loc.lon, c.lat, c.lon), c)
        for c in comps
        if c.facility_type == spec.facility_type
        and _in_band(c.capacity, spec.capacity, ratio)
        and _in_band(c.rooms, spec.rooms, ratio)
        and _features_match(c, spec)
    ]
    steps = sorted(a.radius_steps_km)

    if spec.features:
        feature_text = "設備「" + "・".join(FEATURE_LABELS[f] for f in spec.features) + "」あり"
    else:
        feature_text = "設備なし（温泉・サウナ・プール・海の眺望のない物件）"

    def criteria(radius: float) -> str:
        return (f"施設タイプ「{FACILITY_LABELS[spec.facility_type]}」、{feature_text}、"
                f"定員 {spec.capacity / ratio:g}〜{spec.capacity * ratio:g} 人、"
                f"客室数 {spec.rooms / ratio:g}〜{spec.rooms * ratio:g} 室、"
                f"候補地から半径 {radius:g} km 以内")

    chosen: list[Comp] = []
    for radius in steps:
        chosen = [c for d, c in sorted(candidates, key=lambda x: x[0]) if d <= radius]
        if len(chosen) >= a.min_comps:
            return CompSelection(chosen, radius, radius != steps[0], False, criteria(radius))
    radius = steps[-1]
    if not chosen:
        raise InsufficientCompsError(
            f"条件に合う比較物件が見つかりません（{criteria(radius)}）。"
            f"半径 {radius:g} km まで広げても 0 件でした。")
    return CompSelection(chosen, radius, radius != steps[0], True, criteria(radius))
