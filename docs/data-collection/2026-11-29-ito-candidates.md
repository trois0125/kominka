# 伊東市の候補物件探し（Cowork への依頼）

目的：伊東市で、旅館業許可（簡易宿所）の一棟貸しとして悲観シナリオでも Go になる物件を探す。
総投資額（取得費＋改修費＋開業準備費約 200 万円）は目安 2,000 万円、上限 3,000 万円。

この依頼は 2 つ。どちらも、Cowork から Chrome で各サイトの画面を見て書き写す。サイトの利用規約に従い、表示されている数字だけを記録し、推測で埋めない。

---

## 依頼 1：比較物件の設備確認と追加（AirROI）

いまの比較物件 18 件（`data/ito/comps_airroi.csv`）は、設備の印（`features` 列）を物件名から推定しただけなので、確認が必要。また、設備の種類ごとに 10 件以上ないと判定の信頼性が低い（現状：設備なし 9 件、温泉 6 件、サウナ 3 件、プール 1 件、海の眺望 4 件）。

1. 既存 18 件について、AirROI や Airbnb の掲載ページで設備を確認し、`features` 列を直す。
   - 使える印は `onsen`（温泉。源泉引き込みの風呂）、`sauna`（サウナ）、`pool`（プール）、`ocean_view`（海が見える）の 4 つ。複数あるときは `onsen;sauna` のようにセミコロンで区切る。どれもなければ空欄。
   - 確認できた行は、`source` 列の「／設備は物件名から推定（要確認）」を「／設備は掲載ページで確認」に書き換える。
2. 比較物件を追加して、「設備なし」と「温泉」をそれぞれ 10 件以上にする。範囲は前回と同じ（伊東市吉田を中心に半径 10 km 程度、一棟貸し、定員 3〜12 人）。足りなければ伊東市全域まで広げてよい。
3. 列の書き方は前回の依頼（`docs/data-collection/2026-11-29-airroi-ito-yoshida.md`）と同じで、最後に `features` 列を加える。

## 依頼 2：候補物件の一覧（不動産サイト）

伊東市の売り物件から、一棟貸しにできそうな中古戸建・別荘・古民家を 10〜20 件集めて `data/ito/candidates.csv` に記入する（1 行目の YOSHIDA は記入済みの見本）。

探す条件:
- 伊東市内の中古戸建・別荘・古民家（土地のみ・マンションは除く）
- 価格 2,500 万円以下（改修費と開業準備費を足して上限 3,000 万円に収まる範囲）
- 定員 4〜12 人程度を想定できる広さ（延床 60〜250 ㎡ くらい）
- 温泉付き（温泉権あり）の物件は積極的に入れる。目安の上限が設備なし物件より高いため

| 列 | 記入内容 |
|---|---|
| candidate_id | 自由な ID（例 `ITO01`）。重複しないこと |
| name | 物件名（サイト上の名称） |
| url | 掲載ページの URL |
| price_jpy | 価格（円。税込表示ならそのまま） |
| lat, lon | 緯度・経度（地図から読み取る。小数） |
| municipality | `伊東市` |
| capacity | 想定定員（目安：寝室数 × 2。和室も 1 室 2 人） |
| floor_area_m2 | 延床面積（㎡） |
| structure | `wood`（木造）/ `steel`（鉄骨造）/ `rc`（鉄筋コンクリート造） |
| built_year | 築年（西暦。例 1989） |
| renovation_grade | 想定する改修：`light`（手直し程度）/ `standard`（水回り＋内装）/ `full`（全面）。迷ったら `standard` |
| renovation_cost_jpy | 改修費の見積もりがあれば（円）。なければ空欄（モデルが推計） |
| features | `onsen` / `sauna` / `pool` / `ocean_view`（セミコロン区切り。なければ空欄） |
| notes | 気づいたこと。特に「別荘地（管理規約あり）」「市街化調整区域」「自然公園の特別地域」「再建築不可」「浄化槽」「温泉の権利金・月額」などの記載は必ず書く |

## 渡すもの

- 更新した `comps_airroi.csv`（features 列つき）
- `candidates.csv`

## 受け取った後の手順（Claude 側）

```bash
lodging-model screen data/ito/candidates.csv \
  --base properties/ito_screen_base.yaml \
  --comps data/ito/comps_airroi.csv \
  --seasonality data/ito/seasonality_airroi.csv \
  --unit-prices data/sample/acquisition_unit_prices.csv \
  --out-dir out/ito_screen
```

`out/ito_screen/summary.html` に順位一覧、`<candidate_id>.html` に各物件のレポートが出る。

## 判定の前提（共通設定 `properties/ito_screen_base.yaml`）

旅館業許可（365 日）、運営代行 売上の 20%、自己資金 30%・金利 2%・15 年、開業 2027 年 10 月。
候補ごとに比較物件は「同じ設備を持つ物件」に絞られる（設備なしの候補は設備なしの比較物件と比べる）。
