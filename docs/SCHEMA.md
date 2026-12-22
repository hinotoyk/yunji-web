# docs/SCHEMA.md · 数据产物字段契约（单一出处）

`data/` 各产物的**字段契约与口径**统一写在这里（原来散在 `scripts/**/build_*.py` 文件头，阶段 6a 搬来）。
改字段先改这里 + 对应生成脚本；「管线怎么跑」见 README「维护与排障」。
前端只读产物，字段解释以外实现在 `front/`。

---

## 1. basic.json —— 马匹主表（唯一「前合并」数据源）

结构：`{"_meta": {"schema": "basic/v1", "updated": "...", "count": N}, "horses": [ … ]}`
（`_meta` 由 `save_basic` 每次重写；前端只读，勿手改——手改第二天会被 CI 抹掉，人工值走 §3 人工表。）

**字段模板与列序的唯一出处 = `scripts/core/basic_io.py::BASIC_FIELDS`（36 键，键序 = 落库列序）**，
两处历史副本（`build_registry.BASIC_TEMPLATE`、`merge_basic.py` 的局部 `ORDER`）已合成它：

- `BASIC_TEMPLATE` = 去掉「管线才写入的列」（`収得賞金`、`母父`、`馬齢`）→ 建档时初始化的模板；
- `BASIC_ORDER` = 去掉「不进固定列序的派生列」（性別_当前 / 通算成績_逐场 / 主勝鞍 由 `merge_races.move_after` 归位到同源字段之后）→ `merge_basic` 重排基准；
- 模板外的键（如人工新增列）在重排时**追加在末尾**，不丢数据；`獲得賞金` / `獲得賞金地方` 是旧字段名，重排时丢弃。

| # | 字段 | 建档默认值 | 建档模板 | 固定列序（merge 重排） | 说明 |
|---|---|---|---|---|---|
| 1 | `id` | `null` | ✓ | ✓ | 自增业务主键，后续所有关联（血统/studbook/netkeiba/races）都用它 |
| 2 | `nk_id` | `""` | ✓ | ✓ |  |
| 3 | `jbis_id` | `""` | ✓ | ✓ |  |
| 4 | `kb_id` | `""` | ✓ | ✓ | 2026-10 新增：keibabook 马页 id（status 任务写入，直连近況履歴补抹消日；三源对照键） |
| 5 | `馬名` | `""` | ✓ | ✓ | 2026-10 起支持 studbook 空名回填：`_tmp/studbook_name.json`（只补「空→有」、不覆盖已有真名；出口马 英文名 vs studbook 日文名 不一致只进命名环冲突报告） |
| 6 | `欧字馬名` | `""` | ✓ | ✓ | netkeiba 详情页英文名；缺失时由 studbook Honba 兜底（`_tmp/studbook_eu.json`），merge 只在为空时写入、不覆盖 netkeiba 值 |
| 7 | `香港馬名` | `""` | ✓ | ✓ |  |
| 8 | `自译馬名` | `""` | ✓ | ✓ |  |
| 9 | `母名` | `""` | ✓ | ✓ |  |
| 10 | `母父` | `""` | — | ✓ | merge_basic 由血统图 derive（pedigree.母[1][0].name） |
| 11 | `生年` | `""` | ✓ | ✓ |  |
| 12 | `馬名意味` | `""` | ✓ | ✓ |  |
| 13 | `登録状態` | `""` | ✓ | ✓ | JRA 登录状态（現役/抹消/…）；写入者 = status 任务 / 人工表 / netkeiba 详情（带空值与現役回退守卫，见 §3） |
| 14 | `抹消日` | `""` | ✓ | ✓ | 2026-10 新增：JRA 抹消日（YYYY-MM-DD）；写入者 = scripts/status 任务（NAR/抹消馬簿/近況履歴）与人工表，抓取管线不写 |
| 15 | `抹消_去向種別` | `""` | ✓ | ✓ | 2026-10 新增：抹消后去向，枚举 `地方競馬\|繁殖\|乗馬\|種馬\|死亡\|海外`；**只有确认去向才写入**（推定/猜测不落库），展示文案走 i18n。写入者 = status 任务（NAR 所属/抹消馬簿事由）+ **studbook 繁殖登録确认**（父馬別繁殖登録馬 kubun=1→種馬 / kubun=2→繁殖，是繁殖登録的权威证据；CI 出口 IP 被 studbook 拦时降级只留报告，本机经 scripts/studbook_sync.py 补跑） |
| 16 | `抹消_去向場所` | `""` | ✓ | ✓ | 2026-10 新增：去向场所 = NAR 所属場原文（兵庫/北海道/高知/大井/船橋/浦和/金沢/愛知/岩手…）或抹消馬簿行き先（園田等）；**不做映射，存哪个源就是哪个原文** |
| 17 | `性別` | `""` | ✓ | ✓ |  |
| 18 | `性別_当前` | `""` | ✓ | — | merge_races 3b 派生：官方 性別 是登录值，逐场记录才是当期事实；与官方一致时自动消失 |
| 19 | `毛色` | `""` | ✓ | ✓ |  |
| 20 | `馬齢` | `""` | — | ✓ |  |
| 21 | `生年月日` | `""` | ✓ | ✓ |  |
| 22 | `産地` | `""` | ✓ | ✓ |  |
| 23 | `馬主` | `""` | ✓ | ✓ |  |
| 24 | `調教師` | `""` | ✓ | ✓ |  |
| 25 | `生産牧場` | `""` | ✓ | ✓ |  |
| 26 | `通算成績` | `""` | ✓ | ✓ |  |
| 27 | `通算成績_逐场` | `{}` | ✓ | — | merge_races 3d 派生：全站通算战绩唯一展示源（含海外台账场） |
| 28 | `主勝鞍` | `[]` | ✓ | — | merge_races 3e 派生：主胜鞍展示精选（规则见下），数组元素 `{日付, レース名, 格, 場名}` |
| 29 | `獲得賞金 (中央)` | `""` | ✓ | ✓ |  |
| 30 | `獲得賞金 (地方)` | `""` | ✓ | ✓ |  |
| 31 | `総賞金` | `""` | ✓ | ✓ |  |
| 32 | `収得賞金` | `""` | — | ✓ | merge_races 由逐场 本賞金 统一计算（平地/障害/Jpn 三档） |
| 33 | `セリ取引価格` | `""` | ✓ | ✓ |  |
| 34 | `photo` | `""` | ✓ | ✓ | 图源 URL/路径；人工钉成数组时 [] = 确无图片 |
| 35 | `races_file` | `""` | ✓ | ✓ | 站点根相对路径 data/races/{id}.json |
| 36 | `pedigree_file` | `""` | ✓ | ✓ | 站点根相对路径 data/pedigree/{id}.json |
| 37 | `trainer_id` | `""` | ✓ | ✓ | netkeiba 调教师 id（详情页 `調教師` 单元格里 `/trainer/{id}/` 链接）。2026-11-13 起写入：**详情页给的 `調教師` 是显示名，长名字被截短**（大久保龍 / 中内田充 / 西田雄一），靠这个 id 才能取到全名（大久保龍志…）。只有抓过详情的马才可能有值，历史库为空的属正常 |

**`主勝鞍` 派生口径（2026-10-21 用户定稿）**：只认 `結果=1` 且带 `日付` 的胜场，按「命中最高一级」取，层级数字越小越优先：

1. **重赏**：`GI > JpnI > GII > JpnII > GIII > JpnIII`（障害 `JGI/JGII/JGIII` 分别与 `GI/GII/GIII` 同层）——最多 4 条，同级按日期近者优先；
2. 无重赏、有 **`OP`/`L`**（`L` 高于 `OP`）——只取这一类，最多 4 条，同级日期近者优先；
3. 无 OP/L、有**班赛**——只取最高班（`3勝クラス > 2勝クラス > 1勝クラス`）1 条；
4. 只剩**新馬/未勝利**——取最近 1 条；
5. `格` 为空（地方竞马 / 海外台账行）无级别信息 → **不进榜**（这些马即使有胜场也显示 `[]`）。

「最多 4 条」的常数 = `scripts/races/merge_races.py::MAJOR_MAX`，层级表 = 同文件 `MAJOR_TIER`；改规则先改这里。

抓取来源分工（详见 README「维护与排障」）：JBIS 建档（id / jbis_id / 馬名 / 母名 / 生年）→ netkeiba 详情（
登録状態 / 性別 / 毛色 / 馬主 / 調教師 / 通算成績 / 獲得賞金 …）→ studbook（馬名意味）→ 血统图（pedigree_file / 母父）
→ 竞赛管线（races_file / 収得賞金 / 性別_当前 / 通算成績_逐场 / 主勝鞍）。

---

