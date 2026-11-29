# 宿泊施設 投資判断モデル 第1段階 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 物件条件 YAML と比較物件 CSV から、悲観・基本・楽観の 10 年収支、回収年数、Go/No-Go、逆算、感度分析を根拠付き HTML レポートとして出力する。

**Architecture:** `src/lodging_model/` に、比較物件の選定 → 推計（差し替え口 `Estimator`）→ 売上 → 運営費 → 初期投資 → 借入・償却・税 → 年次収支 → 判定 → 逆算・感度 → レポート、の順に責務ごとのモジュールを置く。表示する数値はすべて `Sourced`（値＋種別＋出典）で持ち回る。第 2 段階の予測モデルは `Estimator` を実装するだけで差し込める。

**Tech Stack:** Python ≥3.11、pydantic v2（入力検証）、PyYAML、numpy（分位点）、Jinja2（HTML）、matplotlib（グラフ）、pytest。pandas は使わない。

**Spec:** `docs/superpowers/specs/2026-11-29-lodging-investment-model-design.md`

**対象範囲:** 設計書の第 1 段階のみ。第 2 段階（予測モデル・有料データ比較）と、比較物件の開業日から立ち上がり期の掛け目を推計する機能（§5.6 後半）は、候補エリアと実データが揃ってから別計画にする。第 1 段階の掛け目は設定値（0.6 / 0.8 / 1.0）を使う。

## Global Constraints

- 悲観・基本・楽観 = 比較物件の分位点 0.25 / 0.50 / 0.75（単価と稼働率それぞれに適用）。設定で変更可。
- 比較物件の最低件数 10 件。半径は 5 → 10 → 20 → 50 km の順に広げる。
- 立ち上がり期の掛け目: 1 年目 0.6、2 年目 0.8、3 年目以降 1.0（開業月起点の 12 か月単位）。設定で変更可。
- 計算期間 10 年、回収判定 5 年以内。
- Go 条件（悲観シナリオ）: 2 年目以降の各年の手元資金 > 0、かつ設定した回収基準（既定 `equity`）で回収年数 ≤ 5。
- 手元資金 = 営業利益（減価償却後）+ 減価償却費 − 支払利息 − 元本返済 − 税金。
- 金額はすべて円（float）。月は 1〜12。
- レポートに出す数値はすべて `Sourced` を経由し、種別 `input / estimate / assumption / comps / statistic` を見た目で区別する。
- サンプルデータは架空であることをファイル内と出典欄に「架空」と明記する。
- ネットワークからのデータ取得（スクレイピング等）は実装しない。

## Review Focus

1. **条件に合う比較物件が 50 km まで広げても 0 件** → 分かりやすいメッセージの `InsufficientCompsError`。1〜9 件の場合は計算を続け、レポートに「件数不足」と表示する（Task 2）。
2. **10 年以内に回収できない** → `payback_years` が `None` を返し、「10 年以内に回収できず」と表示して No-Go にする（Task 8）。
3. **開業月が 1 月以外（例: 7 月開業）** → 1 年目は 7 月〜翌 6 月になり、季節係数は暦月で正しく対応する（Task 7）。
4. **借入条件の矛盾**（`loan_amount` と `equity_ratio` が両方指定・両方未指定、借入額が総投資額を超える）→ 検証エラー（Task 1、Task 6）。
5. **調整後の稼働率が 1.0 を超える**（季節係数 × 年間値、逆算の +X ポイント）→ 1.0 に丸める（Task 3、Task 4）。

---

## ファイル構成

```
pyproject.toml
src/lodging_model/
  __init__.py
  provenance.py        # Sourced
  config.py            # PropertySpec, Assumptions, load_property
  comps.py             # Comp, CompSource, CsvCompSource
  selection.py         # select_comps, CompSelection, InsufficientCompsError
  seasonality.py       # SeasonalIndex, load_seasonal_index
  estimation.py        # MonthlyDrivers, Estimator, QuantileEstimator
  revenue.py           # operating_days, month_revenue
  opex.py              # OpexItem, load_opex_template, apply_overrides, annual_opex
  capex.py             # InitialInvestment, estimate_investment
  financing.py         # resolve_loan_amount, loan_schedule
  depreciation.py      # used_building_life, depreciation_schedule
  tax.py               # annual_taxes
  cashflow.py          # Adjustments, YearRow, Projection, project
  decision.py          # payback_years, Check, Decision, decide
  breakeven.py         # BreakevenResult, find_breakevens
  sensitivity.py       # SensitivityRow, sensitivity
  pipeline.py          # EvaluationResult, evaluate
  report.py            # render_html
  cli.py               # lodging-model evaluate ...
  templates/
    opex/vacation_rental.yaml, hotel.yaml, ryokan.yaml
    capex.yaml
    report.html.j2
data/sample/
  comps.csv, seasonality.csv, acquisition_unit_prices.csv   # 架空
examples/properties/
  vacation_rental.yaml, hotel.yaml, ryokan.yaml              # 架空
scripts/make_sample_data.py
tests/  (モジュールごとに test_<module>.py)
```

---

### Task 1: プロジェクト骨組み・出典付き値・物件条件の読み込み

**Files:**
- Create: `pyproject.toml`, `src/lodging_model/__init__.py`, `src/lodging_model/provenance.py`, `src/lodging_model/config.py`, `.gitignore`
- Test: `tests/test_config.py`, `tests/fixtures/property_minimal.yaml`

