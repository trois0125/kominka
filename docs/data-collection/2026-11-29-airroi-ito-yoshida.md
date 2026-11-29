# AirROI データ収集依頼（伊東市吉田）

対象物件: `properties/ito_yoshida.yaml`（伊東市吉田965-97、地久保台別荘地の木造2階建 4LDK・延床106㎡、旅館業許可の一棟貸しとして運営する想定）

AirROI の API は呼び出しごとに課金されるため、Cowork から Chrome で AirROI の画面を操作し、表示されている数字を CSV に書き写す。
以下の「Cowork への依頼文」をそのまま Cowork に渡す。

---

## Cowork への依頼文

Chrome で AirROI（https://www.airroi.com）を開き、静岡県伊東市吉田周辺の Airbnb 一棟貸し物件のデータを集めて、2 つの CSV ファイルに記入してください。画面に表示されている数字だけを書き写し、表示されていない値は推測せず空欄にしてください。

### 0. 準備
- 通貨を JPY（円）に設定できれば設定する。できない場合は表示通貨のまま記録し、その日の為替レートで円に換算して、`source` 列に「USD→JPY 1ドル=○○円で換算」と書く。
- 物件ページ https://ark-next.com/bukken-detail/499 の地図から、対象物件のおおよその緯度・経度を確認してメモする（後で `properties/ito_yoshida.yaml` に反映するため）。

### 1. 比較物件 → `comps_airroi.csv`
対象:
- 中心: 伊東市吉田（一碧湖・地久保台・富戸駅の周辺）。半径 10 km 程度まで（一碧湖、富戸、川奈、伊豆高原、伊東市街の南側）。
- 物件タイプ: 一棟貸し（Entire home）。
- 規模: 定員 3〜12 人（できれば 4〜8 人、寝室 2〜4）。対象物件の定員は 6 人。
- 件数: 15 件以上（最低 10 件）。

1 物件 = 1 行。列は次のとおり（列の順番はテンプレートのまま）:

| 列 | 記入内容 |
|---|---|
| comp_id | AirROI / Airbnb の物件 ID（なければ IT001, IT002 … の連番） |
| name | 物件名 |
| lat, lon | 緯度・経度（小数。地図のピン位置から読み取る） |
| prefecture | `静岡県` |
| facility_type | `vacation_rental` |
| rooms | `1`（一棟貸しは 1 固定） |
| capacity | 定員（人） |
| floor_area_m2 | 分かれば延床（㎡）。分からなければ空欄 |
| review_count, rating | レビュー数・評価（分からなければ空欄） |
| source | `AirROI（Chrome で目視転記）` など、データの出どころ |
| retrieved_on | 記録した日（例 `2026-12-01`） |
| occupancy_is_actual | `false`（AirROI の稼働率は推計値のため） |
| annual_adr_jpy | 直近 12 か月の平均単価（1 泊あたり、円） |
| annual_occupancy | 直近 12 か月の平均稼働率（0〜1 の小数。例 45% → `0.45`） |
| adr_m01 … adr_m12 | 月別の平均単価（円）。m01 = 1 月。画面に月別があれば記入、なければ空欄 |
| occ_m01 … occ_m12 | 月別の稼働率（0〜1）。同上 |

- 月別の値は「単価と稼働率の両方」がそろう月だけ記入する（片方だけは不可）。
- 月別が 1 か月も記入できない物件は、`annual_adr_jpy` と `annual_occupancy` を必ず記入する。

### 2. 市場全体の月別稼働率 → `seasonality_airroi.csv`
AirROI の伊東市（Ito）のマーケット画面で、一棟貸しの月別稼働率（直近 12 か月）を記録する。12 行:

| prefecture | facility_type | month | occupancy | source |
|---|---|---|---|---|
| 静岡県 | vacation_rental | 1 | 0.38 | AirROI 伊東市マーケット（2026-12-01 取得） |
| … | … | … | … | … |

### 3. 渡すもの
- `comps_airroi.csv` と `seasonality_airroi.csv`（UTF-8 の CSV）
- 対象物件の緯度・経度
- 画面で気づいたこと（月別データがなかった、通貨換算した、件数が足りなかった など）

---

## 受け取った後の手順（Claude 側）

1. CSV を `data/ito/` に置き、対象物件の座標を `properties/ito_yoshida.yaml` に反映する。
2. 次のコマンドで評価する（取得価格は入力済みなので、取得単価表はサンプルのままで使われない）。

```bash
lodging-model evaluate properties/ito_yoshida.yaml \
  --comps data/ito/comps_airroi.csv \
  --seasonality data/ito/seasonality_airroi.csv \
  --unit-prices data/sample/acquisition_unit_prices.csv \
  --out out/ito_yoshida.html
```

## モデル外で確認が必要な事項（旅館業で運営する前に）

- 別荘地の管理規約・自治会ルールが営業目的の宿泊を認めているか
- 自然公園法 第2種特別地域のため、外観変更・増築には許可が必要
- 浄化槽の処理能力が宿泊施設としての定員に足りるか
- 旅館業（簡易宿所）許可の要件（伊東市・保健所）と消防設備