## 2. races/{id}.json —— 每匹逐场成绩（数组）

落库列序 = `scripts/races/common.py::RACE_RECORD_ORDER`（写文件时统一重排，模板外未知键追加在末尾）：

1. `日付` · `発走` · `出走馬名` · `性` · `年齢`
6. `開催` · `場名` · `R` · `コース` · `レース名`
11. `格` · `条件` · `条件記号` · `開放` · `交流`
16. `限定` · `負磅` · `距離` · `芝ダ` · `馬場`
21. `天候` · `斤量` · `枠番` · `馬番` · `頭数`
26. `人気` · `単勝` · `結果` · `タイム` · `上り`
31. `末脚` · `着差` · `馬身` · `通過` · `ペース`
36. `馬体重` · `増減` · `賞金` · `本賞金` · `騎手`
41. `調教師` · `jockey_id` · `trainer_id` · `venue_type` · `race_id`
46. `photo` · `來源`

- **`着差` vs `馬身`（2026-12-08 定稿，两套口径并存、不可互推）**：
  - `着差` = **秒制**，源 db 马匹成绩页（`db.netkeiba.com/horse/result/`），相对 **1 着**，1 着取对 2 着的负差；
  - `馬身` = **馬身制原值**，源比赛结果页（`race/nar race/result.html`）着差列，相对 **前一名**，**1 着为空**；
    值域 `1/2` `3/4` `1` `1.1/4` `1.1/2` `1.3/4` `2.1/2` … / `ハナ` `アタマ` `クビ` / `大差` / `同着`。
  - 为什么两列都留：`クビ`/`アタマ`/`ハナ` 换不出精确马身，秒→马身的换算率又随场地/距离/马场状态变化
    （硬折 = 假精度）→ 展示只用原值，计算/老口径核对用秒值。页面 2026-12 起展示 `馬身`、`着差` 进
    `race-rows.js` 的 `OFF_COLS`（列定义与数据都留，恢复只需从该常量删掉一项）。
  - 回填：`scripts/races/repair_sp.py`（按 race_id 回源 SP 结果页，只补 `馬身` 键缺失的记录，幂等）。

- **条件記号组**（2026-12-08 新增，场次级 5 键）：`条件記号` / `開放` / `交流` / `限定` / `負磅` ——
  同一场比赛所有马共享的属性，与 `コース`/`格`/`頭数` 同级，**不是马级字段**。
  **值一律存 SP 页日文原值**，中文只在展示层翻译（`front/public/i18n.js` 的 `ENUM`=短名、`TIP`=释义，
  前端 `YJ.i18n.e/tip`），落库不做本地化 —— 与 `芝ダ`（存 `芝`/`ダ`）、`性別`（存 `牡`/`牝`/`セ`）同款。

  | 键 | 值域 | 含义 |
  |---|---|---|
  | `条件記号` | 已识别记号按页面顺序拼回的原样串（`(混)[指]馬齢`） | 对账/回放用；**UI 不展示**，chip 一律用下面 4 个枚举 |
  | `開放` | `混` / `国際` / `""` | 混合竞走＝外国产（持込）马可与内国产马同场；国际竞走＝再加外国调教马。**国際 ⊃ 混**（筛选「国际」同时命中「混合」） |
  | `交流` | `指` / `特指` / `""` | 指定竞走＝地方**骑手**可骑；特别指定＝地方**马**也可出走 |
  | `限定` | `牝` / `見習騎手` / `若手騎手` / `""` | 赛事限定。`牝` 是赛事条件，与马自身 `性` 无关（`牡・牝` = 两种性别均可，**不写** `牝`）。⚠ **见下条：`見習騎手` 与 `若手騎手` 同义** |
  | `負磅` | `馬齢` / `定量` / `別定` / `ハンデ` | 负重规则：马龄重量 / 定量 / 别定（赏金加算罚磅）/ 让磅（按表现单独配磅） |

  - 解析器单源 = `racelib.marks_from_racedata02`；写入点两处（缺一不可）：`sp_result.py::parse_page`（速览路径）
    与 `fetch_races.py::enrich_from_sp`（db 富化路径，含无 HTML 兜底分支置空）。
  - **⚠ `見習騎手` ≡ `若手騎手`（同一类赛事的两种写法，2026-12-08 双向核对定稿）**：netkeiba 的 `RaceData02`
    写 `見習騎手`，JRA 番組表/规则页写 `(若手騎手)` —— 同一场 2026-10-17 新潟6R（3歳以上1勝クラス 定量）
    两边分别写这两个词，即**同一限制**：骑手执照取得未满 7 年（2019 年起取消胜数限制），只排未胜利/1勝级。
    与骑手名旁 `▲△☆★` 的「见習減量」（未满 5 年 + 平地100胜以下）是**两个维度**，别混：这类赛事里
    很多骑手名字旁并没有减磅记号（已过 5 年或已过百胜，但仍在 7 年内）。
    因此前端筛选把两值归成一档（`MARK_ENUM.limit` 只列 `見習騎手`，`dimHit` 让该档同时命中两值，
    URL 白名单仍接受 `若手騎手`），避免出现两个同名「年轻骑手」档位。
  - **零额外请求**：与 `条件` 同一段 `RaceData02` 文本，只是多解析一遍；历史空值回填 = `python run_update.py --repair-marks`
    （`scripts/races/repair_sp.py`，按 `条件記号` 键是否存在判断是否已处理 → 只补缺失键，不覆盖）。
  - **结构性无值（不是漏抓）**：障害战的 `開放`/`交流` 页面本身不标（只有 `負磅`）；地方（NAR）页面整段不写这层
    （`サラ系３歳 C1 9頭`）；海外台账行无 SP 页。前端 chip 对空值**整项不出现**，并不计入统计分母。
  - 只识别已实测确认的记号：`(地)`、`(九州産馬)` 这类写法尚未纳入（宁缺不臆造），扩展先补 token 表，字段结构不变。

- **末脚**（2026-10-21 新增）：`金` / `银` / `铜` / `""` —— 该场全场「上がり3F（上り）」按不同用时**密集排名**
  （1/2/3 名；并列共用同一名次，如 1 着与 4 着同为 34.5 → 两匹都是铜），直接取 netkeiba 成绩页 `上り`
  单元格的 `rank_1/2/3` class（与 SP 结果页 `BgYellow/BgBlue02/BgOrange` 同义）。**只读已抓取页面上的
  class，不新增任何请求**；台账海外场无此信息 → 键缺省（前端 falsy 等同无 medal）。派生逻辑 = `scripts/races/fetch_races.py::AGARI_MEDALS`。
- **結果三态**（全站口径）：完赛 = 数字着顺；未完赛 = `中止` / `失格`（计出走）；未出走 = `取消` / `除外`（不计出走）。
  历史单字值（中/取/除/失）在写文件时由 `racelib.normalize_result` 归一为全称。
- **來源**：`netkeiba`（成绩页）| `台账`（海外 ledger 补录）| `人工`（比赛编辑表 add）。`通算成績` 字符串是 netkeiba 镜像，
  只用于 `check_data.py` 同口径对账；展示一律用 `basic.json` 的 `通算成績_逐场`（含台账场）。