**Interfaces:**
- Produces:
  - `Sourced(value: float, kind: Kind, source: str)`（frozen dataclass）。`Kind = Literal["input","estimate","assumption","comps","statistic"]`
  - `FacilityType = Literal["vacation_rental","hotel","ryokan"]`、`Scenario = Literal["pessimistic","base","optimistic"]`、`SCENARIOS: tuple[Scenario, ...]`
  - pydantic models: `Location(prefecture, municipality, lat, lon)`、`BuildingSpec(structure: Literal["wood","steel","rc"], age_years: int, building_ratio: float = 0.5)`、`FinancingSpec(loan_amount: float|None, equity_ratio: float|None, annual_rate: float, years: int, method: Literal["annuity","equal_principal"]="annuity")`、`TaxSpec(entity: Literal["corporate","individual"]="corporate", effective_rate: float|None=None)`、`Assumptions`（既定値は Global Constraints のとおり。加えて `radius_steps_km=[5,10,20,50]`、`band_ratio=2.0`、`min_comps_per_month=5`、`ota_commission_rate=0.15`、`payment_fee_rate=0.03`、`avg_length_of_stay_nights=2.0`、`other_revenue_per_booking=0.0`）、`PropertySpec(name, location, facility_type, rooms, capacity, floor_area_m2, available_nights_per_year=365, acquisition_price=None, renovation_cost=None, renovation_grade: Literal["light","standard","full"]="standard", preopening_cost=None, building, financing, tax=TaxSpec(), payback_basis: Literal["equity","total"]="equity", opening: date, opex_overrides: dict[str,float]={}, assumptions=Assumptions())`
  - `load_property(path: Path) -> PropertySpec`

- [ ] **Step 1: pyproject を作る**
  依存: `pydantic>=2`、`pyyaml`、`numpy`、`jinja2`、`matplotlib`。dev: `pytest`。src レイアウト。`[project.scripts] lodging-model = "lodging_model.cli:main"`。テンプレート用に `templates/**` をパッケージデータに含める。`pip install -e .[dev]` が通ることを確認する。

- [ ] **Step 2: 失敗するテストを書く**

```python
def test_load_minimal_property_uses_spec_defaults(tmp_path):
    spec = load_property(FIXTURES / "property_minimal.yaml")
    a = spec.assumptions
    assert (a.pessimistic_quantile, a.base_quantile, a.optimistic_quantile) == (0.25, 0.5, 0.75)
    assert a.min_comps == 10
    assert a.ramp_up == [0.6, 0.8, 1.0]
    assert (a.horizon_years, a.payback_limit_years) == (10, 5)
    assert spec.payback_basis == "equity"
    assert spec.available_nights_per_year == 365

def test_financing_requires_exactly_one_of_loan_amount_or_equity_ratio():
    with pytest.raises(ValidationError):
        FinancingSpec(loan_amount=1e7, equity_ratio=0.3, annual_rate=0.01, years=10)
    with pytest.raises(ValidationError):
        FinancingSpec(annual_rate=0.01, years=10)

def test_equity_ratio_must_be_between_0_and_1():
    with pytest.raises(ValidationError):
        FinancingSpec(equity_ratio=1.2, annual_rate=0.01, years=10)

def test_available_nights_must_be_1_to_365():
    with pytest.raises(ValidationError):
        make_spec(available_nights_per_year=0)   # テスト内ヘルパー: fixture を読み一部上書き
```

`property_minimal.yaml` は一棟貸し・客室 1・定員 6・延床 120 m²・木造築 40 年・`equity_ratio: 0.3`・金利 0.015・15 年・開業 2027-04-01。

- [ ] **Step 3: テストが失敗することを確認** — `pytest tests/test_config.py -v` → ImportError で FAIL
- [ ] **Step 4: `provenance.py` と `config.py` を実装**（`load_property` は `yaml.safe_load` → `PropertySpec.model_validate`）
- [ ] **Step 5: テストが通ることを確認** — `pytest tests/test_config.py -v` → PASS
- [ ] **Step 6: コミット** — `git commit -m "feat: project scaffold, Sourced values and property config"`

---

### Task 2: 比較物件 CSV の読み込みと選定

**Files:**
- Create: `src/lodging_model/comps.py`, `src/lodging_model/selection.py`
- Test: `tests/test_comps.py`, `tests/test_selection.py`, `tests/fixtures/comps_small.csv`

**Interfaces:**
- Consumes: `PropertySpec`, `FacilityType`（Task 1）
- Produces:
  - `CompMonth(month: int, adr: float, occupancy: float, occupancy_is_actual: bool)`
  - `Comp(comp_id, name, lat, lon, prefecture, facility_type, rooms, capacity, floor_area_m2, review_count, rating, source, retrieved_on: date, months: dict[int, CompMonth])`
  - `class CompSource(Protocol): def load(self) -> list[Comp]`
  - `CsvCompSource(path: Path)`
  - `haversine_km(lat1, lon1, lat2, lon2) -> float`
  - `CompSelection(comps: list[Comp], radius_km: float, widened: bool, insufficient: bool, criteria: str)`
  - `InsufficientCompsError(Exception)`
  - `select_comps(spec: PropertySpec, comps: list[Comp]) -> CompSelection`

CSV は縦持ち（1 行 = 1 物件 × 1 か月）。列: `comp_id,name,lat,lon,prefecture,facility_type,rooms,capacity,floor_area_m2,review_count,rating,source,retrieved_on,month,adr_jpy,occupancy,occupancy_is_actual`。`adr_jpy` は 1 客室 1 泊あたり（稼働した室泊あたり）の平均単価。

選定ルール: 施設タイプが一致する → 客室数・定員が候補の `1/band_ratio`〜`band_ratio` 倍に入る → 半径を `radius_steps_km` の順に広げ、`min_comps` 件以上になった最初の半径で止める。最大半径でも 1〜9 件なら `insufficient=True` で返し、0 件なら例外にする。`criteria` には人が読める選定条件の文を入れる。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_csv_source_groups_rows_into_comps_with_12_months():
    comps = CsvCompSource(FIXTURES / "comps_small.csv").load()
    c = next(c for c in comps if c.comp_id == "VR001")
    assert set(c.months) == set(range(1, 13))
    assert c.months[8].adr == 32000

def test_csv_source_rejects_occupancy_outside_0_1(tmp_path):
    # occupancy=1.4 の行を含む CSV → ValueError（行番号をメッセージに含む）

