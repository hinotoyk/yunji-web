# 云迹 · 设计文档（DESIGN）

> 本文件是项目**唯一的架构与约定文档**：项目定位 / 当前状态 / 前端架构 / 编码约定 / 数据管线 / 数据契约 / 编辑台 / Git 协作 / 遗留 / 决策时间线 / UI 规格索引。
> 其余文档的分工：`README.md` = 项目介绍与上手（产品视角：亮点 / 页面 / 双端 / 兄弟站，末尾留配置与维护速查）；`docs/FORK.md` = 换站分步手册；`AGENTS.md` = 硬规则清单（禁止事项与判据）；`docs/SCHEMA.md` = 数据产物字段契约。
>
> **历史归档**：本文件合并自原 `docs/HANDOFF.md`（架构与决策）、`docs/UI优化记录.md`（UI 规格与编码约定）、`docs/开源化改造清单.md`（开源化改造记录）三份文档（2026-11-12）。UI 条目正文已归档：`git show 7e48d69:docs/UI优化记录.md`；本文只保留**按页面的 § 索引**与**仍然生效的约定**。

---

## 0. 项目一句话

**云迹 · 云崽档案**：单一种马产驹的个人查阅/检索静态站（当前收录 **コントレイル**（铁鸟翱天 / Contrail，netkeiba `2017101835`）产驹），GitHub Pages / Cloudflare Pages 部署，`dist/` 自包含数据副本。同时是本仓「种马应援站」模板的主项目，`config/` 五个 JSON 即站点身份的全部旋钮。

## 1. 当前状态

| 维度 | 状态 |
|---|---|
| 数据规模 | `data/basic.json` 建档 **277 匹**（2023=131 + 2024=146，id 1~277）；血统 277/277；成绩 276 个 `races/{id}.json`；回放映射 `data/video-map.json` |
| 前端页面 | **9 个功能页**：profile / races / stats / leaderboard / datechart / entries / timeline / pedigree（profile 内嵌）+ 编辑台 4 页（edit / edit-table / edit-timeline / edit-drafts，PAT 解锁，mb 不开放） |
| 可挂载 | 页面能力由 `config/features.json` 控制（关闭 = 侧栏入口消失 + 直连显示「本站未启用」，页面仍构建） |
| 构建 | `front/` `npm run build` → 根 `dist/`（含 `dist/data/` 副本 + races 压缩包 + 字体子集 + `site-config.js` 注入） |
| 数据更新 | `python run_update.py <策略>`；5 条 Actions：`deploy` / `update-data`（每日 `--ci`）/ `update-day` / `status` / `video-task` |
| 部署 | push main → `deploy.yml` 构建并发布仓库根，入口 `/dist/index.html`；Cloudflare Pages（`wrangler.jsonc`，assets = `./dist`） |
| 一致性门禁 | `--check` + 6 个断言脚本（verify_result / verify_drill / verify_stats / verify_datechart / verify_sire_wins / verify_caps），全绿才算完 |

## 2. 目录结构

```
├── config/        # sire.json（种马+站点身份+跨站+文案）· features.json（页面能力表）
│                  # friend-links.json（友链）· video-sources.json（B 站源）· grade-table.json（格级单源）
├── data/          # 全部数据产物 + 4 张人工表 + photos/
├── docs/          # 人工文档 + 配图（images/；本文件为架构与约定的唯一出处）
├── scripts/       # Python 管线：core 中立层 / basic / races / timeline / datechart / stats / status / video
├── front/         # 前端源码：index.html 外壳 + pages/ 功能页 + public/ 共享 JS + scripts/ 构建期工具
├── dist/          # 构建产物（gitignore，CI 现场构建）
├── run_update.py  # 数据更新统一入口          run_full_test.py # 从 0 全量自测（= --init 载体）
└── AGENTS.md / README.md / LICENSE / NOTICE
```

## 3. 前端架构（已定稿，勿回退）

| 项 | 决策 |
|---|---|
| **构建** | **Vite 5 多页**（`front/` 源 → `dist/`），`base:'./'` 可部署任意子目录；**入口清单由 `front/pages/*.html` 目录派生**（删页面文件不会炸 build） |
| **样式** | **Tailwind v3 编译期**：utility 为主，共享组件类在 `pages/theme.css` 的 `@layer components` 用 `@apply`；禁止散落原生 CSS / CDN 运行时 Tailwind |
| **主题 token** | `tailwind.config.js`：primary 青绿 `#0aa7a0`、shadcn Neutral 灰阶、Noto Sans SC + Geist；不写死 hex（指定色块除外） |
| **JS 动态类** | 拼接的 Tailwind 类必须被 `content` 扫到；`.yj-g*` 这类 JS 拼类名必须放 `@layer` 之外（放里面会被按候选裁剪） |
| **共享 JS** | 放 `front/public/`，Vite 原样拷到 `dist/` 根，页面 `../xxx.js` 引用；**版本戳由构建期插件自动打内容哈希**，页面源码禁止手写 `?v=` |
| **数据路径** | 一律 `YJ_DATA.url()`（`public/data-config.js` 唯一映射点，`prefix:'..'`）；改数据目录只改该文件 |
| **数据缓存** | 一律走 `public/yj-cache.js`（`YJ.cache.fetch(name[,opts])`）：注册表按产物给 TTL（默认 12h，10min 新鲜期 0 请求 + SWR）；桶名带站点前缀（`site.id`），**删被引用的数据文件必须同轮 bump 桶版本** |
| **比赛数据** | 构建期打成 `dist/data/races-bundle.json`（替换式，1 请求替代 276 小文件）；编解码单一出处 `public/race-bundle.js` |
| **字体** | 构建期按需子集（1 个 woff2 + 1 条 @font-face），fail-soft：CI 无 python/fontTools 时沿用已提交产物 |
| **响应式** | 单断点 768px（`max-md:`）；JS 统一 `public/device.js`（matchMedia，可实时重渲染） |
| **跨页联动** | `public/bus.js`：postMessage + **sessionStorage**（按标签页隔离）共享选中马 |
| **i18n** | 日文字段/枚举 → 中文走 `public/i18n.js`（`YJ.i18n.t/e/g`），**不改后端 JSON** |
| **站点身份** | 全部来自 `config/`（编辑仓库 / 统计 / 友链 / 跨站地址 / 生年 / 文案 / 能力表），页面里不写死；空值 = 合法关闭态 |
| **编辑门禁** | 编辑页引 `yj-edit-gate.js`（PAT 门禁）、只读页引 `yj-cap.js`（能力空态）；两者都是**可见性门禁，不是安全边界** |