- **速览**（2026-12-01 定稿，可选键，仅速览记录带）：`速览: "sp"` = 该条由 **SP 结果页**构建
  （`run_update.py --day` 的速览段 / `fetch_day.py::build_from_sp`），用于 db 马匹成绩页滞后 2~3 天时
  **当天可见**。`來源` 仍是 `netkeiba`（同一站点另一张页面），对账口径不变。

  **边界（这是本字段存在的全部意义，改前必读）**：
  | 维度 | 速览记录（`速览: "sp"`） | 正式记录 |
  |---|---|---|
  | 比赛记录列表（races.html / profile 内嵌） | **展示**，且可被列表筛选维度筛到（前端行内标「速览」徽章） | 展示 |
  | 収得賞金 / 通算成績_逐场 / 主勝鞍 / 性別_当前 | **不进**（`merge_races` 用 `common.for_calc` 过滤） | 进 |
  | 时间线 / 日期图 / 统计（timeline/datechart/stats） | **不进**（`artifacts.records_of(calc=True)` 过滤） | 进 |
  | 生命周期 | db 版本到达 → **整条删除**，换成 db 记录 | 长期，严格「只增不覆盖」 |

  - **替换而非补空**（用户 2026-12-01 改判，取代同日早间的「字段级填空」方案）：速览记录与 db 记录
    **不做字段级混合** —— 混出来的记录谁也说不清某个值来自哪张页面，而统计/时间线/日期图都基于逐场记录重算。
    db 版本一到，`merge_races.drop_preview` 按 `record_keys` 双键删掉速览记录、追加 db 记录（DB 拥有全部字段）。
    由此全库回到严格「只增不覆盖」，唯一例外就是这条「速览 → 正式」整条替换。
  - **速览期恒空的三列**：`通過` / `ペース` / `賞金`（`common.PREVIEW_EMPTY_FIELDS`）。结构性原因：地方（NAR）
    结果表无 `コーナー通過順` 列；障害战无ラップ表；`賞金` SP 只有本賞金阶梯、缺付加賞（实测重赏/OP 入着差
    0.6%~1.0%，全库 9 条）。它们在列表里留白 2~3 天，db 版本替换时自然带上。
  - **`コース` 只有 SP 页有**：距离后的 `右 外 C` / `左 A` / `直線 A`（`racelib.course_from_racedata01` 单源解析）。
    `直線` = 新潟芝1000m 的直線コース（没有左右之分，但同样带 A/B/C 段位）→ 写 `直線A`；
    2026-12-09 前旧正则只认 右/左，这批场次的 `コース` 被解析成空（不是结构性缺失）。
    db 成绩页该列恒空、db 比赛页也只有 `芝・右`（无 A/B/C/D 段位）→ **历史空值只能回源 SP 补**
    （`run_update.py --repair-course`）。netkeiba 2026-10 中改版把 `(左 A)` 的括号去掉，成绩页路径的旧正则
    因此失效（2026-11 中央记录整批为空），修复后生产路径与回填脚本共用同一解析器。
  - **障害战恒无 `コース`**：RaceData01 只有 `障2770m 芝`，SP 页本身没写方向/段位 —— 属结构性缺失，不是漏解析。
  - 确需改写某条**正式**记录的值 → 走人工编辑表 `races_edits.json` 的改（`mod`），不要放宽替换规则。
- **去重键**（增量抓取判重用，两条同时生效）：`race:{race_id}` 与 `horse:{馬名归一}|{日付}`，
  见 `scripts/races/common.py::record_keys`；无 race_id 的台账记录靠 馬名+日付（一匹马一天只跑一场）。
- **格** → 显示文案 / 徽章类 / 重赏判定的单一出处 = `config/grade-table.json`（口径说明见该文件 `about` 键；
  Python 端经 `scripts/core/grade.py` 消费，前端经构建注入 `window.YJ_GRADE`）。
- 文件按 `日付` 倒序（新赛在前）。

---

## 3. manual_overrides.json —— 人工钉住表（脚本只读，永不写）

用途：官方源（netkeiba / JBIS）滞后或缺失时，人工钉住展示/统计字段，例：海外去赛马的登录 性別 仍写「牡」
而逐场记录已是「セ」。契约：

```json
{ "130": { "性別_当前": "セ", "_note": "2026-05-31 起台账为セ", "_orig": { "性別_当前": "牡" } } }
```

- 键 = 马 id（字符串），值 = `{字段名: 值}`；生效位置：**两条管线**的合并收尾（`merge_basic.py` 重排后写回前、
  `merge_races.py` 全部派生之后）都套用 → 人工值优先级最高，不会被下一次数据更新覆盖。
- `_` 前缀键一律忽略、不参与套用：`_readme` / `_examples`（写法示范）、`_note`（钉住理由）、
  `_orig`（首次钉住时由编辑服务快照的官方抓取原值，只服务编辑态灰字对照）。
- 值为 `null` / `""` 跳过（不套空值）；数组照常生效 → `photo: []` 表示人工判定「确无图片」。
- 编辑台开放的可钉字段（§94 定稿 + 同日用户两次修正；2026-10 增抹消组）= 核心四字段（登録状態/馬主/調教師/性別）
  + 名号二字段（香港馬名/自译馬名）+ 赏金成绩五字段（通算成績/セリ取引価格/獲得賞金 (中央)/(地方)/総賞金）
  + 抹消组三字段（抹消日/抹消_去向種別/抹消_去向場所；種別枚举 `地方競馬|繁殖|乗馬|種馬|死亡|海外`，
  登録状態=抹消 或 为空（未登録/空值）时在编辑台展开）+ photo；★ kb_id 等技术键不开放（2026-10 用户定稿）；
  ★ 種別编辑台下拉 = `地方競馬|繁殖|乗馬|種馬|死亡`（新增 种马；2026-xx 死亡 加回人工下拉——此前移出=抹消馬簿斃死
  自动映射，现允许空状态马手工选；海外 仍预留不入下拉；展示枚举仍全量，现值不在下拉时 controlHTML 追加显示防误写）；
  ★ 抹消组 + 地方马的 調教師 为**双写入者**（2026-10 定稿）：`scripts/status` 任务直写 `data/basic.json`
  （唯一自动写入层；調教師 = NAR 馬详情页覆盖，仅限所属場=地方 的马；kb_id 为任务唯一写入层），
  本表为唯一人工写入层。`apply_overrides` 对抹消组**逐键合并**：条目里出现的键人工值覆盖（值为空 = 显式清空），
  条目里没有的键 → basic.json 已有值原样保留（任务值跨合并存活）；任务对人工钉的
  抹消日/種別/場所/調教師/kb_id 一律不碰（kb_id 人工钉仅限直接改 JSON 的场景，补查优先用人工值）。
  ★ 用户定稿：只有「确认去向」才写 種別/場所——推定/猜测一律不落库、
  不确定就只留抹消日（調查底稿 = tests/keibabook_masyoba_202610.csv）；抹消前的地方出走是交流战
  （JRA所属马出张），不构成移籍证据——移籍确认依据 = NAR 竞走馬一覧所属場（原文直存）或马页厩舎栏变为
  地方调教师或近況履歴移籍备注；人工表钉了 種別/場所 → 任务不碰该马去向（防乒乓），钉了抹消日 → 日期不碰；
  毛色（禁止修改）与档案性字段（馬名意味/生年/生年月日/産地/母名/生産牧場）、派生列（収得賞金/母父/馬齢/
  性別_当前/通算成績_逐场）与技术键（nk_id/jbis_id/kb_id 等）不开放手改。性別显示 牡/牝/骟，落库仍是原值 牡/牝/セ。
- ⚠ 本文件会随构建进 `dist/data/`（公网可读），别写私人笔记。

`timeline_manual.json` 同性质：`events[]` 为人工节点，`build_timeline.py` 重算永不覆盖本表，只参与排序。
人工节点可选携带**比赛样式字段**（§92）：`rank`（着顺）· `time`（タイム）· `agari`（上り）· `pop`（人気）·
`jockey` · `trainer` · `grade`（原始格，构建期经 grade-table 派生 `gbadge`/`glabel`）· `meta`（场次一行）·
`hero`（馬名）· `hero_cn`（副名）——全部字符串可选、空值不写；带任一字段即按比赛卡样式渲染，否则走素格式（📌）。

---

## 4. timeline.json —— 时间线事件产物

以下原文搬自 `scripts/timeline/build_timeline.py` 文件头（1-76 行）：