def test_haversine_tokyo_osaka_about_400km():
    assert haversine_km(35.6812, 139.7671, 34.7025, 135.4959) == pytest.approx(403, abs=5)

def test_selection_stops_at_first_radius_with_enough_comps():
    sel = select_comps(spec_at(35.0, 135.0), comps_at_distances([3]*4 + [8]*7))
    assert sel.radius_km == 10 and sel.widened and not sel.insufficient and len(sel.comps) == 11

def test_selection_filters_facility_type_and_capacity_band():
    # 定員 6 の候補に対し、定員 2 (=6/3) と hotel は除外される

def test_selection_flags_insufficient_when_under_min_at_max_radius():
    sel = select_comps(spec_at(35.0, 135.0), comps_at_distances([30]*3))
    assert sel.insufficient and sel.radius_km == 50 and len(sel.comps) == 3

def test_selection_raises_when_no_comps_match():
    with pytest.raises(InsufficientCompsError, match="50 km"):
        select_comps(spec_at(35.0, 135.0), comps_at_distances([80]*5))
```

（`spec_at` / `comps_at_distances` はテスト内ヘルパー。北方向へ距離 d km ずらした緯度で Comp を作る。）

- [ ] **Step 2: 失敗を確認** — `pytest tests/test_comps.py tests/test_selection.py -v` → FAIL
- [ ] **Step 3: `comps.py` と `selection.py` を実装**（CSV 読み込みは標準 `csv` モジュールを使う）
- [ ] **Step 4: 通過を確認** — 同コマンド → PASS
- [ ] **Step 5: コミット** — `git commit -m "feat: comps CSV source and comp selection with radius widening"`

---

### Task 3: 季節係数と分位点推計（推計部品の差し替え口）

**Files:**
- Create: `src/lodging_model/seasonality.py`, `src/lodging_model/estimation.py`
- Test: `tests/test_seasonality.py`, `tests/test_estimation.py`, `tests/fixtures/seasonality_small.csv`

**Interfaces:**
- Consumes: `CompSelection`, `Comp`（Task 2）、`PropertySpec`, `Scenario`, `Sourced`（Task 1）
- Produces:
  - `SeasonalIndex(factors: dict[int, float], source: str)`。12 か月の平均が 1.0 になるように正規化する。
  - `load_seasonal_index(path: Path, prefecture: str, facility_type: FacilityType) -> SeasonalIndex`。CSV 列: `prefecture,facility_type,month,occupancy,source`。該当の行がなければ `ValueError`。
  - `MonthlyDrivers(adr: dict[int, Sourced], occupancy: dict[int, Sourced])`（1 客室あたり）
  - `ScenarioDrivers = dict[Scenario, MonthlyDrivers]`
  - `class Estimator(Protocol): def estimate(self, selection: CompSelection, spec: PropertySpec, seasonal: SeasonalIndex) -> ScenarioDrivers`
  - `QuantileEstimator()`

推計ルール:
- 月 m のデータを持つ比較物件が `min_comps_per_month` 件以上ある場合: その月の比較物件の単価・稼働率それぞれの分位点（`numpy.quantile`、線形補間）を使う。`kind="comps"`、`source` は「比較物件 N 件の 8 月の下位 25%」のような文にする。
- 足りない月: 比較物件の年間平均値の分位点を使い、稼働率には `seasonal.factors[m]` を掛けて 1.0 で丸める。単価には季節係数を掛けない。`kind="statistic"`、`source` には季節係数の出典を含める。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_seasonal_index_normalized_to_mean_one():
    idx = load_seasonal_index(FIXTURES / "seasonality_small.csv", "サンプル県", "vacation_rental")
    assert sum(idx.factors.values()) / 12 == pytest.approx(1.0)

def test_quantile_estimator_uses_monthly_quantiles_when_enough_comps():
    # 8 月の単価が 10000,20000,30000,40000,50000 の比較物件 5 件
    d = QuantileEstimator().estimate(sel, spec, flat_index)
    assert d["pessimistic"].adr[8].value == 20000
    assert d["base"].adr[8].value == 30000
    assert d["optimistic"].adr[8].value == 40000
    assert d["pessimistic"].adr[8].kind == "comps"

def test_quantile_estimator_falls_back_to_seasonal_index_for_sparse_month():
    # 2 月のデータは 2 件しかない。年間平均稼働率の中央値 0.5、2 月の季節係数 0.6
    d = QuantileEstimator().estimate(sel, spec, idx)
    assert d["base"].occupancy[2].value == pytest.approx(0.30)
    assert d["base"].occupancy[2].kind == "statistic"

def test_fallback_occupancy_is_capped_at_one():
    # 年間平均稼働率の中央値 0.8、季節係数 1.5 → 1.0
```

- [ ] **Step 2: 失敗を確認** — `pytest tests/test_seasonality.py tests/test_estimation.py -v` → FAIL
- [ ] **Step 3: 実装**
- [ ] **Step 4: 通過を確認** → PASS
- [ ] **Step 5: コミット** — `git commit -m "feat: seasonal index and quantile estimator"`

---

### Task 4: 売上計算と運営費ひな型

**Files:**
- Create: `src/lodging_model/revenue.py`, `src/lodging_model/opex.py`, `src/lodging_model/templates/opex/{vacation_rental,hotel,ryokan}.yaml`
- Test: `tests/test_revenue.py`, `tests/test_opex.py`

