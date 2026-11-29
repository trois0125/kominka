# kominka — 宿泊施設の開業前投資判断モデル

候補物件の条件（YAML）と周辺の比較物件データ（CSV）から、悲観・基本・楽観の 3 シナリオで 10 年分の収支を計算し、**Go/No-Go** を判定して根拠付きの HTML レポートを出力します。

- 判定基準（悲観シナリオ）: 2 年目以降の各年の手元資金（税・借入返済後）がプラス、かつ回収年数が 5 年以内（自己資金基準。設定で総投資額基準に切り替え可）
- 悲観・基本・楽観 = 比較物件の単価・稼働率の下位 25%・中央値・上位 25%
- 立ち上がり期の掛け目（稼働率に適用）: 1 年目 60%、2 年目 80%、3 年目以降 100%
- No-Go のときは「何がどれだけ改善すれば Go か」の逆算と、感度分析も出力します

設計書: `docs/superpowers/specs/2026-11-29-lodging-investment-model-design.md`

> **注意:** `data/sample/` と `examples/properties/` のデータはすべて**架空**です。運営費・改修単価・取得単価の既定値（`src/lodging_model/templates/`）も出典調査前の仮置き値です。実際の判断に使う前に、実データと根拠のある値に置き換えてください。

## インストール

```bash
pip install -e ".[dev]"
```

## 使い方

```bash
lodging-model evaluate examples/properties/ryokan.yaml \
  --comps data/sample/comps.csv \
  --seasonality data/sample/seasonality.csv \
  --unit-prices data/sample/acquisition_unit_prices.csv \
  --out out/ryokan.html
```

終了コードは成功時 0、入力エラー（比較物件が見つからない、借入額が総投資額を超える等）のとき 2 です。

### 候補物件の一括判定

```bash
lodging-model screen data/ito/candidates.csv \
  --base properties/ito_screen_base.yaml \
  --comps data/ito/comps_airroi.csv \
  --seasonality data/ito/seasonality_airroi.csv \
  --unit-prices data/sample/acquisition_unit_prices.csv \
  --out-dir out/ito_screen
```

候補物件 CSV（1 行 = 1 物件：価格・位置・定員・延床・構造・築年・改修・設備）と共通設定 YAML（借入条件・開業時期など）から全候補を判定し、`summary.html`（順位一覧と、設備の種類ごとの「Go になる総投資額の目安」）、`summary.csv`、各物件のレポートを出力します。`--target-budget`・`--max-budget` で総投資額の目安と上限（既定 2,000 万円・3,000 万円）を変えられます。

## 入力ファイル

### 物件条件（YAML）

`examples/properties/*.yaml` を参考にしてください。主な項目:

| 項目 | 内容 |
|---|---|
| `facility_type` | `vacation_rental`（一棟貸し・民泊）/ `hotel` / `ryokan` |
| `rooms`, `capacity`, `floor_area_m2` | 客室数・定員・延床面積 |
| `available_nights_per_year` | 年間営業可能日数（民泊の 180 日上限など。既定 365） |
| `acquisition_price`, `renovation_cost`, `preopening_cost` | 入力すれば優先。省略すると単価表から推計（レポートで「推計値」と表示） |
| `renovation_grade` | `light` / `standard` / `full` |
| `building` | 構造（`wood`/`steel`/`rc`）、築年数、取得価格のうち建物の割合、再取得価額 `replacement_cost`（同じ建物を新築したときの価額。省略すると構造別の新築単価 × 延床で推計） |
| `financing` | `loan_amount` か `equity_ratio` のどちらか一方、金利、年数、返済方式 |
| `payback_basis` | 判定に使う回収基準 `equity`（既定）/ `total` |
| `opex_overrides` | 運営費ひな型の項目を上書き（例 `{staff: 1500000}`） |
| `assumptions` | 分位点、比較物件の最低件数、立ち上がり期の掛け目、手数料率などの前提 |

### 比較物件（CSV、1 行 = 1 物件 × 1 か月）

`comp_id,name,lat,lon,prefecture,facility_type,rooms,capacity,floor_area_m2,review_count,rating,source,retrieved_on,month,adr_jpy,occupancy,occupancy_is_actual`

- `adr_jpy`: 稼働した 1 客室 1 泊あたりの平均単価（円）
- 任意の `features` 列: `onsen`/`sauna`/`pool`/`ocean_view` をセミコロン区切りで。候補物件に設備があれば同じ設備を持つ比較物件だけ、なければ設備のない比較物件だけと比べます
- `occupancy`: 0〜1。`occupancy_is_actual` は実績なら `true`、掲載カレンダー等からの推計なら `false`
- 利用規約に反する方法（禁止されたスクレイピング等）でデータを集めないでください

横持ち形式（1 行 = 1 物件）も読み込めます。列名に `month` がなければ横持ちとみなします。月別の `adr_m01`〜`adr_m12`・`occ_m01`〜`occ_m12` は空欄にでき、月別がない物件は年間平均（`annual_adr_jpy`・`annual_occupancy`）と季節係数で月別に配分します。空のテンプレートは `data/ito/comps_airroi.csv` にあります。

### 季節係数（CSV）

`prefecture,facility_type,month,occupancy,source` — 観光庁「宿泊旅行統計調査」などの月別稼働率。比較物件の月別データが少ない月の補正に使います。

### 取得単価（CSV）

`prefecture,facility_type,price_per_m2,source` — 取得価格を入力しない場合の推計に使います。

## 中古建物の耐用年数

改修費の建物部分（改修費の 70%）は取得した建物と合算して償却し、耐用年数は国税庁の取扱いに沿って次のように決めます（[タックスアンサー 5404](https://www.nta.go.jp/taxes/shiraberu/taxanswer/hojin/5404_qa.htm)）。簡易計算のため、実際の申告は税理士に確認してください。

| 改修費（建物部分） | 耐用年数 |
|---|---|
| 取得価額（建物部分）の 50% 以下 | 簡便法 |
| 取得価額の 50% 超〜再取得価額の 50% 以下 | 見積法の算式（取得価額と改修費で加重） |
| 再取得価額の 50% 超 | 法定耐用年数 |

## 推計方法の差し替え（第 2 段階向け）

`lodging_model.estimation.Estimator` プロトコル（`estimate(selection, spec, seasonal) -> ScenarioDrivers`）を満たすクラスを `pipeline.evaluate(..., estimator=...)` に渡すと、単価・稼働率の推計を予測モデル等に置き換えられます。

## テスト

```bash
pytest
```

## サンプルデータの再生成

```bash
python scripts/make_sample_data.py
```