```text
时间线事件预计算：读 data/basic.json + data/races/*.json → data/timeline.json

规则（自 front/pages/timeline.html 旧 JS 引擎逐条移植，事件语义不变；2026-09-18 标签文案统一「首胜」措辞；2026-09-28 世代措辞终稿「XXXX年世代」——历「届 → 年产 → 年世代」两轮统一）：
  1.  级别首胜       —— OP/L/G3/G2/G1/JG3/JG2/JG1/Jpn1/Jpn2/Jpn3 每个级别的产驹史首胜，全局只出现一次
                        （2026-09 确认：级别首胜为全局口径，不再按马；标签「G2首胜」等）
  1b. 世代新马首胜 —— 每个年世代（=生年）最早的新马战一着，一代只此一条（标签「XXXX年世代新马首胜」）
  2.  重赏胜利       —— 所有重赏一着都记录；序数为产驹史全局口径（跨马按日期累计，2026-09 确认）：
                        「重赏首胜 / 重赏第N胜」+ 该级别「G2第N胜」（第1胜=级别首胜，不重复挂）+ 海外全局「海外重赏首胜 / 海外重赏第N胜」；
                        马内不再记同级别序数（G2首胜 等级别首胜仍按马）
  3.  世代重赏首胜   —— 每个年世代的产驹在 JRA 中央的首场重赏胜利，一代只此一条（标签「XXXX年世代重赏首胜」）
  4.  父子制覇       —— 产驹赢下コントレイル（飞机云）赢过的重赏（常量内置，
                        レース名去格级括号尾缀后精确匹配）
  5.  受赏           —— basic.json 受賞歴（预留字段，兼容对象/字符串）
一场比赛 = 一条事件（绝不按标签拆行），该场触发的所有里程碑以标签并列；节点类别取
最高优先级标签（sire > gen > first > graded > award）。

事件按日期升序输出；同日按発走升序（缺失视为最大），同日同発走按着順降序
（= 前端倒序展示后：最新在顶、同日发走晚者在顶、同场 1着 在上未完走殿后，同 races.html 模块 33）。
前端 front/pages/timeline.html 只做渲染，不再实时计算。

═══ data/timeline.json 字段模板（产物，前端只读；人工节点编辑 data/timeline_manual.json）═══
{
  "meta": {
    "generated_at": "产物生成时间(ISO)，仅标识新鲜度；内容无变化时连文件都不重写",
    "source":       "数据来源说明",
    "stats": {
      "events":      总事件数（含人工节点），
      "horses":      覆盖产驹数（不含人工节点——它们不挂马），
      "graded_wins": 重赏一着事件数，
      "sire_wins":   父子制覇事件数
    }
  },
  "events": [   // 按日期升序；同日按発走升序（缺失视为最大）→ 前端倒序后同日发走晚者在顶；
                // 同日同発走（同场两产驹均触发）按着順降序（1着显示在上）；受赏/人工节点按発走缺失处理（同日置顶）
    {
      "date":  "YYYY-MM-DD —— 排序与年份分组依据（缺失排最后）",
      "type":  "race（比赛胜利）| award（受赏）| manual（人工节点）",
      "node":  "轴上圆点颜色类别：sire红 / gen橙 / first青绿 / graded深蓝 / award金 / manual灰；"
               "自动事件 = 本事件最高优先级标签的类别（sire>gen>first>graded>award），manual 固定 manual",
      "horse": { "id": 产驹id（profile 跳转用）, "name": 馬名, "cn": 〈港译/自译〉 },
               // race/award 才有；manual 无此键
      "photo": "图源：比赛人工配图优先（data/races_manual.json，§4.5）→ race.photo（历史抓取值兼容，
                 抓取管线已不产生该字段）→ 回退马照片；manual 可自带；空串=浅灰占位。
                 路径口径 = 页相对 ../data/…（timeline.html 直读 src 不经 YJ_DATA，编辑台人工节点
                 照片同款约定）或外链 URL；仓库相对 data/…（basic.json 马照片形式）由
                 build_timeline 统一补 ../ 前缀（2026-10-01 修 /pages/data/… 404）",
      "tags":  [ { "cat": "标签类别色（同 node 取值）", "label": "徽章文字", "tip": "可选：悬停提示",
                   "crown": true —— 可选：首胜标签（label 以「首胜」结尾）前端在右上角画斜置小皇冠 } ],

      // ── type=race 专属 ──
      "race": {
        "name":   "赛事名（已剥掉「徽章代劳」的格级括号尾缀：テレビ東京杯青葉賞(GII) → テレビ東京杯青葉賞，
                   口径同 race-rows.js raceNameText —— 尾缀与 格 相等且该格有徽章才剥，否则 (1勝クラス) 等原样保留）",
        "grade":  "原始格（GII/JpnI/L/OP…，新马战为 新馬）",
        "glabel": "徽章显示字（G2/G3/L…，无徽章格为空）",
        "gbadge": "徽章 css 类（g1/g2/g3/listed/open；见 config/grade-table.json）",
        "meta":   "「東京11R · 芝2400m · 良」场地一行",
        "time":   "タイム（缺失=—）",
        "agari":  "上り（缺失=—）",
        "pop":    "人気（如 4番；缺失=—）",
        "num":    "馬番（如 7番；缺失=—，2026-12 §199）",
        "kg":     "斤量（如 56kg；缺失=—，2026-12 §199；此前寄生在 team 的騎手后缀里）",
        "bw":     "馬体重含增减（如 470kg(+2)；无增减=470kg；两者皆空=—；2026-12 §199）",
        "team":   "「騎手 武豊 ｜ 調教師 大久保龍志」单串（前端按 ｜ 拆为一人一行；缺失整行不渲染）"
      },

      // ── type=award 专属 ──
      "award": { "賞名": 奖项名, "cn": "可选中文名", "備考": "可选备注" },

      // ── type=manual 专属（来自 data/timeline_manual.json，重算永不覆盖，只参与排序）──
      "title":  "节点标题（必填）",
      "cn":     "可选：中文副题",
      "note":   "可选：一行补充说明",
      "link":   "可选：点击标题跳转的 URL",
      // §92 比赛样式可选字段（全部字符串、空值不写；带任一字段 → 按比赛卡样式渲染，gbadge/glabel 构建期派生）
      "rank":   "可选：着顺（「1」= 金 1着徽章 / 「2」「3」= 蓝 / 铜底；非数字如「中止」无底色）",
      "time":   "可选：タイム（如 2:23.0；KPI 条首格青绿加粗）",
      "agari":  "可选：上り",
      "pop":    "可选：人気（如 4番）",
      "jockey": "可选：騎手一行（如「武豊 · 57kg」，格式自由）",
      "trainer":"可选：調教師",
      "grade":  "可选：原始格（GI/GII/L/OP…，同 races 台账 格 值域；未知格不出徽章）",
      "meta":   "可选：场次一行（如「東京11R · 芝2400m · 良」）",
      "hero":   "可选：馬名（比赛卡头马行主名）",
      "hero_cn":"可选：馬名副名（〈港译/自译〉）",
      "tags":   "人工节点标签类别可自选六色（D9）：cat 取白名单 sire/gen/first/graded/award/manual"
                "（= node 同源取值，build_timeline.py MANUAL_CATS）→ 命中则原样透传，缺失/非法回退 manual；"
                "注意 node 仍固定 manual（轴上圆点为中性灰），六色只作用于标签",
      "manual": true
    }
  ]
}

用法:  python scripts/timeline/build_timeline.py
```

---

## 4.5 races_manual.json —— 比赛人工配图（人工表，2026-09-29 定稿 §82.9）

**定位**：`race.photo` 的唯一维护入口。用户定稿：比赛节点配图属**人工配置**（race_id → photo），
抓取管线**不产不写** race.photo；`build_timeline.py` 只读本表，**永不覆盖**（与 timeline_manual.json
同一哲学）。编辑台入口 = `edit-timeline.html` 工具栏「比赛配图」（选马 → 选场 → 上传，图压缩口径同
马照片 ≤1280px/≤100KB webp），提交链 = 草稿箱「提交到 GitHub」单原子 commit（图落
`data/photos/<race_id>-<n>.<ext>`，与本马图同一命名法）。

```jsonc
{
  "<race_id>": { "photo": "../data/photos/<race_id>-<n>.<ext>" }   // 值亦兼容纯字符串路径
}
```

- 键 = races 数据的 `race_id`（netkeiba 全局唯一）；**无 race_id 的台账场**（海外等，§82.22 起可配图）
  用虚拟键 `"<@马id>@<日付>"`（如 `"@130@2026-08-31"`；一马一天只跑一场，§3 去重键同口径，
  `@`/`-` 文件名安全，故图文件名 `<@马id>@<日付>-<n>.<ext>` 同法成立）。编辑台 STEP2 与
  `build_timeline.py` 用同一规则生成键；`build_timeline.py` 取图优先级：
  **本表 photo > race.photo（历史兼容）> 马照片**；编辑台删除条目 = 删键（节点回退马照片）。
- 无此文件 / 读取失败 = 无比赛人工配图，管线照常（告警不中断）。

---

## 5. stats.json —— 统计总览产物

以下原文搬自 `scripts/stats/build_stats.py` 文件头（17-51 行）：