**Interfaces:**
- Consumes: `Assumptions`, `FacilityType`, `Sourced`（Task 1）
- Produces:
  - `operating_days(year: int, month: int, available_nights_per_year: int) -> float` = その月の日数 × `available_nights_per_year / 365`
  - `MonthRevenue(room_revenue, net_revenue, occupied_room_nights, bookings)`
  - `month_revenue(rooms: int, adr: float, occupancy: float, days: float, ramp: float, a: Assumptions) -> MonthRevenue`
    - 実効稼働率 = `min(1.0, occupancy × ramp)`。掛け目は稼働率にかける（客室売上を掛け目の割合だけ減らし、予約件数に連動する変動費も同じ割合で減らす）。
    - `room_revenue = rooms × adr × 実効稼働率 × days`
    - `bookings = occupied_room_nights / avg_length_of_stay_nights`
    - `net_revenue = room_revenue × (1 − ota_commission_rate − payment_fee_rate) + bookings × other_revenue_per_booking`（清掃料など。設計書 §5.7 の「その他売上」）
  - `Basis = Literal["fixed_annual","per_booking","per_occupied_room_night","pct_of_revenue","per_room_annual"]`
  - `OpexItem(key: str, label: str, basis: Basis, amount: Sourced)`
  - `load_opex_template(facility_type: FacilityType) -> list[OpexItem]`（`importlib.resources` で読む。`kind="assumption"`）
  - `apply_overrides(items: list[OpexItem], overrides: dict[str, float]) -> list[OpexItem]`（上書きした項目は `kind="input"`、`source="物件条件ファイル"`。未知のキーは `KeyError`）
  - `annual_opex(items, rooms: int, net_revenue: float, occupied_room_nights: float, bookings: float, multiplier: float = 1.0) -> dict[str, float]`

ひな型の既定値（すべて `source: "仮置き値（出典調査前）"`）:

| タイプ | key: basis = 金額 |
|---|---|
| vacation_rental | cleaning: per_booking=8000 / linen: per_booking=2000 / consumables: per_occupied_room_night=500 / management: pct_of_revenue=0.20 / utilities: fixed_annual=360000 / internet: fixed_annual=60000 / insurance: fixed_annual=60000 / property_tax: fixed_annual=150000 / repair_reserve: pct_of_revenue=0.03 |
| hotel | staff: per_room_annual=1200000 / cleaning_linen: per_occupied_room_night=2500 / utilities: per_room_annual=300000 / system: fixed_annual=600000 / insurance: per_room_annual=20000 / property_tax: per_room_annual=60000 / repair_reserve: pct_of_revenue=0.03 |
| ryokan | hotel と同じ項目で staff=1800000 に変更し、food: per_occupied_room_night=6000 を追加 |

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_month_revenue_hand_calculated():
    a = Assumptions(ota_commission_rate=0.15, payment_fee_rate=0.0, avg_length_of_stay_nights=2.0)
    r = month_revenue(rooms=1, adr=20000, occupancy=0.5, days=30, ramp=0.6, a=a)
    assert r.room_revenue == pytest.approx(180_000)
    assert r.net_revenue == pytest.approx(153_000)
    assert r.occupied_room_nights == pytest.approx(9.0)
    assert r.bookings == pytest.approx(4.5)

def test_effective_occupancy_capped_at_one():
    r = month_revenue(rooms=2, adr=10000, occupancy=1.2, days=30, ramp=1.0, a=a0)
    assert r.occupied_room_nights == pytest.approx(60)

def test_operating_days_with_180_night_cap():
    assert operating_days(2027, 1, 180) == pytest.approx(31 * 180 / 365)
    assert operating_days(2028, 2, 365) == 29

def test_annual_opex_by_basis():
    items = load_opex_template("vacation_rental")
    o = annual_opex(items, rooms=1, net_revenue=5_000_000, occupied_room_nights=150, bookings=75)
    assert o["cleaning"] == 600_000 and o["management"] == 1_000_000 and o["consumables"] == 75_000

def test_override_marks_item_as_input_and_rejects_unknown_key():
    items = apply_overrides(load_opex_template("hotel"), {"staff": 900_000})
    staff = next(i for i in items if i.key == "staff")
    assert staff.amount.value == 900_000 and staff.amount.kind == "input"
    with pytest.raises(KeyError):
        apply_overrides(items, {"nonexistent": 1})
```

- [ ] **Step 2: 失敗を確認** — `pytest tests/test_revenue.py tests/test_opex.py -v` → FAIL
- [ ] **Step 3: 実装**
- [ ] **Step 4: 通過を確認** → PASS
- [ ] **Step 5: コミット** — `git commit -m "feat: monthly revenue and facility-type opex templates"`

---

### Task 5: 初期投資の推計

**Files:**
- Create: `src/lodging_model/capex.py`, `src/lodging_model/templates/capex.yaml`
- Test: `tests/test_capex.py`, `tests/fixtures/acquisition_unit_prices_small.csv`

**Interfaces:**
- Consumes: `PropertySpec`, `Sourced`（Task 1）
- Produces:
  - `InitialInvestment(acquisition: Sourced, renovation: Sourced, renovation_low: float, renovation_high: float, preopening: Sourced)`。プロパティ `total -> float` = 取得 + 改修（中位）+ 開業準備
  - `estimate_investment(spec: PropertySpec, unit_prices_path: Path) -> InitialInvestment`

ルール:
- 入力値があればそれを使う（`kind="input"`。改修費が入力値のときは low = high = 入力値）。
- 取得価格の推計 = `unit_prices_path` の CSV（列 `prefecture,facility_type,price_per_m2,source`）の単価 × 延床面積（`kind="estimate"`）。該当の行がなければ、「取得価格を入力するか単価表に追加してください」という `ValueError`。
- 改修費の推計 = `capex.yaml` の `renovation_per_m2[facility_type][grade]` にある `{low, mid, high}` × 延床面積。中位値を使う（`kind="estimate"`）。
- 開業準備費の推計 = `preopening_per_room[facility_type]` × 客室数。

`capex.yaml` の仮置き値（円/m²、`source: "仮置き値（出典調査前）"`）:
- vacation_rental: light 50000/80000/120000、standard 100000/150000/220000、full 200000/300000/450000
- hotel・ryokan: light 80000/120000/180000、standard 150000/220000/320000、full 300000/420000/600000
- preopening_per_room: vacation_rental 2000000、hotel 800000、ryokan 1200000

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_inputs_take_precedence_and_are_marked_input():
    inv = estimate_investment(spec(acquisition_price=30e6, renovation_cost=20e6, preopening_cost=3e6), PRICES)
    assert inv.total == 53e6
    assert inv.acquisition.kind == inv.renovation.kind == inv.preopening.kind == "input"
    assert inv.renovation_low == inv.renovation_high == 20e6

def test_estimates_from_unit_tables():
    inv = estimate_investment(spec(floor_area_m2=120, renovation_grade="standard", rooms=1), PRICES)  # 単価 100000/m²
    assert inv.acquisition.value == 12e6 and inv.acquisition.kind == "estimate"
    assert (inv.renovation_low, inv.renovation.value, inv.renovation_high) == (12e6, 18e6, 26.4e6)
    assert inv.preopening.value == 2e6

def test_missing_unit_price_row_raises_helpful_error():
    with pytest.raises(ValueError, match="取得価格を入力"):
        estimate_investment(spec(location=Location(prefecture="未登録県", ...)), PRICES)
```