**数据语义色（全站一致）**：1着/胜=`primary`、2着=`chart-2`、3着=`chart-3`、未完走（中止/取消/除外/失格）=`destructive`、重赏徽章（GI/GII/GIII/L/OP）用 `primary`/`chart-*` 分级。着顺浅色三件套：JS 侧 `race-rows.js` 的 `PLACE_BG`、CSS 侧 `theme.css` 的 `.yj-nkm*`，**改色必须同步**。

## 4. 前端编码约定（§48 定稿，必须遵守）

1. **公共工具单一出处**：`public/yj-util.js`（`YJ.util.*`），页面只写薄别名，禁止复制函数体。
2. **业务语义组件单一出处**：比赛行 / 徽章 / 格式化（`gradeBadge/placeBadge/ninki*/G/GLABEL/weightOf/venueR…`）一律复用 `public/race-rows.js`，禁止本地重写映射表或徽章 HTML。
3. **数据语义色单一出处**：见 §3 末尾「着顺浅色三件套」。
4. **组件样式进 theme.css**：≥3 页共用或全站统一的样式 → `@layer components` + `@apply`；但**类名靠 JS 动态拼接、content 里没有字面量的类必须放 @layer 之外**。
5. **收录门槛**：抽离前先 grep —— **全站统一语义或 ≥3 处使用**才收口；仅 2 处且行为有分叉的不动（反例：`#page.embed`）。
6. **零影响红线**：复用收口只做等值搬移 / 纯删除；改完必跑 `npm run build` 并核对 dist（新类在、旧类无、`dist/data/basic.json` 存在）。
7. **改完必须构建验证**：每次改样式/类名后 build，再去 `dist/assets/theme-*.css` 搜类名确认真编译进去（编译期框架最大的坑：改了类没编译 → 页面无变化）。快速迭代可 `COPY_DATA=skip npm run build`。

**冒烟断言红线（做子项目 / 换数据时必看）**：`verify_*.cjs` 里的**具体值**（马名、世代名、年份数、场地、条数、「哪个档为空」）都会在另一份数据上假失败 → 一律改成从产物派生（世代全集 ← `stats.json` 的 `curve` 去重；目标样本 ← 按正则从产物现找；存在性断言 ← 改成「与源数据重算一致」）。

## 5. 数据管线

- **两条管线业务隔离、代码抽离复用**：`scripts/basic/` 与 `scripts/races/` 的业务模块互不 import；共享逻辑下沉中立层 `scripts/core`（常量单源 `constants.py`；两个 `common.py` 只做薄再导出）；风控口径 `DOMAIN_SLEEP`/`STRIP_BASES` 仍由各 `common.py` 持有并以形参注入 `net.bind()`。
- **线性单链**（无跨源来回兜底）：基础 = JBIS 建档 → 血统/nk_id/意味 并发 → netkeiba 详情 → merge；竞赛 = 详情+判变 → 成绩增量（SP 页一次回填 格/条件/調教師/本賞金）→ 台账海外 → merge。
- **缓存 + 合并**：抓取脚本只写 `data/_tmp/{basic,races}/`，merge 时统一写 `basic.json` 并删缓存 → 可并发、无覆盖。
- **风控**：按域限速（0.8~1.2 抖动）+ `data/fetch_log.jsonl` 统一日志（逐行 JSON，入库可追踪，`.gitattributes` merge=union 扛并发 rebase，按 60 天滚动裁剪）。
- **限流的三种面孔**：403 / 400+空体 / **CloudFront 404 存根**（`X-Cache: Error from cloudfront`，196 字节 Apache 页，被限流时连 db 首页都 404 —— 2026-12-01 run #111 实测 44 匹「抓取失败」全是它，不是 id 坏了）。三者统一按「被拒」处理：退避重试，**连续 3 次即域级熔断**，后续 URL 当场快速失败，不再白打（对已经拒绝我们的主机持续轰炸只会延长封禁）；真 404（netkeiba 自己的 404 页）不重试、不计熔断。
- **限流要留痕，但不拦数据（「红但不拦」，2026-12-01 定稿）**：熔断事件写进 `fetch_log.jsonl`（`status: "BREAKER"`，跨进程信号），`scripts/run_health.py` 读它 + `races_report.md` 的失败率 + 日志口径的域失败率，命中红线就**退出码 1 把 run 标红** —— 但位置在「提交数据 / 触发部署」**之后**，数据照常落库。判断依据：被限流时抓到的是「半份但正确」的数据，丢掉比留着更亏（次日判变自动补漏抓的马），而「全绿但静默漏抓」比失败更难发现。**下游不再连带被停（2026-12-07 定稿）**：`status` / `video-task` 的 job 条件原为 `workflow_run.conclusion == 'success'`，红一次就当天不跑 —— 而 studbook.jp 对 CI 出口 IP 长期 403，等于每天必红、日频任务永久停摆（2026-12-03~06 实测连停 4 天）。现改为 **`!= 'cancelled'`**（跑完就跑，只排除取消），红只表示「这轮是半份数据」；这两个任务本身幂等（只覆盖空值 / 只增不减），在半份数据上跑一轮远好于静默不跑。今后新增挂在 `workflow_run` 上的下游任务同样别用 `== 'success'` 当门槛。
- **离线脚本零第三方依赖（硬规）**：`core/*` 与 `common.py` 模块顶层禁止 import 第三方包（requests/bs4 只在发请求处惰性导入）——否则 Pages deploy 的 merge 步会在没装 requests 的 runner 上炸。
- **人工值**：`manual_overrides.json`（马字段）/ `timeline_manual.json`（时间线节点）/ `races_manual.json`（比赛配图）——两管线合并收尾都套 `manual.apply_overrides`；**直接改 `basic.json` 会被次日 CI 抹掉**。
- **判变 = 变化 ∪ 缺失**：成绩抓取目标 = 通算成績变化 ∪ 无 races 文件 ∪ 数据缺失，自动补拉。
- **速览层（2026-12-01 定稿，`速览: "sp"`）**：netkeiba 马匹成绩页滞后 2~3 天 → `--day` 先用 **SP 结果页**把当天赛果落成「速览记录」，
  它**只进比赛记录列表**（展示 + 列表筛选，行内标「速览」徽章），**不进任何派生**（収得/通算/主勝鞍/时间线/日期图/统计 ——
  `scripts/races/common.for_calc` + `core/artifacts.records_of(calc=True)` 两处显式过滤）。db 版本到达后 `merge_races` 把
  **整条速览记录删掉、换成 db 记录**（DB 拥有全部字段，含只有 SP 页才有的 `コース`），此后才进计算。
  两条硬约束：① **不做字段级混合**（混出来的记录说不清哪个值来自哪张页面，而所有派生都基于逐场记录重算）；
  ② **速览记录不参与去重判重**（否则 db 版本永远进不来，记录会一直挂着标记）。
