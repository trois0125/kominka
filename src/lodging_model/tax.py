"""税金（税引前利益 × 実効税率の簡易方式。欠損は計算期間内で繰り越す）。"""

DEFAULT_TAX_RATES = {"corporate": 0.30, "individual": 0.30}


def annual_taxes(pretax: list[float], rate: float) -> list[float]:
    carry = 0.0
    taxes = []
    for p in pretax:
        if p < 0:
            carry += -p
            taxes.append(0.0)
            continue
        used = min(carry, p)
        carry -= used
        taxes.append((p - used) * rate)
    return taxes
