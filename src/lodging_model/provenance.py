"""出典付きの値。レポートに出す数値はすべてこの型を経由する。"""
from dataclasses import dataclass
from typing import Literal

Kind = Literal["input", "estimate", "assumption", "comps", "statistic"]

KIND_LABELS: dict[str, str] = {
    "input": "入力値",
    "estimate": "推計値",
    "assumption": "仮定値",
    "comps": "比較物件実績",
    "statistic": "公的統計",
}


@dataclass(frozen=True)
class Sourced:
    value: float
    kind: Kind
    source: str