- **派生必须同轮重算**：改了 `sire.wins` → 重跑 `scripts/timeline/sync_sire_wins.py`；改了格口径 → 重跑 `stats`/`datechart` 派生，否则 verify 报漂移。

## 6. 数据契约

**字段契约与口径的单一出处 = `docs/SCHEMA.md`**（生成脚本文件头只留一行指路）。要点：

- `basic.json`：`{"_meta":{...},"horses":[…]}`，字段模板与列序 = `scripts/core/basic_io.py::BASIC_FIELDS`（31 键）。**前端只读，勿手改**。
- `races/{id}.json`：逐场数组，列序 = `scripts/races/common.py::RACE_RECORD_ORDER`；**結果三态** = 完赛（数字着顺）/ 未完赛（中止·失格，计出走）/ 未出走（取消·除外，不计出走）。
- `timeline.json` / `datechart.json` / `stats.json`：前端预计算产物，内容无变化时跳过写入（避免 `--ci` 每轮空 diff 提交）。
- ⚠ 人工表会随构建进 `dist/data/`，**公网可读**（含 `_note`）→ 备注只写业务理由。

## 7. 编辑台（草稿箱模式）

- **恒为草稿箱模式**：本地编辑服务已删除。改动存浏览器（localStorage / IndexedDB）→「提交到 GitHub」走 GitHub Data API **单原子 commit** → push main 后 CI 构建约 2 分钟生效。
- 4 个页面，侧栏「编辑」分组**仅在 PAT 验证后注入 DOM**；mb 端不开放（窄屏只显示「请在电脑端使用」）。
- 草稿判脏走 `YJ.util.effEqual`（净效果等值）；入口无 `?edit=1` 开关。
- 图片：上传/外链本地化走 `front/public/editor.js`，照片落 `data/photos/`，经人工表钉 `photo` 字段；比赛配图走 `races_manual.json`（race_id → photo，台账场用虚拟键 `@马id@日付`）。
- **统一图片位**（§191，2026-11-13 定稿）：马匹照片 / 航迹线节点 / 比赛配图三个配图位共用同一套加图交互（`editor.js` 的 `imgFieldHTML` + `bindImgField` document 级 `data-img*` 委托）：瓦片网格 + 「＋ 添加/替换图片」瓦片（直接包 file input）+ **常驻外链输入行**（文本按 slot 存 `state.imgUrl`，重绘不丢）；整个区域 `data-imgdrop` 支持拖拽——本地文件 = 上传，从别的网页拖图 = 抓 `text/html` 的 `<img src>`（无则 uri-list/纯文本）走外链链路；马匹位多图（拖拽排序 / Ctrl+V / 触屏 ‹ › 保留），另两处单图位（有图后「＋」变「替换」）。链路统一 `imgAddBlob/imgAddFiles/imgAddUrl`：文件 → 浏览器压缩 ≤100KB webp → 草稿落 IndexedDB，提交时统一上传定名；外链 → `fetchRemote` 本地化优先（Wikipedia 词条页地址也认）→ **HTTP 4xx 不采用**（链接已死，报错保留原值）→ 其余失败（防盗链/CORS）原样存外链兜底；站内 `../data/…` 直接存串。值的形状由各 slot 自持（`imgSlot` 适配器）：horse = 路径/外链/`{ref}` 混合数组，tl = `ev.photo` 串（`draft:tl:<ref>` 标记草稿），race = `races_manual` 草稿 `{mode:"set", item|url}`；替换/删除时旧草稿 blob 顺手清。旧 `uploadOne/uploadQueue/uploadURL/rmUpload/rmSetUrl/tlPhotoUpload` 已并入。航迹线空态 = 三张入口邀请卡（引用比赛 / 自填荣誉 / 比赛配图，`max-md:flex-col`），空态工具条只留「放弃修改」，有节点后入口按钮回归工具条。
- 安全边界：人工表公网可读；`_note`/`_orig` 等 `_` 前缀键不参与套用。

## 8. Git 协作约定

- **commit**：仅在用户明确要求时执行；**push**：2026-11-27 用户特批，允许 AI 执行（原「永远不执行 / 只能由维护者本人操作」作废），仍只在明确要求时推送。
- **git 身份**：仓库级固定 GitHub noreply 邮箱；仓库内不得出现公司邮箱 / 私有 npm 源 / 任何 token；装包走项目级 `front/.npmrc` 的官方 registry。
- `dist/`、`tests/`、`test-logs/`、`data/_tmp/` 在 `.gitignore`；`data/` 是数据仓库模式（直接提交进 git）。

## 9. 已知遗留 / 注意事项

- `id 129「エスポワール」` 未命名仔无 nk_id，无法抓详情/成绩（建档缺 nk_id 1/277）。
- 台账海外场若馬名与 basic 不一致会被跳过（记入报告）；海外场不参与収得。
- 障害重赏 `(JG1)` 阿拉伯数字已归一为 JGI/JGII/JGIII；海外 `(G1)` 归一为 GI。
- 编辑台草稿若与远端完全一致会生成同内容 tree 的空 commit（无害）；防重复未做。
- `tests/` 是探索/候选版区（gitignored），`tests/_trash/` 为淘汰归档（只读）。

## 10. 关键决策时间线（最新为准）