- [ ] **Step 2: 失敗を確認** — `pytest tests/test_capex.py -v` → FAIL
- [ ] **Step 3: 実装**
- [ ] **Step 4: 通過を確認** → PASS
- [ ] **Step 5: コミット** — `git commit -m "feat: initial investment estimation with input precedence"`

---

### Task 6: 借入返済・減価償却・税

**Files:**
- Create: `src/lodging_model/financing.py`, `src/lodging_model/depreciation.py`, `src/lodging_model/tax.py`
- Test: `tests/test_financing.py`, `tests/test_depreciation.py`, `tests/test_tax.py`

**Interfaces:**
- Consumes: `FinancingSpec`, `BuildingSpec`, `TaxSpec`（Task 1）、`InitialInvestment`（Task 5）
- Produces:
  - `resolve_loan_amount(fin: FinancingSpec, total_investment: float, equity_ratio_override: float | None = None) -> float`。`equity_ratio` 指定時は `total × (1 − ratio)`。借入額が総投資額を超えたら `ValueError`。
  - `LoanYear(interest: float, principal: float)`
  - `loan_schedule(principal: float, annual_rate: float, years: int, method: Literal["annuity","equal_principal"], horizon: int) -> list[LoanYear]`。月次で計算して年に集計する。長さは `horizon`（完済後は 0）。
  - `USEFUL_LIFE = {"wood": 22, "steel": 34, "rc": 47}`、`EQUIPMENT_LIFE = 15`、`FIXTURES_LIFE = 5`、`RENOVATION_BUILDING_SHARE = 0.7`
  - `used_building_life(legal: int, age: int) -> int`（中古の簡便法。`age < legal` なら `(legal − age) + age × 0.2`、そうでなければ `legal × 0.2`。端数は切り捨て、最低 2 年）
  - `depreciation_schedule(inv: InitialInvestment, building: BuildingSpec, horizon: int, renovation_multiplier: float = 1.0) -> list[float]`。定額法で、次の 4 つの合計。
    - 取得価格 × building_ratio を中古耐用年数で償却
    - 改修費 × multiplier × 0.7 を新築の法定耐用年数で償却
    - 改修費 × multiplier × 0.3 を 15 年で償却
    - 開業準備費を 5 年で償却
  - `DEFAULT_TAX_RATES = {"corporate": 0.30, "individual": 0.30}`
  - `annual_taxes(pretax: list[float], rate: float) -> list[float]`。欠損は計算期間内で無期限に繰り越す。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_annuity_hand_calculated_10m_1pct_10y():
    s = loan_schedule(10_000_000, 0.01, 10, "annuity", horizon=12)
    assert s[0].interest == pytest.approx(95_627.97, abs=1)
    assert s[0].principal == pytest.approx(955_621.48, abs=1)
    assert sum(y.principal for y in s) == pytest.approx(10_000_000, abs=1)
    assert s[10] == LoanYear(0, 0) and len(s) == 12

def test_equal_principal_year1():
    s = loan_schedule(12_000_000, 0.012, 10, "equal_principal", horizon=10)
    assert s[0].principal == pytest.approx(1_200_000)

def test_loan_from_equity_ratio_and_overflow_rejected():
    assert resolve_loan_amount(FinancingSpec(equity_ratio=0.3, annual_rate=0.01, years=10), 50e6) == pytest.approx(35e6)
    with pytest.raises(ValueError):
        resolve_loan_amount(FinancingSpec(loan_amount=60e6, annual_rate=0.01, years=10), 50e6)

def test_used_building_life_simplified_method():
    assert used_building_life(22, 10) == 14
    assert used_building_life(22, 30) == 4
    assert used_building_life(22, 100) == 4

def test_depreciation_schedule_components():
    # 取得 20e6（建物比率 0.5、木造築 30 年 → 4 年）、改修 10e6、開業準備 1e6
    d = depreciation_schedule(inv, BuildingSpec(structure="wood", age_years=30), horizon=6)
    assert d[0] == pytest.approx(10e6/4 + 7e6/22 + 3e6/15 + 1e6/5)
    assert d[5] == pytest.approx(7e6/22 + 3e6/15)

def test_tax_loss_carryforward():
    assert annual_taxes([-1_000_000, 600_000, 1_000_000], 0.3) == pytest.approx([0, 0, 180_000])