```text
统计总览数据预计算：读 data/basic.json + data/races/*.json → data/stats.json

页面 front/pages/stats.html 只做渲染：fetch 本产物 → 选场地范围 + 年份切面 → 计数合并 → 各统计块。
产物按 场地类型（中央/地方/海外）× 统计切面（scopes）二维聚合：
  * "all"    全部记录
  * "yYYYY"  自然年切面（比赛日历年份，1月1日–12月31日）
  * "gYYYY"  生产年切面（产驹出生年份，即 生年）
前端把勾选场地在同一切面下的计数相加、比率重算 —— 任意 场地×年份 组合无需重新拉数据。

口径约定（与比赛记录页 races.html 完全一致，改动必须同步）：
  * 三态：完赛=数字着顺；未完赛=中止/失格（计出走）；
          未出走=取消/除外（不计出走）。比率分母=出走数（完赛+未完赛，同 races.html 模块 34）。
  * 距离四档：短距离≤1400 / 英里 1401-1800 / 中距离 1801-2400 / 长距离>2400（同 distBucket）。
  * 人气：逐一 1-18人気（同 races.html ninkiBucket）。
  * 回り：コース 前缀 右/左（其余不入桶）。
  * 性别：当前性别（性別_当前 优先，回退官方 性別 登录值）归一 セ→セン（同前端 YJ.util.sexOf）。
  * 比赛级别细分：新马 / 未胜利 / 一胜级~三胜级(1-3勝クラス) / OP / L / Jpn1-3 / G1-3 / JG1-3 / 其他
    （桶键即中文标签，展示序见 stats.html TAB_ORDER.grade；下钻同 races.html gradeMatches）。
  * 重赏：GI/GII/GIII/JGI/JGII/JGIII/JpnI/JpnII/JpnIII（同 races.html「重赏」筛选 / timeline GRADED 口径；
    2026-10 起障害重赏 JGI~JGIII 计入，L/OP 仍不计）。
  * 过滤视图（2026-12-22 增补，stats.html 顶部工具条）：每个切面在顶层（无过滤全量）之外带 filters 五个视图，
    各自与顶层同构（base / dims / curve / trophies）：
      m = 牡含セン（骟马并入牡；sex ∈ {牡, セン}） · f = 牝（sex = 牝） ·
      graded = 仅重赏（格 ∈ TROPHY_GRADES，即 G1-3 / JG1-3 / Jpn1-3） ·
      m_graded / f_graded = 性别 × 重赏交集（无记录时也输出空块，前端无需判缺键；m + f = 全量，
      m_graded + f_graded = graded）。
  * 增补四维（2026-09，页签序：体重·牡/体重·牝在性别后，生产牧场/马主在调教师后）：
    体重 = 该场比赛登记的 馬体重（记录级当日值；按性别拆 weight_m=牡含セン / weight_f=牝 两维；
    400-550 每 10kg 一档 + <400 / >550，550 归 540-550，空体重/空性别不入桶，前端按档位升序展示）；
    生产牧场 / 马主 = basic.json 生産牧場/馬主 现值（马属性，空值不入桶，按出赛数降序）。
    四者 races.html 无对应筛选键 → 矩阵行不下钻。

═══════ data/stats.json 字段模板（产物，前端只读）═══════
{
  "meta": {
    "generated_at": "...",            # 仅标识新鲜度；内容无变化时不重写
    "source": "basic.json + races/*.json",
    "stats": {                        # 全库（三场地合计）
      "runs": 记录总数, "finished": 完赛数, "dnf": 未完赛数, "exc": 未出走数,
      "horses": 出走过的产驹数, "wins": 一着数,
      "trophy_wins": 重赏一着数, "prize_total": 赏金合计(円),
      "first_date": "YYYY-MM-DD", "last_date": "YYYY-MM-DD"
    }
  },
  "by_venue": {                       # 键=venue_type：中央/地方/海外
    "中央": {
      "scopes": {                     # 键="all" / "yYYYY"(自然年) / "gYYYY"(生产年)
        "all": {
          "base": { "n": 记录数, "dnf": 未完赛, "exc": 未出走, "w": 一着, "p2": 二着, "p3": 三着,
                    "pr": 赏金合计(円) },
          "dims": {                    # 每维 = [{k, n, dnf, exc, w, p2, p3}]，按 n 降序（weight_m/f 前端按档位升序重排）
            "surf": [...], "dist": [...], "cond": [...], "turn": [...], "grade": [...],
            "ninki": [...], "sex": [...], "track": [...], "trainer": [...], "jockey": [...],
            "mps": [...],              # 母父（血统图 母の父 格；basic.json 母父字段）
            "weight_m": [...], "weight_f": [...],   # 当日 馬体重 档（<400 / 400-410…540-550 / >550）；牡含セン / 牝（stats.html 体重页签 = 两维前端合并，§212）
            "breeder": [...], "owner": [...]   # 生产牧场 / 马主（basic.json 现值）
          },
          "curve": [ { "gen": "2023", "a": 月龄, "n":..,"dnf":..,"exc":..,"w":..,"p2":..,"p3":.. } ],
          "trophies": [ { "d","id","h","r","g","v","R","jk","tr" } ],   # 重赏一着明细，按日期升序
          "filters": {                # 过滤视图（2026-12-22）：键 = m / f / graded / m_graded / f_graded
            "m":       { "base": {…}, "dims": {…}, "curve": […], "trophies": […] },   # 与顶层同构
            "f": {…}, "graded": {…}, "m_graded": {…}, "f_graded": {…}
          }
        },
        "y2025": { ... }, "y2026": { ... }, "g2023": { ... }, "g2024": { ... }
      }
    }
  }
}

接入：run_update.py 各数据策略末尾自动重算；内容签名比对，无变化跳过写入（同 datechart/timeline）。
用法:  python scripts/stats/build_stats.py
```

---

## 6. datechart.json —— 日期图产物

以下原文搬自 `scripts/datechart/build_datechart.py` 文件头（20-55 行）：

```text
日期图数据预计算：读 data/basic.json + data/races/*.json → data/datechart.json

页面 front/pages/datechart.html 只做渲染：fetch 本产物 → RUNS → 天/周/月/年 日历聚合
（2026-09-14 布局样式定稿，按 docs/DESIGN.md §32.6 接入真实数据）。
产物 runs[] 与页面字段完全同构（布局稿 RUNS 契约），本脚本只做
「字段抽取 + 类型归一 + 排序」，不做任何聚合口径计算——进板数 6 段、🏆 计数、
赏金合计等全部由前端在 runs[] 上聚合，保证单一事实源（data/races）与页面零换算。

═══ data/datechart.json 字段模板（产物，前端只读）═══
{
  "meta": {
    "generated_at": "产物生成时间(ISO)，仅标识新鲜度；内容无变化时连文件都不重写",
    "source":       "数据来源说明",
    "stats": {
      "runs":        逐场记录总数（含未出走行；前端 KPI「出走」按三态口径剔除 取消/除外）,
      "horses":      出走过的产驹数,
      "wins":        一着数（全部口径）,
      "trophy_wins": 重赏一着数（GI/GII/GIII/JpnI-3，同 races.html 重赏口径 = 🏆 计数）,
      "prize_total": 赏金合计（円，各条 pr 相加）,
      "first_date":  最早出走日（YYYY-MM-DD，无记录为空串）,
      "last_date":   最晚出走日（同上）
    }
  },
  "runs": [   // 按 日付 → 马id → R 升序（同日同马按 R）
    {
      "d":    "YYYY-MM-DD —— 日付",
      "id":   产驹id（profile.html?horse=id 跳转用）,
      "h":    馬名（日文名，显示用；空则回退 出走馬名/欧字馬名）,
      "hc":   中文名（香港馬名 → 自译馬名，明细「切换马名」用；两者皆无=空串，前端回退 h）,
      "sx":   当场比赛 性（牡/牝/セ/''，明细 性齢 列用）,
      "ya":   当场比赛 年齢（int/str 原样，'' 缺失）,
      "rid":  netkeiba 赛事 id（race_id 原样，'' = 台账等无 id 记录；明细赛事名 → race.netkeiba.com SP 比赛页 race/result.html?race_id={rid} 新标签页跳转用，§80）,
      "r":    レース名（含格级尾缀，如 札幌2歳S(GIII)）,
      "g":    格（GI/GII/GIII/L/OP/JpnI-3/新馬/未勝利/N勝クラス/''，空串=无徽章）,
      "v":    場名,
      "R":    R 番号（int/str 原样，海外部分为 str；缺失=空串）,
      "hs":   発走（"HH:MM"/''，明细同日発走排序用）,
      "dist": 距離（m，int；缺失=空串）,
      "s":    芝ダ（芝/ダ/障/AW；「障害」记法一律归一为 障）,
      "p":    着顺（int 1-18；未完走=原样字符串 中止/取消/除外/失格）,
      "pr":   赏金（円，int；該马该场 賞金 空/非数=0）,
      "vt":   venue_type（中央/地方/海外 —— 前端 JRA/NAR/海外 场地范围筛选用）,
      "bk":   馬場状态（良/稍重/重/不良/''，明细表用）,
      "tn":   天候（曇/晴/…/''；mb 卡片赛事行用，§165 mb 全字段）,
      "wk":   枠番（int/str 原样，'' 缺失；明细表列用，§159）,
      "ub":   馬番（int/str 原样，'' 缺失；明细表列用，§159）,
      "ki":   斤量（int/str 原样，海外可为 "120lb"；'' 缺失）,
      "nk":   人気（int/''，明细表人气徽章用）,
      "tm":   タイム（字符串，'' 缺失）,
      "ts":   頭数（int/''；mb 番号行 出赛数，§165）,
      "cs":   着差（"0.0"/クビ 等/''；mb 时间行，§165）,
      "od":   単勝オッズ（num/str/''；mb 体重行 赔率，§165）,
      "ag":   上り/後3F（字符串，'' 缺失；明细 后3F 列用，金银铜徽章化 §100/§101）,
      "ms":   末脚（金/银/铜/''——仅作 后3F 值徽章配色判断，不单独成列；台账海外缺键=空串）,
      "bw":   馬体重（int/''）,
      "dz":   増減（"+2" 等/''）,
      "jk":   騎手,
      "tr":   調教師
    }
  ]
}

接入：run_update.py 各数据策略（basic/races/horse/races-force/ledger/ci）末尾自动重算；
内容签名比对，无变化跳过写入（避免 --ci 每轮空 diff 提交，同 build_timeline.py 约定）。

用法:  python scripts/datechart/build_datechart.py
```