- **视觉/外壳**：青绿 × shadcn Neutral（仅亮色，无暗黑）+ 左侧导航外壳 + iframe 内嵌 + 单断点 768px。
- **信息架构**：倾向统计 / 日期统计（原「日期图」）/ 航迹线（原「时间线」）三页独立；`XXXX年产` → `XXXX年世代`；「下钻」→「跳转」。
- **性能**（2026-09-28）：races 压缩包 + 全站统一缓存控制器；字体 101 片分片 → 构建期按需子集 1 片（2026-09-20）。
- **编辑台**（2026-09-29/30 → 2026-11-01）：草稿箱 + 线上单原子 commit；`?edit=1` 废除，改 PAT 校验解锁（§168）；编辑页整页门禁（§190，2026-11-11）。
- **代码结构**（2026-xx）：取消「两管线互不 import」硬限制 → 「业务隔离、代码抽离复用」；`core/paths.py` 扩展为 `core/constants.py`；新增 `net.bind()` 与 `runtime.install_lazy_http()`。
- **开源化**（2026-11-12）：代码 MIT + 数据独立声明（LICENSE / NOTICE）；站点身份全部进 `config/`（`repo` / `analytics` / `cross_site` / `progeny_years` / 友链），空值 = 关闭；构建期「本站身份」自检；页面能力表（`features.json` + `yj-cap.js`，关闭的能力仍构建以显示空态）；构建入口改目录派生。
- **访问统计展示回落**（2026-11-15）：GoatCounter 取数失败（5s 超时 / 非 2xx / count 异常）时，页脚改显示 Vercount 的站点 PV，不空着；两线只认第一次结果，未配 `analytics.vercount` 则维持旧行为（失败即隐藏）。实现与三条不可改约束见 `front/public/yj-visit.js` 文件头「展示回落」段；回归脚本 `tests/_visit-fallback.cjs`（无头，stub 端点）。
- **部署版本指纹探测**（2026-11-23）：解决「线上更新后老访客拿旧数据」（yj-cache 12h SWR 的 304 续期 + 编辑台 bust 写在 commit 时而非部署完成时，一次头像更新 19 分钟后才可见）。构建期 `deployVersionPlugin`（vite.config.js）写 `dist/version.json = {v: git 短 SHA, ts}`，并向每个入口注入 `<script src="yj-version.js" defer>`；浏览器侧页面加载/切回标签页/每 5 分钟 no-store 探测，v 变化 → `YJ.cache.bust()`（清 Cache API 桶 + 失效戳，15min 内回源 no-store）→ reload（先写回新 v 防循环）；编辑页（edit*.html）有未保存草稿 → 改弹顶部提示条不自动刷新。四兄弟站同款（kzn 同构；jbis/rc 纯 Node 构建在 build 脚本里写 version.json，模块经 `window.YJ_VERSION_SITE` 分站隔离键名）。模块单一出处 = `front/public/yj-version.js` 文件头注释。

## 11. UI 规格索引（正文归档在 git）

> §N = 原 UI 记录编号。**正文已归档**：`git show 7e48d69:docs/UI优化记录.md`（缺号 = 更早已归档）。代码注释里的 `§N` 引用按本表定位到页面，正文去 git 查。

| 范围 | 看哪些 § |
|---|---|
| 全局 · 搜索栏 / 字体 / 设备 / 跨页联动 | §3 · §4 · §10 · §12–§14 · §20 · §28–§30 · §36 · §37 · §39 · §42 · §62 · §66 · §72 |
| 基本信息（profile） | §5 · §7 · §8 · §38 · §54/§55 · §94 · §95 · §97 · §98 · §99 · §136 · §137 · §158 · §159 · §160 · §192 · §193 · §195 · §196 · §197 · §198 · §201 · §204 |
| 比赛记录（races） | §9 · §11 · §22 · §25 · §34 · §40 · §46 · §51 · §53 · §56 · §57 · §60 · §61 · §78 · §80 · §100–§102 · §161 · §162 · §164 · §194 |
| 倾向统计（stats） | §35 · §44 · §47 · §49 · §50 · §64 · §110 · §135 · §144 · §145 · §157 |
| 产驹赏金（leaderboard） | §112 · §114 · §115 · §128–§131 · §181 |
| 日期统计（datechart） | §32 · §33 · §63 · §146 · §165 · §183 |
| 出走马表（entries） | §174 · §184 · §184.1 |
| 航迹线（timeline） | §31 · §45 · §148 · §149 · §166 · §175–§177 · §179 · §182 · §188 · §199 · §200 · §202 · §203 |
| 视频回放 | §185 · §185.1 · §185.2 · §186 · §187 · §187.1 · §189 |
| 编辑台（4 页） | §91–§93 · §105 · §142 · §150 · §154 · §155 · §168 · §169 · §187 · §190 · §191 · §202 · §203 |
| 跨站 / 部署 / 冒烟 / 派生 | §103 · §169–§173 |

**仍然生效的两条跨页规则**（细则在 §190 / §105，实现已在代码里）：

- **编辑页必须挂 PAT 门禁**：编辑页在 `yj-util.js` 之后、`editor*.js` 之前引 `../yj-edit-gate.js`；任何指向编辑页的入口用 `YJ.util.editUnlocked()` 判显隐。
- **站点级存储键必须带前缀**：localStorage / sessionStorage / IndexedDB / Cache API 桶名一律经 `YJ.util.storeKey(k)`，且**加载期不得求值**（部分页面 `site-config.js` 晚于模块脚本）。

**§192（2026-11-17）· 基本信息 · 外部档案直达链接**：netkeiba / JBIS 官方页小链接挂名字区「马名含义」行尾（studbook 不加——`basic.json` 无其 id，抓取脚本只取「意味」不回写，日后要补先让 `fetch_studbook.py` 回写 sid）。一句话结论：**外链是轻量跳转入口，不配占一整行——v1 做过信息表末行版，表格被拉高一行显赘，定稿挂含义行文字后（图标 + 12px 文字 + 弱化 ↗），信息表保持 10 行**。含义为空的马（9/277）链接单独成一行，不凭空消失；链接按 `nk_id` / `jbis_id` 有值才出（URL 口径与 pedigree.js 的 JBIS 直达同源），全空不渲染；不挂 `.yj-cp`（不参与点击复制）；图标 = 自托管官方 favicon（`front/public/favicons/*.png`，14px 圆角 3px，onerror 隐藏兜底），hover 主色下划线，`target=_blank rel=noopener`。