```

- [ ] **Step 2: 失敗を確認** — `pytest tests/test_financing.py tests/test_depreciation.py tests/test_tax.py -v` → FAIL
- [ ] **Step 3: 実装**
- [ ] **Step 4: 通過を確認** → PASS
- [ ] **Step 5: コミット** — `git commit -m "feat: loan schedule, depreciation and tax with loss carryforward"`

---

### Task 7: 年次収支（シナリオ別 10 年）

**Files:**
- Create: `src/lodging_model/cashflow.py`
- Test: `tests/test_cashflow.py`

**Interfaces:**
- Consumes: `month_revenue`, `operating_days`, `annual_opex`（Task 4）、`MonthlyDrivers`（Task 3）、`InitialInvestment`（Task 5）、`resolve_loan_amount`, `loan_schedule`, `depreciation_schedule`, `annual_taxes`, `DEFAULT_TAX_RATES`（Task 6）
- Produces:
  - `Adjustments(adr_multiplier=1.0, occupancy_delta=0.0, opex_multiplier=1.0, renovation_multiplier=1.0, equity_ratio: float | None = None, annual_rate_delta=0.0)`（frozen dataclass）
  - `YearRow(year, room_revenue, net_revenue, opex, depreciation, operating_profit, interest, principal, pretax, tax, cash_flow, cumulative_cash_flow)`
  - `Projection(scenario: Scenario, rows: list[YearRow], equity: float, total_investment: float)`
  - `project(spec: PropertySpec, drivers: MonthlyDrivers, opex_items: list[OpexItem], inv: InitialInvestment, scenario: Scenario, adj: Adjustments = Adjustments()) -> Projection`

計算ルール:
- y 年目（1 始まり）は、開業月から数えて 12(y−1)〜12y−1 か月目。暦の年・月は `spec.opening` から進める。
- 掛け目 = `ramp_up[min(y−1, len(ramp_up)−1)]`
- 稼働率 = `drivers.occupancy[m] + occupancy_delta`（0 未満は 0）。単価 = `drivers.adr[m] × adr_multiplier`
- 総投資額 = 取得 + 改修 × renovation_multiplier + 開業準備。借入 = `resolve_loan_amount(..., equity_ratio_override=adj.equity_ratio)`、自己資金 = 総投資額 − 借入
- 金利 = `annual_rate + annual_rate_delta`
- `operating_profit = net_revenue − opex − depreciation`、`pretax = operating_profit − interest`
- `cash_flow = operating_profit + depreciation − interest − principal − tax`
- 税率は `spec.tax.effective_rate` があればそれを、なければ `DEFAULT_TAX_RATES[entity]` を使う。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_ramp_up_applies_06_08_10_by_year():
    # 全月 単価 10000・稼働率 0.5、客室 1、365 日、手数料 0、運営費 0、投資 0 のケース
    p = project(spec0, flat_drivers(10000, 0.5), [], zero_inv, "base")
    assert [r.room_revenue for r in p.rows[:3]] == pytest.approx([365*5000*0.6, 365*5000*0.8, 365*5000*1.0])

def test_july_opening_year1_spans_july_to_june():
    # 7〜12 月だけ稼働率 1.0、他は 0。7 月開業なら 1 年目は 7 月〜翌 6 月
    p = project(spec_opening(date(2027, 7, 1)), drivers_jul_dec_only(), [], zero_inv, "base")
    assert p.rows[0].room_revenue == pytest.approx(184 * 10000 * 0.6)

def test_cash_flow_identity_holds_every_year():
    p = project(sample_spec, sample_drivers, sample_opex, sample_inv, "pessimistic")
    for r in p.rows:
        assert r.cash_flow == pytest.approx(r.operating_profit + r.depreciation - r.interest - r.principal - r.tax)
    assert p.rows[-1].cumulative_cash_flow == pytest.approx(sum(r.cash_flow for r in p.rows))
    assert len(p.rows) == 10

def test_equity_and_total_reflect_adjustments():
    p = project(spec_equity_ratio(0.3), d, items, inv_total_50m, "base", Adjustments(renovation_multiplier=0.5, equity_ratio=0.5))
    # 改修 20e6 → 10e6、総投資額 40e6、自己資金 20e6
    assert (p.total_investment, p.equity) == pytest.approx((40e6, 20e6))
```

- [ ] **Step 2: 失敗を確認** — `pytest tests/test_cashflow.py -v` → FAIL
- [ ] **Step 3: 実装**
- [ ] **Step 4: 通過を確認** → PASS
- [ ] **Step 5: コミット** — `git commit -m "feat: 10-year scenario projection with ramp-up"`

---

### Task 8: 回収年数と Go/No-Go 判定

**Files:**
- Create: `src/lodging_model/decision.py`
- Test: `tests/test_decision.py`

**Interfaces:**
- Consumes: `Projection`（Task 7）
- Produces:
  - `payback_years(cash_flows: list[float], target: float) -> float | None`。累積額が初めて target 以上になる年を、その年の中で線形補間して返す。届かなければ `None`。
  - `Check(name: str, passed: bool, detail: str)`
  - `Decision(go: bool, checks: list[Check], payback_equity: float | None, payback_total: float | None, basis: Literal["equity","total"])`
  - `decide(pessimistic: Projection, basis: Literal["equity","total"], limit_years: int) -> Decision`

判定内容（`checks` の並び順）:
1. `"2年目以降の手元資金がプラス"`: `rows[1:]` のすべてで `cash_flow > 0`。失敗したときの `detail` には、マイナスになった年と金額を列挙する。
2. `"回収年数"`: 選んだ基準の回収年数が `limit_years` 以下。`None` のときの `detail` は `"10年以内に回収できず"`。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_payback_interpolates_within_year():
    assert payback_years([-1, 4, 4, 4], 10) == pytest.approx(3.75)

def test_payback_none_when_not_reached():
    assert payback_years([1, 1, 1], 10) is None

def test_year1_loss_allowed_but_later_loss_fails():
    ok = decide(proj(cash=[-5e6] + [6e6]*9, equity=10e6, total=30e6), "equity", 5)
    assert ok.checks[0].passed
    ng = decide(proj(cash=[1e6, -1e5] + [6e6]*8, equity=10e6, total=30e6), "equity", 5)
    assert not ng.checks[0].passed and "2年目" in ng.checks[0].detail