---

## 7. pedigree/{id}.json —— 血统图

`scripts/basic/fetch_pedigree.py` 抓 JBIS 血统页 → `data/pedigree/{id}.json`，`basic.json` 里以
`pedigree_file` 引用。`pedigree.母[1][0].name` = 母父（`merge_basic.damsire_of` 每次合并全量重 derive，
口径同 `front/public/pedigree.js` 的母线取格逻辑）。

## 8. races-bundle.json —— 全库比赛压缩包（构建期派生，源 data/ 不落盘）

**2026-09-28 立项（路 B，D11 替换式；决策与处置记录 = docs/DESIGN.md §72）**：`data/races/*.json` 276 个逐马文件
（minified 353KB，站点上为 276 次请求）在 **vite 构建期** 打成单文件
`dist/data/races-bundle.json`（149.6KB → gzip ≈44KB）。**D11 替换式**：打包成功则 dist
不再拷贝 `data/races/*.json`；打包失败告警并退回拷贝（叠加形态兜底）。`data/` 仓库永远
不持有本产物；`run_update.py` 与编辑台保存管线不经过它——**每轮数据更新后重新 `npm run build` 即得新 bundle**。

### 格式 v4（2026-12-08：马级新增 `馬身`，24 → 25；v3 同日场次级 +`条件記号` 组 5 键 17→22；v2 = 2026-10-21 马级 +`末脚` 23→24；编解码单一出处 = `front/public/race-bundle.js`，`YJ.raceBundle.pack/decode`）

```json
{ "v": 4, "dict": ["字符串字典…"], "xk": ["模板外键…"], "races": ["[场次行]…"], "by": { "264": ["[马264出场行]…"] } }
```

- **`by` 键 = 文件名主干 = 马 id**（`data/races/{id}.json` → `"264"`；basic.json 的
  `races_file` 带 `data/` 前缀，页面侧取 `split("/").pop()` 归一）。未出道马的空文件 → 空数组，保留键。
- **场次行**：22 个场次级字段按固定顺序（日付,発走,開催,場名,R,コース,レース名,格,条件,条件記号,開放,交流,限定,負磅,距離,芝ダ,馬場,天候,頭数,race_id,venue_type,來源），
  距離/頭数/race_id 存原始值，其余字符串走 `dict` 下标。`条件記号` 组是低基数枚举（開放 2 值 / 負磅 4 值），进字典收益最大。
- **出场行** = `[场次下标, 马级字段…]`：马级 25 字段（出走馬名,性,年齢,斤量,枠番,馬番,人気,単勝,結果,タイム,上り,末脚,着差,馬身,通過,ペース,馬体重,増減,賞金,本賞金,騎手,調教師,jockey_id,trainer_id,photo）
  同序编码；`null` = 源里该键缺席（decode 还原为省略，不产出 `null` 值键）。
- **台账记录**（同马同日多赛事，如 `130.json` 8 条）不与出场行合并：以伪分组键
  `"\u0001{马id}\u0001{日付}"` 独立成组；其中 `race_id:""`（键在但空串）按原值保真，`race_id` 缺失/`null` 才省略。
- **未知键**（当前仅 `130.json` 的 `Rt`，值可为 `null`）：记入 `xk`，行尾以 `[xk下标, 值, …]` 对追加，decode 按键还原。
- **确定性**：马 id 数值序、dict 按首见序、无时间戳 → **同输入字节级稳定 → ETag 稳定 → SWR 304 生效**。
- **版本联动（审计 2.4）**：格式/字段升级时**三处同步**——① 数据 `v` 字段（+ 实际数据重打，人工核对）；
  ② `race-bundle.js` 的解码逻辑、③ `yj-cache.js` 缓存桶名 `<site>.data-vN`（§105 站点前缀；桶升级令全部旧缓存条目整体作废）
  都编进 JS 内容 → 构建期内容哈希戳（`vite.config.js` 的 auto-version 插件）会随内容变化自动换 URL，
  **②③ 已自动化、无需手工 bump**。仍须人工核对的是 ①，漏 ① 会出现「新 JS 读旧 bundle 或旧缓存」的错读。
  - **v2 → v3 的教训（2026-12-08）**：场次行宽从 17 变 22，新解码器若读到旧 v2 包，会把行尾 `xk` 对错位
    （静默错字段，最难查）。因此在 `decode` 里加了**版本守卫**（`b.v !== VER` 直接抛错），
    同时**缓存桶必须同轮 +1**（`data-v3` → `data-v4`）—— 只管前者会让首访命中旧缓存直接抛错，只管后者
    在 `caches` 不可用的降级直连路径上仍可能读到未刷新的边缘副本。两者是互补的两道闸，都要做。
  - **v3 → v4（2026-12-08）**：马级行宽 24 → 25（插 `馬身` 于 `着差` 之后），同一套两道闸照做：
    `data-v4` → `data-v5` 缓存桶 + decode 版本守卫。**注意 RK 未变**（馬身是马级），所以场次行无感。
- 打包器 `front/scripts/build-races-bundle.mjs` 自带 **round-trip 断言**
  （`decode(pack(src))` 逐字段与源全等，`null ≡ 缺席`），不等即 `exit 1` 拒绝构建。

### 消费端

- **比赛记录页（races.html）**：内嵌单马 `renderHorse` → `YJ.cache.fetch("bundle")` →
  `decode(b)[马id]`；独立模式 `initLibrary` → basic 马表 × `by[races_file 主干]` 组装 `LIB`。
  两处均保留逐马 `fetch('races/{id}.json')` 回退（源树模式/旧 dist 兜底）。
- **12h 缓存**：统一走 `front/public/yj-cache.js`（`YJ.cache`，桶 `yunji.data-v5`——§105 站点前缀；新鲜期 10min
  0 请求，软过期秒开 + SWR 后台 `If-None-Match/If-Modified-Since` 校验，304 续期 / 200 更新+onUpdate，
  硬过期同步取、失败回退旧缓存；`caches` 不可用降级直连）。同控制器还管理 basic/stats/datechart/timeline/pedigree。

## 8.5 entries-lastrun.json —— 前走索引（构建期派生，源 data/ 不落盘）

**2026-12-05 定稿**：出走马表（`pages/entries.html`）内嵌 racing-calendar 组件后，组件「前走」列的
赛名 / 着顺 / **人气** / 结果页链接**一律由本站数据注入**，不再依赖对方向 JBIS 马页另抓的
`recent-pop.json`（那份缓存按种马圈定、无 CI 定时，易停更）。注入通道 = 组件宿主钩子
`host.last(row)`（契约见 racing-calendar `docs/DESIGN.md` §10「宿主联动」）。

- **生成**：`front/scripts/build-entries-lastrun.mjs`，由 `front/vite.config.js` 的 `copy-data` 插件在
  构建收尾调用 → `dist/data/entries-lastrun.json`。**只进 dist**（与 races-bundle 同款：`data/` 仓库不落盘）。
  失败 fail-soft：产物缺失 → 页面 `host.last` 拿不到索引 → 组件回落自带的 `lastRace/lastRank/lastPop`。
- **格式**（`schema = yj.entries-lastrun/v1`）：

```json
{ "_meta": { "schema": "yj.entries-lastrun/v1", "generated": "…Z", "dim": ["日付","場名","R","レース名","結果","人気","url","タイム","着差"], "keep": 3 },
  "horses": { "0001394871": [ ["2026-11-15","東京",1,"2歳未勝利",2,3,"https://race.netkeiba.com/race/result.html?race_id=202605050401","1:26.5","0.2" ] ] } }
```

- **键 = `basic.json` 的 `jbis_id`**（组件行里给的就是 JBIS 马 id）；值 = 该马**最近 3 走**（日付倒序）。
  元组定长（键名会撑体积）：`日付 / 場名 / R(int) / レース名 / 結果(int|中止·取消·除外·失格) / 人気(int|"") / url / タイム / 着差`。
- **url**：`venue_type=地方` → `nar.netkeiba.com/race/result.html?race_id=`，其余 → `race.netkeiba.com/...`（按 `race_id`）。
- **取前走的规则在页面侧**（`pages/entries.html::lastOf`）：① 只取**日付 < 出走日**（同周末两日出走，
  第二天的前走不能吃第一天已跑成绩）；② 优先按 JBIS `raceKey`（`20261115/105/01`）拆出的 (日期, R)
  精确对齐，对不上退化为「出走日之前最近一场」；③ 未命中返回 `null`，组件逐字段回落。