**§193（2026-11-27）· 基本信息 · 首页筛选（概览卡点击 + 快捷标签）**：右栏概览四组卡（年份 / 性别 / 状态 / 活跃）与左栏一行三档快捷标签（重赏马 / 未胜利 / 已开胜）收敛成**一个谓词**，经 `selector.js` 的 `el.__selFilter(fn)` 通道下发——不重建实例，故选马器里的焦点、滚动位置、搜索词都保留；列表过滤 / 计数 / 空态文案由选马器统一处理（`onCount(n,total)` 回报给摘要条）。规则：同维度单选 toggle（再点取消）、跨维度 AND（左栏三档仍共用单一 `tag` 维度 —— 重赏 ⊂ 已开胜，放开 AND 只会得到空集或自身）；顶部摘要条 = 条件 + 命中匹数 + 清除，全部收敛在 `profile.html` 的 `FIL` 状态机 + document 级一次委托。一句话结论：**筛选是「列表的过滤器」，不是「重算概览」——概览数字恒为全库画像，卡片只加选中描边（inset 2px primary）**，否则点进 4 匹后概览就失去了导航意义。三条容易踩的约束：① **三档口径**：重赏马 = 徽章类 ∈ {g1,g2,g3}（**单一出处 = `config/grade-table.json`**，经 `YJ.raceRows.G` 派生，与 races.html 筛选 / datechart 重赏计数 / leaderboard / `SCHEMA.md` 的 `trophy_wins` 同一规则）→ GI/GII/GIII + 障害 **JGI/JGII/JGIII**（原始取值是罗马数字，`JG1` 只是显示文案）+ JpnI/II/III，**L リステッド与 OP 不算重赏**（L 胜只算「已开胜」）；未胜利 = 出战过但 0 胜（`出走>0 且 1着=0`）；已开胜 = 至少一胜（含重赏）——「已开胜」2026-11-27 由「有胜」更名（与「未胜利」构成完成态对照），同日取消独立的「G1 马」档（G1 ⊂ 重赏，全库仅 1 匹，chip 信息增量不足）。重赏档依赖逐场数据，**必须读 `races-bundle`** —— `basic.json` 的 `主勝鞍` 只精选最多 4 条、187 匹无值，拿它判会漏掉大量已开胜马；未胜利 / 已开胜 两档只用 basic 通算，因此**不等 bundle 就有数字**（chip 不会先显示「…」）；② 逐场是**日期降序**，等级判定必须**只升不降**（早期写成逐场覆盖，马 40 的 GI 菊花賞被后面的新馬胜利盖回「已开胜」，重赏标签全空）；③ bundle 由 `requestIdleCallback` 空闲预取（gzip ~44KB，首屏不阻塞），重赏 与活跃度计数先显示「…」，到货后由 `paintActive` 回填数字（只改文本、不重建块，避免打断读数条与滚动）并自动应用已点的条件；④ **活跃度赛季 = bundle 内最大赛日年份，不取系统时钟** —— 数据滞后时（如 1 月还没抓到当年赛日）标签不会集体归零；`取消/除外` 不计出走（完赛/中止/失格才算），与全站「結果三态」同口径。`statusOf(h)` 是筛选与面积图的**共用分类口径**（原 `renderOverview` 内联分支已搬出），改登録状态分类只改这一处。

**§194（2026-12-01）· 比赛记录 · 速览徽章 + 速览层边界**：SP 结果页当天先落的记录（`速览: "sp"`，db 马匹成绩页滞后 2~3 天）在比赛记录里照常显示、照样能被列表现有 20 个维度筛到，但**行内加一枚「速览」徽章**（`race-rows.js::previewBadge`，PC/mb/明细三处同一份；样式 `theme.css .yj-pv` = 虚线描边胶囊，刻意比等级徽章轻一档），跨马表汇总行也显示「速览 N」计数。一句话结论：**速览是「数据的时态」，不是「另一种比赛」——所以不进新列、不进新筛选维度，只用徽章把「为什么它还没进统计」说清楚**。两条实现约束：① 徽章必须参与赛事名列的**量宽**（`raceMeasure` 的 `x`），否则带徽章的行会把列挤宽、与表头不齐；② 徽章只看 `r.速览 === "sp"`，**不看 `來源`**（速览记录的 `來源` 仍是 `netkeiba`，db 版本替换后标记消失 → 徽章自动不见，前端不写任何清理逻辑）。与统计的分工见 `docs/SCHEMA.md` §2「速览」表。

**§195（2026-12-02）· 基本信息 · 血统简易版底条（FNo / クロス）**：右侧血统卡此前只有 2 代网格 + 一行「完整 5 代血统图 →」，卡片比资料表矮一截、下方留一条空白带（用户原话：「简易版这里是空的，也没和图片、基本信息对齐」）。两处一起改：① `fitFrames()` 的 minH 原来取 `.pedcard.offsetHeight - 24`，而卡片高度 = iframe 高 + 24 —— **自引用，永远为 0**，所以「内容矮时填满右栏」从来没生效；改为取 flex 行里**第 2 栏（资料表，内容驱动）**的高度 − 26（边框 2 + p-3 上下 24），仅三栏横排时生效，mb 单列不参与。② 简易版底条 `simpleFoot()`：`FNo` 胶囊 + `クロス` + 右侧「完整 5 代血统图 →」一行，下方 クロス 拆成 **2 列「祖先名 + 世代」小表**（`≥560px` 视口 4 列）。一句话结论：**空白带不是「没内容可放」，是「卡片没被拉满 + 底条被顶在网格下面」——底条用 `margin-top:auto` 钉卡片底边，空白就落在网格与底条之间，看起来才是留白而不是空块**。三条约束：① **不能直接把整串クロス正文塞进来**——最长 122 字符，320px 窄栏要折 3~5 行、`クロス` 标签被挤断；小表去掉国别后缀（全名留 `title`），解析走 `parseCross()` 的 `名(国) ：世代` 整体匹配（名字含空格，按空格 split 会在 "Hail to" 处切错）。② **`#pedBody` 在 embed 模式才做 flex 列 + 100% 高**（`pedigree.html` 的 `#page.embed` 规则 + JS 补 html/body 高度），独立血统页仍是普通流式；否则非内嵌页会被强行拉成一屏。③ **入口文案只留底条一处**：`pedigree.html` 里原来另拼的「点击查看 完整 5 代」链接已删，避免同一句话出现两遍。