def test_basis_switch_changes_verdict():
    p = proj(cash=[-5e6] + [6e6]*9, equity=10e6, total=30e6)
    # 自己資金: 累積 -5,1,7,13 → 3.5 年 / 総投資額: … 30e6 に届くのは 7 年目（≈6.83 年）
    assert decide(p, "equity", 5).go is True
    assert decide(p, "total", 5).go is False
    assert decide(p, "total", 5).payback_equity == pytest.approx(3.5)

def test_never_paid_back_is_no_go_with_message():
    d = decide(proj(cash=[1e5]*10, equity=10e6, total=30e6), "equity", 5)
    assert not d.go and d.checks[1].detail == "10年以内に回収できず"
```

- [ ] **Step 2: 失敗を確認** — `pytest tests/test_decision.py -v` → FAIL
- [ ] **Step 3: 実装**
- [ ] **Step 4: 通過を確認** → PASS
- [ ] **Step 5: コミット** — `git commit -m "feat: payback calculation and go/no-go decision"`

---

### Task 9: 逆算（損益分岐）と感度分析

**Files:**
- Create: `src/lodging_model/breakeven.py`, `src/lodging_model/sensitivity.py`
- Test: `tests/test_breakeven.py`, `tests/test_sensitivity.py`

**Interfaces:**
- Consumes: `Adjustments`（Task 7）
- Produces:
  - `BreakevenResult(lever: str, label: str, current_go: bool, threshold: float | None, unit: str)`
  - `find_breakevens(is_go: Callable[[Adjustments], bool]) -> list[BreakevenResult]`
  - `SensitivityRow(label: str, payback_down: float | None, payback_up: float | None)`
  - `sensitivity(payback: Callable[[Adjustments], float | None]) -> list[SensitivityRow]`

逆算は、関数の単調性を前提にせず格子を総当たりする（自己資金比率は回収基準によって単調にならないため）。

| lever | label | 単位 | No-Go のとき: Go になる最小値を探す | Go のとき: Go を保てる限界を探す |
|---|---|---|---|---|
| occupancy_delta | 稼働率 | ポイント | 0〜+0.50（0.005 刻み） | 0〜−0.50 |
| adr_multiplier | 単価 | % | 1.00〜3.00（0.01 刻み） | 1.00〜0.00 |
| renovation_multiplier | 改修費 | % | 1.00〜0.00（0.01 刻み） | 1.00〜3.00 |
| equity_ratio | 自己資金比率 | % | 0.00〜1.00（0.01 刻み）で Go になる最小値 | 同じ範囲で Go になる最小値と最大値（`threshold` は最小値。`label` に範囲を入れる） |

格子の範囲内で見つからなければ `threshold=None`。格子点は `round(i × step, 6)` で作り、浮動小数の誤差で境界を取りこぼさないようにする。

感度分析の行（悲観シナリオ・設定した回収基準の回収年数）: 単価 ±10%、稼働率 ±5 ポイント、運営費 ±10%、改修費 ±20%、金利 ±1 ポイント。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_breakeven_occupancy_threshold_found_on_grid():
    is_go = lambda adj: adj.occupancy_delta >= 0.073
    r = next(b for b in find_breakevens(is_go) if b.lever == "occupancy_delta")
    assert r.current_go is False and r.threshold == pytest.approx(0.075)

def test_breakeven_none_when_unreachable():
    r = next(b for b in find_breakevens(lambda adj: False) if b.lever == "adr_multiplier")
    assert r.threshold is None

def test_breakeven_margin_when_already_go():
    is_go = lambda adj: adj.occupancy_delta >= -0.12
    r = next(b for b in find_breakevens(is_go) if b.lever == "occupancy_delta")
    assert r.current_go and r.threshold == pytest.approx(-0.12)

def test_sensitivity_rows_and_order():
    rows = sensitivity(lambda adj: 4.0 / adj.adr_multiplier)
    assert [r.label for r in rows] == ["単価 ±10%", "稼働率 ±5pt", "運営費 ±10%", "改修費 ±20%", "金利 ±1pt"]
    assert rows[0].payback_down == pytest.approx(4.0 / 0.9)
```

- [ ] **Step 2: 失敗を確認** — `pytest tests/test_breakeven.py tests/test_sensitivity.py -v` → FAIL
- [ ] **Step 3: 実装**
- [ ] **Step 4: 通過を確認** → PASS
- [ ] **Step 5: コミット** — `git commit -m "feat: breakeven grid search and one-at-a-time sensitivity"`

---

### Task 10: サンプルデータ・評価パイプライン・CLI

**Files:**
- Create: `scripts/make_sample_data.py`, `data/sample/{comps.csv,seasonality.csv,acquisition_unit_prices.csv}`, `examples/properties/{vacation_rental,hotel,ryokan}.yaml`, `src/lodging_model/pipeline.py`, `src/lodging_model/cli.py`
- Test: `tests/test_pipeline.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: Task 1〜9 のすべて
- Produces:
  - `EvaluationResult(spec, selection, seasonal, drivers: ScenarioDrivers, opex_items, investment, projections: dict[Scenario, Projection], decision, breakevens, sensitivity)`
  - `evaluate(spec: PropertySpec, source: CompSource, seasonality_path: Path, unit_prices_path: Path, estimator: Estimator | None = None) -> EvaluationResult`（`estimator` を省略したら `QuantileEstimator()`）
  - CLI: `lodging-model evaluate PROPERTY_YAML --comps CSV --seasonality CSV --unit-prices CSV --out HTML`。終了コードは成功時 0、`InsufficientCompsError` / `ValueError` のときはメッセージを標準エラーに出して 2。

サンプルデータ（`random.Random(20261129)` で固定生成）:
- 架空の「サンプル県サンプル市」で、中心は緯度 35.0・経度 135.0。
- vacation_rental 15 件（客室 1・定員 4〜8）、hotel 12 件（客室 20〜60）、ryokan 12 件（客室 8〜20）。中心から 0〜15 km に配置する。
- `source` 列はすべて「架空サンプルデータ」。季節係数（3 タイプ × 12 か月）と取得単価表も同じ扱いにする。
- examples の 3 物件は中心付近に置く。一棟貸しは `available_nights_per_year: 180`、ホテルは `loan_amount` 指定、旅館は 10 月開業にする。

- [ ] **Step 1: サンプルデータ生成スクリプトを書いて実行する** — `python scripts/make_sample_data.py` → 3 つの CSV ができ、2 回実行しても差分が出ない（`git diff --exit-code data/sample`）
- [ ] **Step 2: 失敗するテストを書く**

```python
@pytest.mark.parametrize("name", ["vacation_rental", "hotel", "ryokan"])
def test_evaluate_examples_end_to_end(name):
    r = evaluate(load_property(EXAMPLES / f"{name}.yaml"), CsvCompSource(SAMPLE / "comps.csv"),
                 SAMPLE / "seasonality.csv", SAMPLE / "acquisition_unit_prices.csv")
    assert set(r.projections) == {"pessimistic", "base", "optimistic"}
    assert r.projections["pessimistic"].rows[2].room_revenue <= r.projections["base"].rows[2].room_revenue
    assert len(r.breakevens) == 4 and len(r.sensitivity) == 5