- **出赛间隔（2026-12-05 定稿）**：**独立一列「间隔」，位置在「前走」之前**（tier1/tier2 都有），
  由本页计算并注入（组件只排版；未注入的宿主该列显示极淡的「—」）。口径 = 竞马惯用说法：
  `出走日 − 前走日` 的**天数** → 不足 7 天记「连闘」；否则 `中{round(天数/7)}周`（7/8 天 → 中1周，14/15 天 → 中2周，
  跨周会自然进位）。取不到前走（新馬 / 未命中）→ 该列显示「—」。
  列宽：tier1 间隔 6.5% / 前走 18%，tier2 间隔 6.5% / 前走 17%（前走从 13% 扩宽、比赛与骑手让位）。
- **速览记录（`速览: "sp"`）照常进索引**：着顺与人气都是已完赛的定值，与正式记录同值，无需区别对待。
- 体积参考：277 匹 / 189 匹有记录 → 64KB（kzn 1221 匹 / 927 匹 → 360KB），走 `YJ.cache.fetch("lastrun")`（TTL 12h）。

## 9. races_edits.json —— 比赛记录人工编辑表（§104 批量表格）

**写入者唯一 = 编辑台**（批量表格页 `edit-table.html` 草稿提交，GitHub API 原子 commit）；抓取管线**永不写它**。
作用 = 让「比赛记录」支持人工 增/删/改：`merge_races.py` 每轮 **fetch 合并后、派生前** 重新套用（`apply_race_edits`，
纯函数）——del/mod **不烙死在 `races/{id}.json` 里**（下轮重抓原样回来，靠每轮重套用压制），套用在派生前 →
収得賞金 / 通算成績_逐场 / 主勝鞍 / 性別_当前 全部按编辑后履历计算。

```json
{
  "del": [ { "id": 33, "race_id": "202608040607", "日付": "2026-10-17", "馬名": "ココロヅヨサ" } ],
  "mod": [ { "id": 33, "race_id": "202608040607", "日付": "2026-10-17", "馬名": "ココロヅヨサ",
             "set": { "人気": 2, "タイム": null } } ],
  "add": [ { "id": 33, "日付": "2026-10-24", "出走馬名": "ココロヅヨサ", "場名": "京都", "R": 5,
             "レース名": "2歳新馬", "結果": 1, "來源": "人工", "…": "（记录字段同 races/{id}.json 契约）" } ]
}
```

- **`id`**：马 id（路由键，指向 `data/races/{id}.json`；add 落库时剥掉——逐马记录本身不带 id）。
- **匹配键 = `common.record_keys` 对称双键**（`race:{race_id}` / `horse:{name_key}|{日付}`）：del/mod 命中
  组内**全部**记录（台账同马同日多场同组一起删/一起改）；`race_id` 缺失（台账）走 馬名+日付
  （条目 馬名 由 `merge_races.entry_match_keys` 归一映射到记录字段 出走馬名——2026-10-26 双仓同改，
  此前条目只带 馬名 而实现读 出走馬名、键集为空，台账行 del/mod 静默无效）。
- **`mod.set`**：字段 → 新值；**值 `null` = 删键**（恢复未抓取状态）。场次级字段改动会落到组内所有记录。
- **`add`**：整条记录（字段同 §2 记录契约）；按双键去重（与文件已有/本表 add 重复即跳过）；缺省补
  `來源:"人工"`、`本賞金:0`；落库时同样过 结果/格/芝ダ 归一 + `order_record` 重排 + 日期排序。
- **前端草稿段**：编辑台草稿箱 `d.rc`（形状同本表三段），提交时叠加远端（同组键草稿覆盖远端、del 连带清 mod、
  重建行自动撤 del、add 双键去重），合并逻辑单源 = `front/public/editor.js::mergeRaceEdits`。

## 10. video-map.json + video_manual.json + video-sources.json —— 视频回放（§185）

比赛记录「回放」列的数据链。**契约三件套**：配置（人工维护）→ 自动产物（脚本生成）→ 人工覆写（脚本只读，人工值永远优先）。

### 10.1 config/video-sources.json（配置，人工维护；换 UP 主只改这里）

```json
{
  "mid": 3493136521235298,            "space_url": "https://space.bilibili.com/…",
  "fetch": { "seasons_list_page_size": 10, "archives_page_size": 30, "domain_sleep": 1.5 },
  "search": { "keyword": "" },        // 全量投稿通道：留空 = 自动取 UP 昵称（card 接口）
  "match": {
    "date_full":  "(?P<y>20\\d{2})[./\\-](?P<m>\\d{1,2})[./\\-](?P<d>\\d{1,2})",   // 2025-11-09 / 2025/9/28
    "date_ymd_ja": "(?P<y>20\\d{2})年(?P<m>\\d{1,2})月(?P<d>\\d{1,2})日",           // 2026年04月17日
    "date_md_ja":  "(?P<m>\\d{1,2})月(?P<d>\\d{1,2})日?",                          // 10月26日（年份=视频 pubdate）
    "venue":      "(?P<v>東京|中山|…|东京|小仓|…)",                                 // 日文+简体双形
    "venue_alias": { "东京": "東京", "小仓": "小倉", "福岛": "福島", "函馆": "函館", … },
    "race_no":    "(?P<r>\\d{1,2})\\s*[Rr]"                                         // 5R / 3r
  },
  "subtitle_hint": { "yes": ["字幕","中字","熟肉","双语","CC"], "no": ["生肉","无字幕","字幕なし"] }
}
```

- `mid` 为空 = 功能关闭态（脚本显式退出）。**子项目站（kzn 等）各自维护本文件**（品牌保留清单项，不随模板同步）。
- 字幕**二态**（用户定稿 2026-11）：`subtitle_hint.yes` 命中标题 → `true`，否则 `false`；画面内嵌硬字幕 B 站 API 判不了（`x/player/v2` 只暴露 CC 软字幕）→ **以人工表为准**。

### 10.2 data/video-map.json（自动产物；`run_update.py --video` → scripts/video/ 两步生成）

```json
{
  "_meta": { "schema": "video-map/v2", "updated": "…", "mid": …, "auto": 111, "manual": 0,
             "unmatched": 86, "multi_p": 4, "suspect": 0, "match_how": { "精确": 111 } },
  "videos": {
    "race:202501010405": [
      { "source": "bilibili", "bvid": "BV…", "url": "https://www.bilibili.com/video/BV…/",
        "title": "2025/8/3 札幌5R 2歳新馬 …", "video_title": "", "page": 1,
        "subtitle": false, "match": "auto" }
    ]
  }
}
```

- **v2（§186）= 每场一个源数组**（`videos[key]: [source, …]`），支持一场多个视频源。自动产物恒 1 源；人工表可给多源。前端 `normList()` 同时兼容 v1 的单对象（升级过渡/旧缓存）。