**§196（2026-12-02）· 基本信息 · 三栏底边真·像素对齐（一根基准线 H）**：§195 之后用户仍发现三栏底边不齐（截图实测：资料表底 405、血统卡/照片底 412，差 7px）。根因不是 `-26` 算错，而是**基准来源错了**：旧实现取「第 2 栏 wrapper 高度 − 26」反推 iframe，而 wrapper 被 `items-stretch` 拉成**最高那一栏**的高度、卡片高又 = iframe+26 —— 只要血统内容比表格高一次，`iframe→card→wrapper→minH` 就收敛到一个自洽但错误的定值，卡片永远比表格高一截，且**再也降不回来**。改为**一根基准线**：`H = ceil(max(资料表自然高, 血统内容真实高 + 26, 照片栏 min-height))`，三栏全部钉到 H —— 资料表内联 `height:H`（`align-content:stretch` 把差额均分进 10 个 auto 行，实测 +40px 时每行 +4，末行底距盒底仅 1px 边框）、`iframe = H−26`、照片由 `items-stretch` 自动拉伸；`H` 取整保证三条边框落在**同一整数行**。配套两条：① **血统内容高必须问子页要 `YJ.pedigree.contentHeight()`**（`#pedBody` 子元素逐个求和 + gap + padding）——embed 模式全链路 `height:100%`，`documentElement.scrollHeight` 会被 iframe 当前高度反喂，越撑越大就永远收不回来；② **每次量表格自然高前先 `height:auto`**，否则量到的是上一轮写死的 H。验证：800/900/1024/1100/1200/1280/1366/1440/1536/1600/1728/1920 十二档宽度 × #2/#75/#128/#131 四匹马，`Δ(卡−表)=Δ(照片−表)=0.00px`；外壳内（iframe 1220、栏宽 249）同为零；1440 截图像素扫描三栏上下边框分别同在 y=173 / y=558 两行。代价：血统内容高于表格时表格行距会被均摊拉高（每行 +1~2px，肉眼不可见），换来底边永不裁切、永不悬空。

**§197（2026-12-03）· 基本信息 · 血统卡去掉 iframe，三栏对齐改成「结构保证」**：§196 用 JS 算一根基准线 H 把三栏钉齐，用户仍截图反馈没对齐（底边差一截）。这次不再调数值，而是**拆掉让数值不稳定的那个东西 —— iframe**。根因链：iframe 是替换元素，自身高度是写死的 px、内容高度不参与父级 intrinsic 计算 → 只能让 JS 反推「父栏高度」；而父栏又被 `items-stretch` 拉成最高栏、卡片高 = iframe + 26 → **`iframe→card→wrapper→minH` 四者互为函数**，任何一次「内容暂时比表高」都会把系统推到一个自洽但错的定值，且不可逆（内容降下来也回不去），差值随窗口宽度/马匹漂移。反复调 `-26`、`ceil`、`resize` 重算，都只是在给一个病态系统补丁。定稿：**血统简易版同文档直渲**（`renderPedSimple()` 取 `pedigree.json` → `YJ.pedigree.simpleHTML()`，含 §195 的底条），`profile.html` 不再有 `.pedframe`。三条机制：① 卡片内容层 `.pcard-body{position:absolute;inset:0}` —— **内容不参与卡片 intrinsic 高度**，卡片高度 100% 由 flex 行给，与照片/资料表拿到**同一个 used height**，上下边框必然同像素行，零 JS、零时序、零重算；② 网格 `grid-auto-rows:minmax(0,17px)` + `flex:0 1 auto`：富余时封顶 17px（不拉伸成大片空块，种马格跨 8 行会被放大成蓝砖），底条折行需要空间时 16 行各让零点几像素，**永不裁掉最后几行**；底条 `flex:none` + `margin-top:auto` 钉卡片底边；③ `.pcross` 列数改**容器查询**（`@container`）而不是 `@media`：三栏时卡片只有 ~215px 而视口 1440，`@media (min-width:560px)` 会把它判成 4 列，把 Storm Cat / Halo 压成「S·」「H·」（iframe 时代靠 iframe 宽度恰好蒙对，去掉 iframe 立刻暴露）；窄卡 ≤239px 降 1 列，宁可多一行也不截名。对齐验证：外壳内（带左侧导航）1070/1280/1440/1600/1920 × #75/#205/#128，#2 等，`Δ卡−表 = Δ照片−表 = 0.00px`；1440 截图像素扫描三栏顶/底边框同在 y=173 / y=577（#205 y=173/558、#128 y=169/550，各自同两行）。点击链路不变：整卡点击 → 有外壳 `postMessage yj:pedigreeFull` 交顶层 `openModal`（实测弹窗 62 格），直开本页本地兜底。**教训（可复用）**：需要「量出来」才能对齐的布局，必然在某个宽度下量错；能交给 flex/grid 的结构，不要用 JS 反推。

**§198（2026-12-03）· 基本信息 · 血统底条去掉「クロス」标签，入口并入头部**：用户截图指出底条第一行 `FNo F2-d` 后面那个「クロス」小字是多余的（祖先列表本身就说明了是什么），要求删掉它、并把原本靠右的「完整 5 代血统图 →」挪到该位置。改动只在 `simpleFoot()`：头部由 `FNo + クロス + ⟨spacer⟩ + 入口` 变成 `FNo + 入口` 并排两项，`.plink` 去掉 `margin-left:auto`（否则删了标签后仍被推到右端、等于没挪），`.pfoot-h` 的 gap 6→8 补上原本由标签提供的间距；`.pk` 规则随之删除（全仓唯一用处就在这）。**为什么靠左更好**：卡片 215px 时祖先名一列折 4 行、右端那一小串「完整 5 代血统图 →」与折行文字左右夹击，视线被拉成两截；紧接 FNo 之后读起来是「F2-d · 完整 5 代血统图 →」一句完整的话。验证：1440/1280/1920 三档 `Δ卡−表 = Δ照片−表 = 0.00px`（1440 顶/底边框 172.91/577.64 三栏完全相同），无クロス 马（#128）首行 `FNo F1-u · 完整 5 代血统图 →` + 次行「无クロス」，长名马（#205 `Unbridled's Song`）不截断；点击仍走整卡 → 顶层弹窗 62 格。完整版弹窗里自己的「クロス」小标题保留不动（那里是 5 代大表的分区标识，语义不同）。