def test_custom_estimator_is_used():
    # Estimator を満たすスタブを渡すと、その値が drivers に入る

def test_cli_writes_html_and_returns_0(tmp_path):
    assert main(["evaluate", str(EXAMPLES / "hotel.yaml"), "--comps", ..., "--out", str(tmp_path / "r.html")]) == 0
    assert (tmp_path / "r.html").exists()

def test_cli_returns_2_on_no_comps(tmp_path, capsys):
    # 中心から 100 km 離れた物件 → 2、stderr に "50 km"
```

- [ ] **Step 3: 失敗を確認** — `pytest tests/test_pipeline.py tests/test_cli.py -v` → FAIL
- [ ] **Step 4: `pipeline.py` と `cli.py` を実装**（逆算・感度分析は、悲観シナリオで `project` → `decide` を呼ぶクロージャを渡す。CLI は Task 11 ができるまで `render_html` の代わりに最小限の HTML を書いてよい）
- [ ] **Step 5: 通過を確認** → PASS
- [ ] **Step 6: コミット** — `git commit -m "feat: evaluation pipeline, CLI and fictional sample data"`

---

### Task 11: 根拠付き HTML レポート

**Files:**
- Create: `src/lodging_model/report.py`, `src/lodging_model/templates/report.html.j2`
- Modify: `src/lodging_model/cli.py`（`render_html` を使う）
- Create: `README.md`（使い方。既存の 1 行を置き換える）
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `EvaluationResult`（Task 10）
- Produces: `render_html(result: EvaluationResult) -> str`（外部ファイルに依存しない 1 枚の HTML。グラフは matplotlib の PNG を base64 で埋め込む。matplotlib は `Agg` バックエンドを使う）

セクション（設計書 §5.13 の順）:
1. 判定（Go/No-Go、各 `Check` の合否と detail、自己資金基準と総投資額基準の両方の回収年数。判定に使った基準を明示する）
2. シナリオ別の 10 年収支表（5 年目までを強調）と、累積手元資金の推移グラフ（3 シナリオ＋回収対象額の水平線）
3. 根拠
   - 比較物件一覧（選定条件、使った半径、半径を広げたか、件数不足の警告）
   - 月別の単価・稼働率とその出典
   - 初期投資（推計値は改修費の幅も表示）
   - 運営費の項目、仮定値の一覧（立ち上がり期の掛け目を含む）
4. 逆算結果
5. 感度分析表

`Sourced.kind` ごとに CSS クラス `kind-input / kind-estimate / kind-assumption / kind-comps / kind-statistic` を付け、凡例を表示する。推計値と仮定値には背景色を付ける。出典に「架空」を含むデータを使ったときは、ページ上部に「架空のサンプルデータに基づく試算です」という帯を出す。

- [ ] **Step 1: 失敗するテストを書く**

```python
def test_report_contains_all_sections_and_verdict(result_vr):
    html = render_html(result_vr)
    for heading in ["判定", "シナリオ別収支", "根拠", "逆算", "感度分析"]:
        assert heading in html
    assert ("Go" in html) or ("No-Go" in html)

def test_estimates_and_assumptions_are_visually_marked(result_vr):
    html = render_html(result_vr)
    assert 'class="kind-estimate' in html and 'class="kind-assumption' in html

def test_fictional_banner_shown_for_sample_data(result_vr):
    assert "架空のサンプルデータに基づく試算です" in render_html(result_vr)

def test_insufficient_comps_warning_rendered(result_with_3_comps):
    assert "件数不足" in render_html(result_with_3_comps)

def test_unrecovered_payback_rendered_as_text(result_never_payback):
    assert "10年以内に回収できず" in render_html(result_never_payback)
```

- [ ] **Step 2: 失敗を確認** — `pytest tests/test_report.py -v` → FAIL
- [ ] **Step 3: 実装し、CLI を `render_html` につなぐ**
- [ ] **Step 4: 通過を確認** — `pytest -v` → 全件 PASS
- [ ] **Step 5: 3 タイプのレポートを生成して目視確認** — `lodging-model evaluate examples/properties/<type>.yaml --comps data/sample/comps.csv --seasonality data/sample/seasonality.csv --unit-prices data/sample/acquisition_unit_prices.csv --out out/<type>.html` を 3 タイプ分実行する。Playwright でスクリーンショットを撮り、表・グラフ・色分け・架空データの帯が表示されていることを確認する（`out/` は `.gitignore` に入れる）。
- [ ] **Step 6: README に使い方を書く**（インストール、CLI の例、CSV の列定義、サンプルデータは架空であること）
- [ ] **Step 7: コミット** — `git commit -m "feat: HTML report with provenance styling, README"`