- **键 = 比赛键**（与 `scripts/races/racelib.py::race_key` 同构，改键两处同步）：有 `race_id` → `race:<race_id>`；无（海外台账场）→ `slot:<日付>|<場名>|<R>`。同场多驹共享一键 → 全部产驹行同列显示同一视频。
- **匹配在构建期做，前端只查表**（正则不进浏览器）：标题三信号（日期+场地+R）→ `(日付,場名,R)` 查比赛索引；不齐（追切/展示/直播回放）或同键冲突 → 不落库，进 `data/video_report.md` 待人工。
- **无年份标题（「11月8日」）的年份口径**：按视频 `pubdate` 推断（含 ±1 年跨年校正），**推断年查不到就判未收录，绝不跨年硬配**。反例（2026-11 实测踩坑）：`11月8日 京都3R ゴールデンプロミス`（2026-11-08，当日中央赛未入库）曾被"同月日唯一"抢到 **2025-11-08 京都3R**；现在只在报告里点名「跨年候选」供人工确认。
- **马名校验**：标题含片假名马名而该场出走马无此马 → 判疑似错配，不落库并写报告（`suspect` 计数）。宁可不落库，不可挂错场。
- **多 P 视频按分 P 拆场**：整条标题匹配不到时，逐 P 用分 P 标题（`pages[].part`）匹配，命中记 `page=N`（例：`2025/8/24-8/25 比赛合集` 3 段 → 中京3R / 札幌5R / 新潟6R 各一场）。分 P 详情由 `fetch_video.py` 写进 `_tmp/video/videos.json` 的 `pages`，`build_video_map.py` 保持纯离线。
- 抓取通道：**主通道 = 站内搜索按 UP 昵称**（`search_type=video&keyword=<昵称>&order=pubdate`，返回条目 `author` 恒为本 UP 主 → 等价全量投稿列表；2026-11 实测 192 条 / 10 页）；**兜底 = 合集/系列接口**（`seasons_series_list`/`seasons_archives_list`/`x/series/archives`，清单 page_size 上限 10，但只覆盖被收录的部分 —— 实测仅 29/192，**不能当全量用**）。`x/space/wbi/arc/search` 对服务器 IP 一律风控（-352 / 412）。兜底：`fetch_video.py --from-file 手工导出.json`。
- **风控识别（关键）**：B 站对机房/海外 IP 常返回 **HTTP 200 + `code:0`，但 `data` 里只有 `v_voucher` 验证票、没有 `result`**。`common.guard_risk()` 专门识别这种「假成功」并抛 `RiskControl` —— 否则会被当成“该 UP 主没有投稿”，把映射洗成空。
- **清单 `data/video_raw.json` 入库**（`data/_tmp/` 被 gitignore，Actions 读不到）：CI 抓不到时用这份基线照样能重算映射（新入库的比赛能挂上旧视频）。`copy-data` 显式跳过它 → 不进 dist。
- **累积合并（默认）**：抓取结果与已有清单按 `bvid` 并集，**只增不减**；`--replace` 才覆盖。抓不全（如只有合集通道可用，29/192）绝不会把已有 111 场映射清空。
- `page` = 多 P 视频分 P 号（默认 1）；`video_title` = 分 P 命中时保留整条视频标题（前端 tooltip 用 `title`，即该场的分 P 标题）。
- 每次 `build_video_map.py` 另出人看清单 `data/_tmp/video/videos.md`（全量视频名 + URL + 匹配结果，`_tmp` 不进库不进 dist）。

#### 10.2.1 日频方案（GitHub 定时 + 本机兜底，二者互补）

| 方式 | 触发 | 能力 | 说明 |
|---|---|---|---|
| `.github/workflows/video-task.yml` | `update-data` 成功后自动串联（每天 1 次）；亦可手动 dispatch | **尽力而为** | `--via both --best-effort`：机房 IP 被风控时只打 `::warning::` 注解、沿用旧清单、无变化不提交 → 站点零噪音 |
| `scripts/video/local_refresh.py` | Windows 任务计划程序 / 手动 | **全量可靠**（家宽 IP） | 抓取 → 重算 → `git commit/push` → CI 的 deploy 自动构建上线 |

- 想提高 Actions 成功率：在仓库 Secrets 配 **`BILI_COOKIE`**（浏览器 Cookie 串，含 `SESSDATA`），脚本会自动带 Cookie 请求；不配则匿名请求（本机匿名可用，机房 IP 多半不行）。
- 无论哪条链路，`data/video_manual.json` 的**人工值永远优先**，CI 不写它。

### 10.3 data/video_manual.json（人工覆写表；写入者唯一 = 人，脚本永不写）

```json
{
 "_readme": "…",
 "race:202604030411": {
  "sources": [
   { "url": "https://www.bilibili.com/video/BV1xx411c7mD/", "title": "带字幕版", "page": 1, "subtitle": true },
   { "url": "https://www.bilibili.com/video/BV1yy411c7mE/", "title": "另一机位", "page": 1, "subtitle": false }
  ]
 }
}
```

- **多源三种写法**：`{"sources":[…]}`（推荐）/ 单个 `{"url":…}`（v1 兼容）/ 直接数组 `[…]`。每个源字段：`url`（必填，任意 http(s)；B 站链接自动解析 BV 号走站内 iframe，其他链接＝`other` 源；**可带 `?t=秒`/`?start=` 时间轴与 `?p=2` 分 P，前端解析后透传给播放器**）、`title`、`page`（默认 1）、`start`（起播秒数，缺省从 url 的 t 解析）、`subtitle`（true=「字」角标）。**链接写法随意**：站点链接 / 分享链接（`share_source`、`vd_source` 等参数忽略）/ `av` 号 / `?p=2` 分 P 都识别；只有 `b23.tv` 短链例外（离线展不开，按外链处理）。
- 外层开关：`append:true` = 把人工源**追加**到自动源之后（默认 `replace`：人工列表就是该场最终源列表）；`{"sources":[],"clear":true}` = 清空该场自动视频。`_` 前缀键忽略。
- 人工值**永远优先**（`build_video_map.py` 落盘时合并 + `yj-video.js::load` 前端再合并，双保险）；⚠ 本表随构建进 `dist/data/`（公网可读），别写私人内容。
- 改完重算：`python scripts/video/build_video_map.py` + `npm run build`。**正式配置入口 = 编辑台「比赛记录批量编辑」**（见 10.4 末）。

### 10.4 前端消费（只读）

`front/public/yj-video.js`（`YJ.video`，注册进 `yj-cache.js` 的 `videoMap`/`videoManual`，12h 统一缓存）：

- `load()` 两层合并 → `MAP[key] = [source,…]`，优先级 **data/video_manual.json > data/video-map.json**（人工默认 replace，`append:true` 追加，`clear:true` 清空）。
  模块**只读不写**：§187 之前曾有 localStorage 本机表，因它会盖掉编辑台提交的全站值已移除。
- `cellHTML(r)` → 回放列只出**图标**（用户定稿 §186.1）：小电视按钮（无文字）、多源右下角数字角标、字幕右上**小胶囊「字」**（§187.1 定稿：16×12 圆角矩形、9px/400 字重，不再是 14px 圆形大角标；角标字小，标题 tooltip 追加「· 带字幕」补足可读性）；无视频 / 数据未就绪 / 模块缺席一律返回 `""`（空态干净）。
- 点击主按钮：单源 B 站 → 16:9 浮层（`player.bilibili.com/player.html`，点击才注入 src、关闭即清空）；单源 `other` → 新标签页直开；**多源 → 浮层顶部源切换条**（`other` 源在浮层内显示外链卡片）。浮层底部「配置视频源 ↗」直达编辑台。
- **起播点（§189）**：源 `url` 里的 `?t=` / `?start=`（`2339`、`1h2m3s`、`1m39s` 均可）解析成 `start` 秒，拼到播放器 URL 的 `&t=`（player.html 支持 `t`，但站点链接的参数不会自动透传）；`?p=` / `?page=` 解析成分 P。**mb 端自动追加 `&muted=1`**（移动端只放行静音自动播放），页脚显示「从 mm:ss 开始」「静音起播·点喇叭开声」。链接为分享链接时只取 `BV`/`av` 号与 `t`/`p`，其余参数丢弃；`b23.tv` 短链改走外链卡片并给出说明。
- **浮层挂 `window.top.document`（§186）**：内容页都在外壳 `index.html` 的 iframe 里，页内 `fixed` 只能盖到内容区（基本信息页弹窗会偏右下）；同源 iframe 直接操作顶层文档，外壳引了同一份 `theme.css` → 遮罩全屏、弹窗整页居中。直开子页自动退回本 document。遮罩**完全透明**（用户定稿），点空白 / Esc / × 关闭。
- 样式 = `theme.css` `.yj-vid*` / `.yj-vm*` / `.yj-ve*`（B 站品牌粉 #FB7299 指定色块，单一出处；`.yj-ve*` 由编辑台视频源弹窗复用）。

#### 10.4.1 编辑链路（§187：复用草稿箱 + PAT）

| 环节 | 落点 |
|---|---|
| 编辑入口 | `edit-table.html?sheet=races` 的「视频源」列（`editor-table.js::RACE_LAYOUT` 新增 `type:"video"` 列，点击开多源弹窗） |
| 草稿段 | `d.vid = { "<比赛键>": { sources:[…] } }`（`editor.js::vidGet/vidPut/vidN/vidDropAll`），计入 `draftCount()`，草稿箱显示「回放视频源」条目，`__vid` 可放弃 |
| 提交 | `editor.js::submitDrafts` 白名单 5 `VM_PATH = data/video_manual.json`：远端 + `mergeVideoManual(remote, d.vid)` → 与其余 4 张人工表同一原子 commit（GitHub Git Data API + PAT） |
| 生效 | `yj-video.js::load` 直读该表且人工值优先 → **不需要后端重算**；`YJ.cache.bust()` + `watchCI` 后刷新即见。提交成功清 `d.vid` 并派发 `yj-vid-dropped` |
| 防污染 | 视频源列**不写 `races_edits.json`**：`type:"video"` 列在 `startEdit` 被拦截、不走 `applyCell`；行初始化 4 处跳过该列（`r._pend` 永不出现「视频源」） |

`video-task.yml` 每天重算 `video-map.json` 时会再次把人工表合并进去（幂等），不影响上述即时生效路径。