**§199（2026-12-04）· 航迹线 · 事件卡片补第二排读数（马番 / 负磅 / 马体重）**：用户截图指出卡片只给了时间・后3F・人气，比赛条件缺了马号、负磅、当日马体重。定稿：**KPI 条从一排变两排**，第一排 `时间 / 马番 / 负磅`、第二排 `后3F / 人气 / 马体重`（用户 2026-12-04 定序：速度类读数拆开，第一排放「本场身份 + 载重」，第二排放「表现类」读法更顺），仍是 3 等分栅格（`repeat(3, minmax(0,1fr))`）——不加第 4~6 列，因为卡片正文列 PC 只有 ~190px、mb ~170px，六列会把 `504kg(-8)` 这类值挤成换行。一句话结论：**这三项是「本场读数」而不是「战绩」，所以进 KPI 条、不进名次行**（马番若做成徽章贴在马名前，会与已有的金底 1着徽章并排成两个数字，读成「1 号马 6 番」的反向歧义）。三条实现约束：① 值与单位在**后端**格式化（`build_timeline.to_render_event` 新增 `num`=7番 / `kg`=56kg / `bw`=470kg(+2)，`weight_text()` 无增减只出体重，全空回退 `—`），前端零计算、只用 `kpi()` 渲染，与 `time/agari/pop` 同款；② 斤量**从 `team` 串里移除**（原「騎手 坂井瑠星 · 56kg」），否则同一张卡上出现两次负磅；migration 对老产物无影响——`team` 由同一函数生成，重算即新格式；③ 空格字段不隐藏、显示 `—`，保持两排各三格对齐（隐藏会让第二排塌成 2 格、与第一排错位）。三处同源：`docs/SCHEMA.md` 的 race 字段模板补 `num/kg/bw`，`timeline.html` 加第二个 `.tl-kpis`，`timeline-cards.css` 未改（`.tl-kpi:first-child` 按行容器生效，第二排首格自动无左分隔线；mb 的上分隔线同样逐排生效）。验证：`python scripts/timeline/build_timeline.py` 产出 8 条事件全部带 `num/kg/bw`（如ラジオN杯京都2歳S = `6番 / 56kg / 472kg(0)`），`npm run build` 后 dist 页面与 `dist/data/timeline.json` 同步命中。

**§200（2026-12-04）· 航迹线 · KPI 条精致化三件套（单位降级 / 对比度达标 / 皇冠内收）**：用户问「这块排版还有美化空间吗」，评审后按「精致化三件套」落地——**不动结构、只调字体与色阶**。三条：① **数值与单位分级**：值为视觉主体（14px/600，原 13.5px/400），单位后缀 `kg` / `番` 与增减括号 `(-8)` 降为 11px/500 `#6b7278`（`.tl-kpi .v .u`，括号再补 2px 间距），解决「六个读数糊成六团字」；拆分在前端 `unitHTML()` 做（正则只认 `数+kg|番+可选(-N)` 三种已知形态，成绩 `2:00.1` / 小数 `35.0` / 空值 `—` 原样输出，不猜）。② **对比度修到 AA**：KPI 标签 `#9aa0a6`（2.6:1）与中文名/日期 `#8a9096`（3.2:1）统一收深到 `#6b7278`（4.9:1）；`时间` 值 `#0aa7a0`（3.0:1）改 `#0b6b64`（6.4:1，与站内标签文字同色）——小字正文要求 4.5:1，三处原先全部未达标。③ **皇冠内收**：标签行统一 `.tl-tags` 容器并 `margin-top:3px`，`.crown` 由 `-8/-7` 收到 `-7/-6`（原状态橙色 pill 的皇冠顶到「調教師」行下缘，装饰越界压字）。**刻意没做的**（用户此轮只选三件套，留待后续）：删竖分隔线去表格化 + 12px 列距（顺带修「第一列 padding-left 2px / 后两列 16px」导致的网格左飘）、马名 15→17px 的层级重排。改动面 = `timeline.html`（`unitHTML` + 3 处标签容器）、`timeline-cards.css`（4 处色值 + 3 处字号/间距）；数据与产物契约不变，`dist` 截图核对通过。

**§201（2026-12-04）· 基本信息 · 「编辑 ↗」挂到名字区档案直达行尾（仅编辑模式，含移动端）**：第一版按「学航迹线」放在页头 `基本信息 · PROFILE` 右侧（`hidden` + `max-md:hidden`），用户看后否掉并给出位置：**「编辑按钮放这里吧」+ 红框 = 马名下方那一行（马名含义 · netkeiba · JBIS 之后）**，并要求**移动端也显示**。定稿做法：把入口并入 `extLinks` 的并列容器 `extSpan`（`render()` 内），紧随 JBIS、前置一条 1px 竖线（`bg-border`，`h-3`）与站外档案分区，避免「编辑」被读成第三个外站链接；文字用 `text-secondary-foreground` + `font-semibold`（比外链的 `font-medium` 重半档做轻度区分，**不用 primary**——`#0aa7a0` 对白底只有 3.0:1，而 12px 小字要求 4.5:1，与 §200 把时间值改 `#0b6b64` 是同一条理由）；hover 才转 primary。三条硬约束：① **恒出现**，不依附 `extLinks`——`extSpan` 的存续条件从「有外链」改为「有任一并列项」，否则 1/277 无 nk/jbis id 的马会连编辑入口一起消失；② href 在拼 HTML 时直接写 `edit.html?id=` + `encodeURIComponent(h.id)`，随马切换天然正确（页头方案要额外在 `render()` 里补一句改 href，正因为页头不在 `#body` 里）；③ 移动端**不隐藏**（用户明确要求），沿用 `extSpan` 既有的 `max-md:self-start`，在 `meaningLine` 的 `flex-col` 里靠左对齐、不吃缩进。**为什么这个位置更好**：编辑的是「这一匹马」，入口长在这匹马的名字旁边，语义自明；页头上那句会被读成「编辑整页」。验证：`npm run build` 后 dist 命中；因本地预览 iframe 仅 ~550px 宽（`EDIT_MODE` 也无法在本地解锁），以「临时把 dist 里 `EDIT_MODE` 置 true + 注入自动选马脚本」的方式实访截图，确认 `马名含义 / 冠名＋人名より / netkeiba JBIS │ 编辑 ↗` 的排布与竖线正常，核对后已重新 build 还原（源码未含临时脚本）。

**§202（2026-12-04）· 航迹线编辑 · 选赛下拉重做 + 节点表单分组重排**：用户反馈「表单能都优化一下吗，尤其是马名-比赛的级联下拉框，又抽，然后比赛又没有显示着顺」。**旧下拉是原生 `<select>`**，option 文本拼成 `2026-08-30 3歳以上1勝クラス（1勝クラス） · 中央`，三个毛病：① `レース名` 自带「（1勝クラス）」、后面又拼一次 `格`，同一个词一行出现两遍；② ISO 年份 10 个字符吃掉一半横向宽度（一匹马就那几年，年分对选场几乎无用）；③ 最该看的**着順完全没显示**。重做为**自绘面板**（`tlRacePickerHTML`）：触发条 + 内联展开列表 + 面板内搜索，行结构 = `MM-DD`（等宽灰）· 赛名（`tlRaceName` 剥掉与格相同的尾缀）· 馬場 · 格徽章 · 着順徽章。着顺用**全站语义色**（1/2/3 = primary/chart2/chart3，其余数字灰，中止/取消/除外/失格 = destructive），重赏格走 `YJ.raceRows.GRADE`（单一出处 `config/grade-table.json`），轻格退灰 chip。**展开走普通流不走 absolute 浮层**：表单是纵向滚动的，浮层会把下面的「日期 / 标题」整段盖住，用户以为没填。搜索只重绘 `[data-refracelist]`（不 renderTL，否则输入框重建、光标每键丢失）；点外部关闭靠 document 监听 + `[data-racepick]` 祖先判定。**表单本身同时重排**：11 个字段从平铺改为 4 个分组（引用来源 / 节点内容 / 比赛样式 / 图与标签），每组上分隔线 + 小标题 + 一句 hint；节奏统一「标签在上、输入在下」两列栅格——旧版 date/title 用上标签、选马/成績 用左标签 96px，同一张表单两套对齐线，眼睛找不到列；选马 / 选比赛通栏（要宽度读全名）。**数据键名全部原样保留**（`data-tf` / `data-refselmount` / `data-img*` / `data-tl*`），事件委托不需要跟着改；选赛交互的 dataset 已在 §203 抽成通用 `data-rp*`，并删掉已无用的 `change` 分支 `data-refrace` / `data-rmrace`。取舍：mb（<768）仍单列堆叠，11 个字段会拉长页面——遵循「统一 max-md 单断点」不做碎断点，且手机不是编辑主场景。验证：本地无法解锁 PAT，以「清空 `dist/yj-edit-gate.js` + 注入自动流程（开表单 → 选马 → 展开 → 点第 2 场）」实访截图，确认列表 6 行排布、除外/1着 语义色、内联展开不遮挡、选中后 date/title/着順/タイム/上り/人気/騎手/調教師/格 全部预填，核对后重新 build 还原 dist（源码与产物均无临时脚本）。

**§203（2026-12-04）· 比赛配图面板 · 选赛下拉并入通用件 + 分组重排**：用户在 §202 之后追加「比赛配图那边也优化一下」——该面板里还留着第二个原生 `<select>`（`data-rmrace`），option 文本 `2026-08-30 3歳以上1勝クラス（1勝クラス）`，与 §202 被否掉的三个毛病一模一样（格与赛名重复两遍 / ISO 年份吃掉一半宽度 / 无着顺），且**同一页两个选赛入口长得不一样**（引用节点是自绘面板、配图还是系统下拉）。定稿：把 §202 的面板抽成**通用件** `racePickerHTML(key, curRow, placeholder, selFn, disFn)` + `racePickListHTML` / `racePickRowHTML` / `racePickCurHTML` / `racePickHit`，`key` ∈ `{ref, rm}`；dataset 统一 `data-rp="ref|rm"`（容器）/ `data-rpopen` / `data-rppick="<原始行下标>"` / `data-rpq` / `data-rplist`，event 委托只写一份、按 `closest("[data-rp]").dataset.rp` 分流；两处状态各一组（`raceOpen/raceQ` 与 `rmOpen/rmQ`），换马清 `rmOpen`（清单整批换掉）。三个顺带修掉的真问题：① **轻格芯片去冗余** `racePickGradeChip`——赛名自带同词（3歳未勝利 / 1勝クラス / 新馬）时省略灰 chip，重赏格（GI/GIII/JpnI…）一律保留；② **搜索补着顺可读串** `tlRankText`（`1`→`1着`、`中`→`中止`）并加入 haystack，原来只能搜裸数字，「搜 1着 那场」根本搜不到；③ **无法定位的场次**（无 `race_id` 且无日付）由 `rmRaceDisFn` 渲染成不可点灰行 + 右侧「无法定位」chip，替代旧版 `<option disabled>` 的超长文案。布局与节点表单同节奏：`选马` / `选比赛` 两段「标签在上」通栏，选完出现 `本场图`（标题 + 状态 chip + 图位 + 外链 + 优先级提示），状态 chip 三色 = 未配置（灰）/ 待提交（`chart3` 橙）/ 已配置（`primary` 青绿），与全站状态语义一致。**图位本身不动**：仍是全站统一 `imgFieldHTML`（马照片 / 航迹线节点 / 比赛配图三处共用一套 `data-img*` 委托）。验证：清空 `dist/yj-edit-gate.js` + 注入自动流程后实访截图 —— 列表 6 行（`3歳以上1勝クラス` 已无重复灰 chip）、搜索「1着」只命中 1 行、点行选中后触发条显示 `07-05 3歳未勝利 小倉 1着`、点外部收起正常；核对后重新 build 还原 dist。遗留观察：本地 cua 点击在「选马输入框刚获焦」时点不中触发条，是 selector 下拉层盖住下方（真实用户先点外部即可），非代码缺陷。


**§204（2026-12-04）· 主胜鞍 · 同名赛事合并年份 + 年份加深**：用户截图指出概览色带第二行「2021 阪神大賞典 / 2022 阪神大賞典」重复占了两个位置，要求合成「2021·2022 阪神大賞典」并把年份加深。**按赛名分组，不做相邻合并**：后端 `merge_races` 已按「等级优先 + 日期降序」排好，同名两条常被别的比赛隔开（ディープボンド 实际是 2022 阪神大賞典 / 2021 フォワ賞 / 2021 阪神大賞典 / 2020 京都新聞杯），相邻判断会漏；`majorWinsStrip` 改为一趟 `byName` 分组（键 = `raceNameText()`），组内年份去重后升序 `sort()` 再以 `·` 连接，徽章取组内首条的 `格`（同名赛事格必同）。**条目顺序与条数语义不变**：组按首次出现顺序输出，仍受后端「最多 4 条」约束——合并只减少显示条数、不回填补位（补位等于让前端替后端重挑精选，越权）。**年份色**由 `rgba(11,95,91,.5)` 改实色 `#0b5f5b`：原半透明落在浅青雾底上发灰，11px 小字对照不足；新色与 `.yj-ov-big` 同色系、字重仍 600 不加粗，赛名 `#173330` 保持主角。验证：kzn 102 ディープボンド 实访截图 → `2021·2022 阪神大賞典 G2` / `2021 フォワ賞 G2` / `2020 京都新聞杯 G2` 三条不再重复；yunji 单条数据（2026 3歳未勝利）无回归。两仓同步改 `majorWinsStrip` + `.yj-ov-win-y`。
