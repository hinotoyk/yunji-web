/* ============================================================
 * 比赛记录「表格 / 行 / 徽章」渲染共享模块（单一出处）
 * ------------------------------------------------------------
 * 为什么存在：比赛记录表格全站有 3 个落点——① 比赛记录页跨马主表（视图 lib）、
 *   ② 内嵌表（races.html?embed=1，profile 下段）、③ 日期统计页明细（视图 embed + 馬名列）。
 *   历史上 ①② 各写一套行渲染 + 各自一份列定义：改列/改徽章只改一处，另一处不知道（明细与比赛页脱节）。
 *   → 收敛为「一份字段基准 + 一台渲染器」：列序/表头 / PC 单元格 / mb 卡片项 / 列宽最小宽 全部由
 *     BASE_COLS + COL 派生，视图只声明**隐藏哪些字段**（见 §字段基准），加列改列只改这里。
 *
 * 用法（非 module，页面用 <script src="../race-rows.js"></script> 引入，须在 i18n.js 之后）：
 *     YJ.raceRows.rowHTML("lib", en, {nameText:fn})       // 跨马主表 PC 行（en={h,r}）
 *     YJ.raceRows.mbCardHTML("lib", en, {nameText:fn})    // 跨马主表 mb 卡片
 *     YJ.raceRows.theadHTML("lib", {nameToggle:true})     // 跨马主表表头（nameToggle=出走马列头切换按钮）
 *     YJ.raceRows.cols("lib")                             // 列定义数组（页面列宽算法/量宽用）
 *     YJ.raceRows.embedTableHTML(rows, {horse:h})         // 内嵌表壳+表头（日期统计明细同款）
 *     YJ.raceRows.rowEmbedHTML(r, {horse:h})              // 内嵌表 PC 行（+馬名列）
 *     YJ.raceRows.rowEmbedMbHTML(r, {horse:h})            // 内嵌表 mb 卡片
 *     YJ.raceRows.mbListHTML(rows, {cls})                 // mb 卡片容器
 *
 * 记录字段用比赛数据原始日文键（日付/場名/R/レース名/距離/芝ダ/馬場/斤量/人気/結果/タイム/賞金/
 *   性/年齢/馬体重/増減/騎手/調教師/格）。数据键不同的页面（如日期统计的预计算短键产物）请先在页面侧
 *   适配成该形状（datechart.html 的 toRow()），再调本模块。
 * ============================================================ */
window.YJ = window.YJ || {};
YJ.raceRows = (function () {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function num(v) { return (v == null || v === "") ? "" : esc(String(v)); }
  function opt(o) { return (o && typeof o === "object") ? o : {}; }
  function T(k) { return YJ.i18n.t(k); }

  /* ---- 着顺浅色三件套（1/2/3着 + 着外）：数据语义色 JS 侧单一出处 ----
   * CSS 侧同源处：theme.css .yj-nkm1/2/3（人气 mb 浅底）——两处改色需同步。
   * 使用方：本模块徽章、stats 着别分布条与图例（BR）。 */
  var PLACE_BG = ["#FEED88", "#CCDFFD", "#ECC6A2", "#ececec"];

  /* （§76）通算战绩括号改四段 [1着-2着-3着-着外] = 直接复用 PLACE_BG，原五段 CAREER_BG
   * （首位出走浅青绿 #E0F5F4）已删；#E0F5F4 仍用于 selector 日文名色块、profile 出走强调色。 */

  /* ---- 等级徽章（JBIS 配色：实心胶囊 + 白字；OP 浅青绿）
   * ★ 取值必须与 .yj-g* 类名完全同大小写（全小写），否则徽章无底色、白字不可见。
   * 单一表 GRADE：格 → [显示文案, 徽章类]——单一出处 = config/grade-table.json，
   * 构建期经 site-config.js 注入 window.YJ_GRADE，后端 core/grade.py 读同一份（原「与 build_timeline.py 互指」
   * 的手同步约定消灭）。缺失即显式报错（fail-fast，防漏注入静默跑错），回退空表派生空 G/GLABEL 不崩。
   * G/GLABEL 为兼容导出而派生，新代码请用 GRADE。 */
  var GRADE = window.YJ_GRADE;
  if (!GRADE) { console.error("[race-rows] window.YJ_GRADE 缺失（site-config.js 未先于本模块加载？）"); GRADE = {}; }
  var G = {}, GLABEL = {};
  for (var gk in GRADE) { G[gk] = GRADE[gk][1]; GLABEL[gk] = GRADE[gk][0]; }
  function gradeBadge(g) {
    var k = g && G[g];
    return k ? '<span class="yj-grade yj-' + k + '">' + esc(GLABEL[g]) + '</span>' : "";
  }

  /* ---- 着顺徽章：仅 1/2/3 有浅底彩边（无字重/阴影/光晕），其余纯数字 ---- */
  function placeBadge(n) {
    if (n === 1) return '<span class="yj-no yj-no1">1</span>';
    if (n === 2) return '<span class="yj-no yj-no2">2</span>';
    if (n === 3) return '<span class="yj-no yj-no3">3</span>';
    return esc(n);
  }

  /* ---- 人气徽章：与着顺徽章完全同款（yj-no 底座 + 同色 1/2/3 浅底彩边黑字），4+ 纯数字 ---- */
  function ninkiBadge(n) {
    if (n == 1) return '<span class="yj-no yj-nk1">1</span>';
    if (n == 2) return '<span class="yj-no yj-nk2">2</span>';
    if (n == 3) return '<span class="yj-no yj-nk3">3</span>';
    return esc(n);
  }

  /* ---- 人气（mb 纯数字版）灰色类：1/2/3 浅色做底 + 深色数字，4+ 返回 null（默认前景色） ---- */
  function ninkiMbCls(n) {
    if (n == 1) return "yj-nkm1";
    if (n == 2) return "yj-nkm2";
    if (n == 3) return "yj-nkm3";
    return null;
  }

  /* ---- 上り 值徽章化（§100 用户定稿）：金银铜 → 直接套用人気/着順徽章样式（yj-no 底座 + 同色 1/2/3 浅底彩边黑字）----
   * 金→yj-no1（1着黄）银→yj-no2（2着蓝）铜→yj-no3（3着橙），值原样放进徽章；无 medal / 台账缺键 → 纯文本。
   * inline width:auto 押过档位 .yj-lib.fs* .yj-no 的定宽方块（值 4 字符放不进 26px），高/字号/圆角仍随徽章与档位。 */
  function agariBadge(r) {
    var v = num(r.上り);
    var m = r.末脚;
    var cls = (m === "金") ? "yj-no1" : (m === "银") ? "yj-no2" : (m === "铜") ? "yj-no3" : null;
    if (!v || !cls) return v;
    return '<span class="yj-no ' + cls + '" style="width:auto;padding:0 5px">' + v + '</span>';
  }

  /* ---- 赛事名去冗余尾缀 ----
   * 数据里重赏/L/OP 的赛事名自带等级尾缀：「東京優駿(GI)」「野路菊S(OP)」。
   * 已用等级徽章表达同一信息 → 尾缀重复占宽，渲染前去掉；
   * 仅在「该场确实会渲染徽章」时去（尾缀与 格 相等且级别在 G 表内），
   * (1勝クラス)/(3歳)/(C4) 等无徽章尾缀必须保留，否则丢信息。
   * 后端同口径实现：scripts/timeline/build_timeline.py 的 strip_grade_suffix（时间线产物侧）。 */
  function raceNameText(r) {
    var s = String((r && r.レース名) || "");
    var m = s.match(/[（(]([^()（）]*)[)）]\s*$/);
    if (m && G[m[1]] && r.格 === m[1]) return s.slice(0, m.index).replace(/\s+$/, "");
    return s;
  }

  /* ---- 赛事名 → netkeiba SP 比赛页（§80/§80.2 用户定稿）：有 race_id 才出 <a>（台账海外等 8 场无 → 纯文本）；
   * URL 按 venue_type 分流（用户指正：SP 页区分 JRA/NAR）——
   *   中央 → race.netkeiba.com/race/result.html?race_id=
   *   地方 → nar.netkeiba.com/race/result.html?race_id=（地方独立子域）
   *   海外等其余 → db.netkeiba.com/race/{id}/ 兜底（字母混合 id 如 2025FPa00d08 只有 db 路由）
   * 观感仍近文本：浅灰虚线下划线提示可点（§158 用户定稿，theme.css .yj-rlink），新标签页打开 ---- */
  function raceLink(r) {
    var n = esc(raceNameText(r));
    var id = String((r && r.race_id) || "").trim();
    if (!id) return n;
    var vt = String((r && r.venue_type) || "");
    if (vt === "地方") return '<a class="yj-rlink" href="https://nar.netkeiba.com/race/result.html?race_id=' + encodeURIComponent(id) + '" target="_blank" rel="noopener">' + n + '</a>';
    if (vt === "中央") return '<a class="yj-rlink" href="https://race.netkeiba.com/race/result.html?race_id=' + encodeURIComponent(id) + '" target="_blank" rel="noopener">' + n + '</a>';
    return '<a class="yj-rlink" href="https://db.netkeiba.com/race/' + encodeURIComponent(id) + '/" target="_blank" rel="noopener">' + n + '</a>';
  }

  /* ---- 速览徽章（2026-12-01 用户定稿）----
   * `速览: "sp"` = 该场结果由 SP 结果页当天先落（db 马匹成绩页滞后 2~3 天）。
   * 这类记录**只在比赛记录列表出现**（可被列表筛选维度筛到），不参与任何统计/时间线/日期图；
   * db 版本到达后由后端整条替换（标记消失 → 徽章自动不见）。样式单一出处 = theme.css .yj-pv。 */
  function previewBadge(r) {
    if (!r || r.速览 !== "sp") return "";
    return '<span class="yj-pv" data-tip="SP 速览：结果当天先落，netkeiba 数据页收录后自动替换为正式记录（暂不计入统计）">速览</span>';
  }

  /* ---- 条件記号 chip（2026-12）：場次級的出走資格 / 交流 / 限定 / 負重方式 ----
   * 数据侧 = races/*.json 的 開放/交流/限定/負磅（场次字段，值存页面日文原值：混/国際/指/特指/
   *   牝/見習騎手/若手騎手/馬齢/定量/別定/ハンデ），**这里只做展示层翻译**（i18n.e 中文短名 +
   *   i18n.tip 释义）—— 与 芝ダ/性別「存原值、显示中文」同款，不改数据。
   * 空值整项不出：障害/地方/海外的条件是结构性无值（页面本身不写这层），不是 false。
   * 三处共用（COL.race 的 pc / mbItem / mbTop），与 distText「PC 表与 mb 卡片同一文案」同口径。
   * ⚠ MK_CLS 的类名必须字面量成表（不能拼 "yj-mk-"+k）—— Tailwind content 扫不到就会被裁。 */
  var MK_FIELDS = ["開放", "交流", "限定", "負磅"];
  var MK_CLS = { "開放": "yj-mk yj-mk-open", "交流": "yj-mk yj-mk-exch", "限定": "yj-mk yj-mk-limit", "負磅": "yj-mk yj-mk-carry" };

  /* ---- 标签显隐开关（2026-12 用户要求「赛事列加按钮，默认不展示」）----
   * 状态单一出处 = 本模块：页面只调 YJ.raceRows.setMarks(bool) 后重渲染，不在页面各存一份。
   * 持久化走 localStorage，键经 storeKey（§105 站点前缀），且**首次取用时才求值**——
   *   本模块可能早于 site-config.js 加载（races/datechart 页顺序），加载期求值会静默退回共享键。
   * 默认 false：chip 不生成 HTML（不是 CSS 隐藏），列宽量尺因此天然不含 chip，口径与「没有这功能」一致。 */
  var MARKS_KEY = "race-marks";
  var _marks = null;
  function marksOn() {
    if (_marks === null) {
      _marks = false;
      try {
        var k = (window.YJ && YJ.util && YJ.util.storeKey) ? YJ.util.storeKey(MARKS_KEY) : null;
        if (k && window.localStorage && localStorage.getItem(k) === "1") _marks = true;
      } catch (e) { /* 隐私模式/禁 storage → 保持默认不展示 */ }
    }
    return _marks;
  }
  function setMarks(on) {
    _marks = !!on;
    try {
      var k = (window.YJ && YJ.util && YJ.util.storeKey) ? YJ.util.storeKey(MARKS_KEY) : null;
      if (k && window.localStorage) localStorage.setItem(k, _marks ? "1" : "0");
    } catch (e) { /* 存不住就只做本页开关，不抛错 */ }
    return _marks;
  }
  function marksChips(r) {
    var out = "";
    if (!r || !marksOn()) return out;   /* 关闭态 = 整段不渲染（不是 display:none） */
    for (var i = 0; i < MK_FIELDS.length; i++) {
      var f = MK_FIELDS[i], v = r[f];
      if (!v) continue;
      var zh = YJ.i18n.e(f, v), tp = YJ.i18n.t(f) + "：" + YJ.i18n.tip(f, v);
      out += '<span class="' + MK_CLS[f] + '" data-tip="' + esc(tp) + '">' + esc(zh) + '</span>';
    }
    return out;
  }
  /* 量宽用：关闭态 0；开启态按 chip 实际字宽累加（含左右 padding/border/margin ≈ 14px） */
  function marksWidth(r, ctx) {
    if (!r || !marksOn() || !ctx || !ctx.txt) return 0;
    var w = 0;
    for (var i = 0; i < MK_FIELDS.length; i++) {
      var f = MK_FIELDS[i], v = r[f];
      if (v) w += ctx.txt(YJ.i18n.e(f, v), 10.5) + 14;
    }
    return w;
  }

  /* ---- 枠番 / 馬番 合并块（PC 表专用式样 · 2026-12-13 用户定稿）----
   * 背景 = JRA 官方枠色、数字 = 馬番；悬停出「枠番 / 馬番」浮层（样式 = theme.css .yj-wk*）。
   * 为什么合并：两列各只有 1~2 个数字，占掉两条 18px 列；合成一个色块后搜一眼就能读「第几枠的第几号」，
   * 信息一点没少（枠番靠色 + 悬停文本双通道，色盲用户也能读全）。
   * ★ 色值与 racing-calendar embed 的马号色带 / share.js::WAKU 同源（数据语义色，写死）；
   *   WAKU_CLS 必须是**字面量表**（不能拼 "yj-wk"+n）—— 拼出来的类名 Tailwind content 扫不到会被裁。 */
  var WAKU_CLS = {
    "1": "yj-wk1", "2": "yj-wk2", "3": "yj-wk3", "4": "yj-wk4",
    "5": "yj-wk5", "6": "yj-wk6", "7": "yj-wk7", "8": "yj-wk8"
  };
  function wakubanCell(r) {
    var u = num(r && r.馬番);
    var w = String((r && r.枠番) == null ? "" : r.枠番).trim();
    if (!u && !w) return "";
    var cls = "yj-wk " + (WAKU_CLS[w] || "yj-wk0");   /* 无枠番（海外/未確定）→ 中性灰块 */
    var tip = (w ? T("枠番") + "：" + w + "　" : "") + (u ? T("馬番") + "：" + u : "");
    return '<span class="' + cls + '" data-tip="' + esc(tip) + '">' + (u || w) + '</span>';
  }

  /* ---- 场地+R 组合文案：阪神9R / 京都5R / 东京1R ---- */
  function venueR(r) {
    var s = (r && r.場名) || "";
    if (r && r.R != null && r.R !== "") s += String(r.R) + "R";
    return s;
  }

  /* ---- 马体重（含增减，两段式半角括号）：500(+20)；无增减只显示马体重 ---- */
  function weight(w, d) {
    var ws = (w == null || w === "") ? "" : String(w);
    var ds = (d == null || d === "") ? "" : "(" + String(d) + ")";
    return ws + ds;
  }
  function weightOf(r) { return weight(r && r.馬体重, r && r.増減); }

  /* ---- 性齢（当场比赛登记，netkeiba SP 页「性齢」列 / 台账人工，§59/§78）：性(牡/牝/セ) + 年齢 → セ3；
   * 数据侧 753/753 全覆盖，两者皆空才返回 ""（防御：datechart 短键产物无此字段 → 空串，
   * 这正是 embed 视图隐藏本列的原因之一） ---- */
  function sexAgeText(r) {
    var s = String((r && r.性) || "").trim();
    var a = String((r && r.年齢) || "").trim();
    return (s || a) ? s + a : "";
  }

  /* ---- 跑道简称（跨马表「距离」列：草1200 / 泥1200 / 障1000 / AW1000） ---- */
  var SURF_SHORT = { "芝": "草", "ダ": "泥", "障": "障", "障害": "障", "AW": "AW" };   /* 数据口径 = 障，障害 兼容旧值 */
  function surfaceShort(v) { return SURF_SHORT[v] || ""; }

  /* ---- 马名 ----
   * 跨马场景页面可传 opts.nameText(en) 覆盖（比赛记录页的马名语言切换 NAME_VIEW：量尺与渲染必须同源）；
   * 缺省 = YJ.util.mainName(h)：日文名（剥生产国尾缀）→ 欧字名 → 母名の生年 → #id，
   *   与选马器/profile 同一口径（§64 收口；本模块 esc 仍自包含，只有马名链取 YJ.util，
   *   故 yj-util.js 必须先于本文件加载——全站页面与三个 verify stub 同序）；
   * 内嵌/明细场景传 opts.horse={id,name}（name 由后端产物给出）。 */
  function horseName(en, o) {
    if (typeof o.nameText === "function") return o.nameText(en);
    return YJ.util.mainName((en && en.h) || {});
  }
  function horseLink(id, name) {
    if (id == null || id === "") return esc(name);
    return '<a class="hjump" href="profile.html?horse=' + encodeURIComponent(id) + '" target="_blank" rel="noopener">' + esc(name) + '</a>';
  }
  /* 姓名显示层译名（maming-tongyi 字典）：未配置 / 未就绪 / 未命中 → 原样返回原文；
   * 只改展示，不碰数据原值与筛选/URL 内部值（见 front/public/person-names.js）。 */
  function pname(role, v) {
    if (v == null) return "";
    return (window.YJ && YJ.personNames && YJ.personNames.cn) ? YJ.personNames.cn(role, v) : String(v);
  }

  /* 本行（或本表）的馬名跳转：内嵌/明细走 opts.horse，跨马走 en.h */
  function rowHorse(en, o) {
    if (en && en.h) return horseLink(en.h.id, horseName(en, o));
    var h = o.horse;
    return h ? horseLink(h.id, h.name) : "";
  }
  function hasHorse(en, o) { return !!(en && en.h) || !!(o && o.horse); }

  /* ---- 马名语言切换按钮（.yj-name-toggle）HTML 单一出处 ----
   * 同款按钮三处重复（§69 收口）：本模块 theadHTML 的出走马列头 + 比赛记录页 mb 汇总行
   * + 日期统计页明细标题行；三处只差「定位类」与「列名文案」，结构与图标同源。
   * cls 空 → 只留基类；tip 空 → 整个 data-tip 属性不出（列头无 tooltip 的老行为）。 */
  function nameToggleHTML(label, tip, cls) {
    return '<button type="button" class="yj-name-toggle' + (cls ? " " + cls : "") + '"' +
      (tip ? ' data-tip="' + esc(tip) + '"' : "") + '>' +
      esc(label) + ' <span class="yj-name-ico">⇄</span></button>';
  }

  /* ---- 赛事列「显示标签」开关按钮（.yj-marks-toggle）HTML 单一出处 ----
   * 位置 = 赛事列头（PC 表）；mb 无列头 → 由页面把同一按钮挂到汇总行右侧（与 出走马 按钮并列）。
   * 图案用手写 SVG 价签，不用 emoji；开/关只靠 is-on 类（主色）与 aria-pressed 表达，文案不变。
   * tip 由本函数拼「当前状态」后缀 —— 调用方只给一句静态说明，避免每个页面各写一份状态文案。 */
  function marksToggleHTML(label, tip, cls) {
    var on = marksOn();
    var tp = (tip || "赛事条件标签") + "（" + (on ? "当前已显示，点击隐藏" : "当前已隐藏，点击显示") + "）";
    return '<button type="button" class="yj-marks-toggle' + (on ? " is-on" : "") + (cls ? " " + cls : "") +
      '" aria-pressed="' + (on ? "true" : "false") + '" data-tip="' + esc(tp) + '">' +
      esc(label) +
      '<svg class="yj-marks-ico" viewBox="0 0 16 16" width="11" height="11" fill="none" aria-hidden="true">' +
      '<path d="M2.6 2.6h4.9l6.2 6.2-4.9 4.9-6.2-6.2z" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/>' +
      '<circle cx="5.3" cy="5.3" r="1.05" fill="currentColor"/></svg></button>';
  }

  /* ---- 单元格类名（PC）：embed 与 lib 两套 padding；数字列加 tabular-nums ---- */
  var TC = "px-1 py-1.5 text-center tabular-nums whitespace-nowrap";
  var TT = "px-1 py-1.5 text-center whitespace-nowrap";
  var TCL = "px-[2px] py-1.5 text-center tabular-nums whitespace-nowrap";
  var TTL = "px-[2px] py-1.5 text-center whitespace-nowrap";

  /* ================= 列定义（全站比赛记录表格的唯一字段口径） =================
   * k      列键（BASE_COLS 基准列序按它引用；mb 行分组也用）
   * th     表头文案（i18n key，经 T() 翻译）；视图 th 表可给**字面量短标签**覆盖（如 lib 的「体重/赔率」）
   * flex   跨马表列宽注水时的「弹性文本列」标记（其余为数字/定长列）
   * cls    embed 表单元格类名；clsLib = lib 表单元格类名
   * pc(r,en,o)         → PC 单元格内 HTML（不含 <td> 包裹）
   * mbItem(r,en,o,lb)  → mb 卡片项 HTML（"" = 该项不出现；lb = 已解析的 mb 标签）
   * mbTop(r,en,o)      → mb 卡片顶部槽内 HTML（仅 date/race/horse/sexage/place 五列有）
   * mbLabel            mb 标签（i18n key；视图 mbLabel 表可给字面量覆盖）
   * min(ctx)           该列最小宽 px（仅 lib 列宽算法用；ctx = {fmt,page,txt,curFS,curTH,o}）
   * ======================================================================== */
  function mbi(label, val, o) {
    o = opt(o);
    if (val == null || val === "") return "";   /* 空值整项不出现（与老独立表 item() 同口径） */
    var wrap = o.wrap || "yj-mb-item";
    var inner = (label ? '<i>' + esc(label) + '：</i>' : '') +   /* label 对 raw 也生效（§101.2 後3F chip 需要标签；既有 raw 用点均无 label 或不在分组） */
      (o.raw ? val
        : '<b' + (o.cls ? ' class="' + o.cls + '"' : '') + '>' + val + '</b>' + (o.after || ""));
    return '<span class="' + wrap + '">' + inner + '</span>';
  }
  /* 该行是否未完走（无着顺行 → 整行淡化 / 时间着差显示「—」） */
  function isDnf(r) { return typeof r.結果 === "string"; }
  /* 馬身原值 → 展示文案：数字分数折成 ½/¾/1¼/1½/1¾/3½，四个具名级差走 i18n（鼻差/头差/颈差/大差）。
   * netkeiba 着差列口径 = **相对前一名**，1 着为空串（不是 0）→ 展示「—」，不臆造 0 马身。 */
  var FRAC = { "1/4": "¼", "1/2": "½", "3/4": "¾" };
  var MARGIN_NAMED = /^(ハナ|アタマ|クビ|大差|同着)$/;
  function marginText(v) {
    var s = String(v == null ? "" : v).trim();
    if (!s) return "";
    var zh = YJ.i18n.e("馬身", s);
    if (zh !== s) return zh;                       /* ハナ/アタマ/クビ/大差/同着 */
    var p = s.split("."), f = p[1];
    if (f == null) return FRAC[s] || s;            /* 纯分数 1/2 / 整数 1 */
    return (p[0] || "") + (FRAC[f] || f);          /* 1.1/4 → 1¼ */
  }
  function marginCell(r) {
    if (isDnf(r)) return "—";
    var raw = String(r.馬身 == null ? "" : r.馬身).trim();
    if (!raw) return "—";
    var txt = marginText(raw);
    /* 具名级差才挂释义（鼻差/头差/颈差/大差 字面不自明）；数字分数不加 title。
     * 用白名单判断而不是「译名≠原值」：`大差`/`同着` 的中文与原文同形，等值判断会漏掉释义。 */
    if (!MARGIN_NAMED.test(raw)) return esc(txt);
    return '<span title="' + esc(YJ.i18n.tip("馬身", raw)) + '">' + esc(txt) + "</span>";
  }
  /* 跑道+距离合并文案：草2200 / 泥1500 / 障1000 / AW1000 —— PC 表与 mb 卡片同一文案（用户定稿 §53.5） */
  function distText(r) { return surfaceShort(r.芝ダ) + num(r.距離); }

  var COL = {
    horse: {
      th: "馬名", flex: true, cls: TT, clsLib: TTL,
      mbLabel: "馬名",
      pc: function (r, en, o) { return rowHorse(en, o); },
      mbItem: function (r, en, o, lb) { return mbi(lb, rowHorse(en, o), { raw: true }); },
      mbTop: function (r, en, o) { return rowHorse(en, o); },
      min: function (ctx) { return ctx.page(function (en) { return horseName(en, ctx.o); }); }
    },
    sexage: {   /* 性齢：紧随馬名（§78 用户定稿）；当场比赛时点的 性+年齢（セ3），
                 * 非 basic 的登录 性別 —— 一匹马年内会从 セ2 变 セ3 */
      th: "性齢", cls: TC, clsLib: TCL, mbLabel: "性齢",
      pc: function (r) { return esc(sexAgeText(r)); },
      mbTop: function (r) { return esc(sexAgeText(r)); },   /* mb：卡片顶部「馬名」槽后的元信息槽 */
      min: function (ctx) { return ctx.fmt("牡10"); }        /* 牡/牝/セ + 两位数年齢上限 */
    },
    date: {
      th: "日付", cls: TC, clsLib: TCL,
      pc: function (r) { return esc(r.日付); },
      mbTop: function (r) { return esc(r.日付) + " " + esc(venueR(r)); },
      min: function (ctx) { return ctx.fmt("2026-08-30"); }
    },
    venue: {
      th: "場名", flex: true, cls: TC, clsLib: TTL,
      pc: function (r) { return esc(venueR(r)); },
      min: function (ctx) { return ctx.page(function (en) { return venueR(en.r); }); }
    },
    race: {
      th: "レース名", flex: true,
      cls: "px-1 py-1.5 text-center min-w-[80px] whitespace-normal", clsLib: TTL,
      pc: function (r) { return raceLink(r) + gradeBadge(r.格) + previewBadge(r) + marksChips(r); },
      mbItem: function (r, en, o, lb) {
        var g = gradeBadge(r.格), n = raceLink(r), mk = marksChips(r);
        if (!n) return g ? mbi(null, g + mk, { raw: true }) : (mk ? mbi(null, mk, { raw: true }) : "");
        return mbi(null, n, { cls: "yj-race", after: g + previewBadge(r) + mk });
      },
      mbTop: function (r) { return raceLink(r) + gradeBadge(r.格) + previewBadge(r) + marksChips(r); },
      min: function (ctx) { return ctx.page(function (en) { return raceMeasure(en, ctx); }); }
    },
    distMerged: {   /* 唯一的「距离」列：跑道+距离合并（草2200 / 泥1500 / 障1000 / AW1000）
                     * 用户定稿（§53.5）：不拆列，PC 表与 mb 卡片**同一文案**，不再有单独的「跑道」列 */
      th: "距離", flex: true, cls: TTL, clsLib: TTL,
      pc: function (r) { return distText(r); },
      mbItem: function (r) { var s = distText(r); return s ? mbi(null, s, { wrap: "yj-mb-item yj-mb-dist" }) : ""; },
      min: function (ctx) { return ctx.fmt("AW1200"); }
    },
    tenki: {
      th: "天候", flex: true, cls: TT, clsLib: TTL,
      mbLabel: "天候",
      pc: function (r) { return esc(r.天候 || ""); },
      mbItem: function (r, en, o, lb) { return r.天候 ? mbi(lb, esc(r.天候)) : ""; },
      min: function (ctx) { return ctx.page(function (en) { return en.r.天候; }); }
    },
    baba: {
      th: "馬場", flex: true, cls: TC, clsLib: TTL,
      mbLabel: "馬場",
      pc: function (r) { return esc(r.馬場 || ""); },
      mbItem: function (r, en, o, lb) { return r.馬場 ? mbi(lb, esc(r.馬場)) : ""; },
      min: function (ctx) { return ctx.page(function (en) { return en.r.馬場; }); }
    },
    waku: {
      th: "枠番", cls: TC, clsLib: TCL, mbLabel: "枠番",
      pc: function (r) { return num(r.枠番); },
      mbItem: function (r, en, o, lb) { return mbi(lb, num(r.枠番)); },
      min: function (ctx) { return ctx.fmt("18"); }
    },
    umaban: {
      th: "馬番", cls: TC, clsLib: TCL, mbLabel: "馬番",
      pc: function (r) { return num(r.馬番); },
      mbItem: function (r, en, o, lb) { return mbi(lb, num(r.馬番)); },
      min: function (ctx) { return ctx.fmt("18"); }
    },
    wakuban: {   /* 枠番+馬番 合并列（PC 表，2026-12-13 用户定稿）：由视图的 merge 把 waku/umaban 合成这一列，
                 * 位置取 枠番 的基准位置。**mb 卡片不走这一列**（BASE_LINES 仍列 waku/umaban，
                 * 由 COL 回落分开渲染）—— 用户明确「mb 端不用改」。 */
      th: "枠/马番", cls: TC, clsLib: TCL, mbLabel: "枠番/马番",
      pc: function (r) { return wakubanCell(r); },
      mbItem: function (r, en, o, lb) { return mbi(lb, wakubanCell(r), { raw: true }); },   /* 仅兜底：正常不会被 mb 取到 */
      min: function (ctx) { return Math.max(ctx.fmt("18"), 26) + 10; }   /* 色块 22 + 左右 padding 8 + 余量 */
    },
    tosu: {
      th: "頭数", cls: TC, clsLib: TCL, mbLabel: "頭数",
      pc: function (r) { return num(r.頭数); },
      mbItem: function (r, en, o, lb) { return mbi(lb, num(r.頭数)); },
      min: function (ctx) { return ctx.fmt("18"); }
    },
    kinryo: {
      th: "斤量", cls: TC, clsLib: TCL, mbLabel: "斤量",
      pc: function (r) { return num(r.斤量); },
      mbItem: function (r, en, o, lb) { return mbi(lb, num(r.斤量)); },
      min: function (ctx) { return ctx.fmt("60.0"); }
    },
    ninki: {
      th: "人気", cls: TC, clsLib: TTL, mbLabel: "人気",
      pc: function (r) { return ninkiBadge(r.人気); },
      mbItem: function (r, en, o, lb) { return mbi(lb, num(r.人気), { cls: ninkiMbCls(r.人気) }); },
      min: function (ctx) { return ctx.fmt("18"); }
    },
    place: {
      th: "着順", cls: TC, clsLib: TTL,
      pc: function (r) { return placeBadge(r.結果); },
      mbTop: function (r) { return placeBadge(r.結果); },
      min: function (ctx) { return ctx.fmt("18"); }
    },
    time: {
      th: "タイム", cls: TC, clsLib: TCL, mbLabel: "タイム",
      pc: function (r) { return isDnf(r) ? "—" : num(r.タイム); },
      mbItem: function (r, en, o, lb) { return mbi(lb, isDnf(r) ? "—" : num(r.タイム), { cls: "tm" }); },
      min: function (ctx) { return ctx.fmt("12:34.5"); }
    },
    chakusa: {
      th: "着差", cls: TT, clsLib: TTL, mbLabel: "着差",
      pc: function (r) { return isDnf(r) ? "—" : num(r.着差); },
      mbItem: function (r, en, o, lb) { return isDnf(r) ? "" : mbi(lb, num(r.着差), { cls: "diff" }); },
      min: function (ctx) { return ctx.fmt("±1.1"); }
    },
    margin: {
      /* 馬身 = 比赛页着差列原值（相对前一名，1着空）→ 展示列；着差（秒）口径保留但页面暂不展示 */
      th: "馬身", cls: TT, clsLib: TTL, mbLabel: "馬身",
      pc: function (r) { return marginCell(r); },
      mbItem: function (r, en, o, lb) { return isDnf(r) ? "" : mbi(lb, marginCell(r), { cls: "diff" }); },
      min: function (ctx) { return ctx.fmt("1¾"); }
    },
    agari: {
      th: "上り", cls: TC, clsLib: TCL, mbLabel: "上り",
      pc: function (r) { return agariBadge(r); },   /* 金银铜 → 人気/着順同款徽章（§100） */
      mbItem: function (r, en, o, lb) {
        var m = r.末脚;
        if (m !== "金" && m !== "银" && m !== "铜") return mbi(lb, num(r.上り));   /* 无 medal → 常规通道（label + <b> 值） */
        return mbi(lb, agariBadge(r), { raw: true });   /* 金银铜 → 徽章 chip 原样嵌入（label 照常，§100/§101.2） */
      },
      min: function (ctx) { return ctx.fmt("36.3") + 12; }   /* 徽章化：左右 padding 5×2 + 边框 1×2 */
    },
    bw: {
      th: "馬体重", cls: TC, clsLib: TCL, mbLabel: "馬体重",
      pc: function (r) { return esc(weightOf(r)); },
      mbItem: function (r, en, o, lb) { return mbi(lb, esc(weightOf(r))); },
      min: function (ctx) { return ctx.fmt("500(+20)"); }
    },
    odds: {
      th: "単勝", cls: TC, clsLib: TCL, mbLabel: "単勝",
      pc: function (r) { return num(r.単勝); },
      mbItem: function (r, en, o, lb) { return mbi(lb, num(r.単勝)); },
      min: function (ctx) { return ctx.fmt("100.11"); }
    },
    prize: {
      th: "賞金", cls: TC, clsLib: TCL, thSuffix: "(万円)", mbLabel: "賞金",
      pc: function (r) { return r.賞金 ? Math.round(r.賞金 / 10000).toLocaleString() : ""; },
      mbItem: function (r, en, o, lb) {
        return mbi(lb, r.賞金 ? Math.round(r.賞金 / 10000).toLocaleString() + "万" : "—");
      },
      min: function (ctx) { return ctx.fmt("90000"); }
    },
    jockey: {
      th: "騎手", flex: true, cls: TC, clsLib: TTL, mbLabel: "騎手",
      pc: function (r) { return esc(pname("jockey", r.騎手) || ""); },
      mbItem: function (r, en, o, lb) { var v = pname("jockey", r.騎手); return v ? mbi(lb, esc(v)) : ""; },
      min: function (ctx) { return ctx.page(function (en) { return pname("jockey", en.r.騎手); }); }
    },
    trainer: {
      th: "調教師", flex: true, cls: TC, clsLib: TTL, mbLabel: "調教師",
      pc: function (r) { return esc(pname("trainer", r.調教師) || ""); },
      mbItem: function (r, en, o, lb) { var v = pname("trainer", r.調教師); return v ? mbi(lb, esc(v)) : ""; },
      min: function (ctx) { return ctx.page(function (en) { return pname("trainer", en.r.調教師); }); }
    },
    /* 视频回放列（§185 / §186 / §187）：数据/按钮/播放浮层单一出处 = front/public/yj-video.js（YJ.video）。
     * 本模块只出壳；页面须在 race-rows.js 之前引入 yj-video.js（races.html / datechart.html 已接）。
     * §187：**编辑统一放编辑台「比赛记录批量编辑」**（草稿箱 + PAT 写 data/video_manual.json），
     *   正式页只读 → 该场无视频 / 数据未就绪 / YJ.video 缺席一律返回 ""（空态干净、不崩 stub）。
     * 数据契约 = docs/SCHEMA.md §10（键：race:<race_id> / slot:<日付>|<場名>|<R>；v2 每场 = 源数组）。 */
    video: {
      th: "動画", cls: TT, clsLib: TTL, mbLabel: "動画",
      pc: function (r) { return (window.YJ && YJ.video) ? YJ.video.cellHTML(r) : ""; },
      mbItem: function (r) {
        var h = (window.YJ && YJ.video) ? YJ.video.cellHTML(r) : "";
        return h ? mbi(null, h, { raw: true }) : "";
      },
      min: function (ctx) { return Math.max(ctx.fmt("回放") + 8, 34); }  /* §186.1 只图标：小电视 28px */
    }
  };

  /* ================= 字段基准（全站比赛记录表格的唯一字段与列序） =================
   * ★ 基准 = 比赛记录页（races.html）跨马主表 / mb 卡片 的字段与顺序（用户定稿，§53.5）。
   *   内嵌表（profile 下段）与日期统计明细 = 基准的**子集**：只通过 `hide` 清单隐藏字段，
   *   列序恒随基准（各视图**不再各写一份列清单**）→ 加列 / 调序 / 改列只改基准，各视图自动跟随。
   *   lib   = 基准全量（23 列 = 基准 24 − 已下线的 着差；§78 增 性齢、§101 上り 紧随着順、2026-12 增 馬身）
   *           2026-12-13：枠番+馬番 合并为 1 列（WAKU_MERGE）→ PC 实际 22 列，mb 卡片仍分开显示
   *   embed = 隐藏 天候/頭数/着差/賠率 → 18 列（§159 全站统一：profile 内嵌 / datechart 明细都展示
   *     枠番/馬番——datechart.json 短键产物已同步补 wk/ub 字段；
   *     opts.horse 时含馬名，否则 17 列、
   *     性齢 为首列；§78.1 用户要求 profile 下段/datechart 明细也展示 性齢，
   *     datechart 短键产物已同步补 sx/ya 字段 → 不再有空列问题；§101 上り 解禁 → profile 内嵌/明细展示）
   * 视图差异只允许两处：① hide 隐藏清单（**仅作用于 PC 表格**）② th/mbLabel 短标签覆盖。
   *   §164：mb 卡片行分组全站同一（两视图共用 BASE_LINES）；
   *   §165 用户定稿：mb 卡片**全字段**展示——明细 mb 卡与比赛记录零差别（「都没啥区别就别藏了」），
   *   hide 不再作用于 mb 分组行（mbCardHTML.pick 恒可 COL 回落；datechart 产物 33 键同步补 天候/頭数/着差/単勝）。 */
  var BASE_TOP = ["date", "name", "sexage", "place"];   /* mb 顶部槽；"name" = 名称槽，见 mbCardHTML；
                                                         * sexage = 馬名槽后的元信息槽（§78；embed 视图也展示，§78.1） */
  var BASE_LINES = [
    ["race", "distMerged", "tenki", "baba"],
    ["time", "margin", "agari"],
    ["waku", "umaban", "tosu", "kinryo", "ninki"],
    [{ k: "bw", label: "体重" }, { k: "odds", label: "赔率" }, "prize"],
    ["jockey", "trainer", "video"]
  ];
  /* 基准列序（24 列，§78 增 性齢 紧随馬名、§101 上り 紧随着順、§185 末位增 動画、2026-12 增 馬身）：馬名 → 性齢 → 日付 → 場名 → レース名 → 距離 → 天候 → 馬場 →
     枠番 → 馬番 → 頭数 → 斤量 → 人気 → 着順 → 上り → タイム → 馬身 → 体重 → 賠率 → 賞金 → 騎手 → 調教師 → 動画
     （着差（秒）仍在基准里、仍在数据里，但列在 OFF_COLS → 页面暂不展示，见该常量注释） */
  var BASE_COLS = ["horse", "sexage", "date", "venue", "race", "distMerged", "tenki", "baba", "waku", "umaban", "tosu",
                   "kinryo", "ninki", "place", "agari", "time", "margin", "bw", "odds", "prize", "jockey", "trainer", "video"];
  /* 暂时下线的列（2026-12 用户定稿「着差先不展示，换成馬身」）：列定义与数据**都保留**，
   * 只是不通向 PC 表与 mb 卡片 —— 想恢复删掉这一项即可（不是删列）。 */
  var OFF_COLS = ["chakusa"];

  /* 枠番+馬番 → 单列合并块（2026-12-13 用户定稿）：两个 PC 视图都挂；想只保留一列，
   * 把该视图的 merge 去掉即可（mb 卡片本来就不受影响）。 */
  var WAKU_MERGE = { from: ["waku", "umaban"], k: "wakuban" };

  var VIEWS = {
    embed: {
      thCls: "px-1 py-2 text-center text-[11.5px] font-semibold whitespace-nowrap tracking-[.5px]",
      hide: ["tenki", "tosu", "chakusa", "odds", "margin"],   /* §159 枠番/馬番 解禁（profile 内嵌/datechart 明细统一展示）
                                                              * 2026-12：馬身 只进比赛记录页主表（lib），内嵌/明细保持 18 列不变 */
      onlyIfHorse: ["horse"],              /* 无馬名上下文（profile 下段单马）时整列不出现 */
      merge: WAKU_MERGE,                   /* 枠番+馬番 → 合并块（2026-12-13 用户定稿，PC 表统一） */
      th: {}, mbLabel: {},
      /* §164/§165：mb 卡片与 lib 同一基准分组且全字段展示（hide 仅作用于本视图 PC 表格） */
      mbLines: BASE_LINES
    },
    lib: {
      thCls: "px-[2px] py-2 text-center text-[10px] font-semibold whitespace-nowrap tracking-[.5px]",
      hide: [], onlyIfHorse: [],
      merge: WAKU_MERGE,
      th: { horse: "出走马 ⇄", bw: "体重", odds: "赔率" },
      mbLabel: { bw: "体重", odds: "赔率" },
      mbLines: BASE_LINES
    }
  };
  /* 解析视图 → 已就绪的列项数组：基准列序 − hide 清单（− 无馬名上下文时的馬名列）。
   * 表头/标签覆盖来自视图；列本身的行为/量宽来自 COL（字段口径单一出处）。
   * merge（可选）= { from:[列键…], k:合并列键 }：组内首列的位置换成合并列，其余列跳过；
   *   **只作用于 PC 表** —— mb 分组行仍按 BASE_LINES 里的原列键走 COL 回落（分开显示）。 */
  function cols(viewName, o) {
    var V = VIEWS[viewName];
    if (!V) throw new Error("race-rows: 未知视图 " + viewName);
    o = opt(o);
    var out = [];
    BASE_COLS.forEach(function (k0) {
      var k = k0;
      if (V.merge) {
        var mi = V.merge.from.indexOf(k0);
        if (mi > 0) return;                  /* 组内后续列：已被合并列吃掉 */
        if (mi === 0) k = V.merge.k;         /* 组首列：原位换成合并列 */
      }
      if (V.hide.indexOf(k0) >= 0) return;
      if (OFF_COLS.indexOf(k) >= 0) return;
      if (V.onlyIfHorse.indexOf(k0) >= 0 && !hasHorse(null, o)) return;
      var c = COL[k];
      if (!c) throw new Error("race-rows: 未知列 " + k);
      var th = V.th[k] != null ? V.th[k] : (c.thSuffix ? T(c.th) + c.thSuffix : T(c.th));
      out.push({
        k: k, def: c, th: th, thm: th, flex: !!c.flex,
        cls: viewName === "lib" ? (c.clsLib || c.cls) : c.cls,
        mbLabel: V.mbLabel[k] != null ? V.mbLabel[k] : (c.mbLabel ? T(c.mbLabel) : ""),
        pc: c.pc, mbItem: c.mbItem, mbTop: c.mbTop, min: c.min
      });
    });
    return out;
  }
  function viewLines(viewName) { return VIEWS[viewName].mbLines; }

  /* 跨马表量宽：赛事名文本 + 级徽章额外宽（margin-left 6 + 徽章左右 padding；随档位放大）
   * 文本走 raceNameText（去冗余等级尾缀）——量尺与渲染必须共用同一来源，否则列宽失真。
   * ctx（由页面提供）= { fmt:固定列宽函数, page:页内最长内容宽函数, txt:DOM 精量, curFS, curTH, o } */
  function raceMeasure(en, ctx) {
    var r = (en && en.r) || en || {};
    var gk = r.格 && G[r.格];
    var pad = (ctx.curFS >= 13.5) ? 8 : 7;
    /* 速览徽章也参与量宽：否则带徽章的行会把赛事名列挤宽（与表头/其它行不齐） */
    var pv = (r.速览 === "sp") ? (ctx.txt("速览", ctx.curTH + 1) + 6 + 12) : 0;
    /* 条件标签同样参与量宽（仅在开关打开时非 0）：否则标签会把赛事列挤出计算的列宽 */
    var mk = marksWidth(r, ctx);
    return { t: raceNameText(r), x: (gk ? (ctx.txt(GLABEL[r.格], ctx.curTH + 1) + 6 + pad * 2) : 0) + pv + mk };
  }

  /* ================= 渲染器（表头 / 行 / mb 卡片，三态共用） ================= */
  function theadHTML(setName, o) {
    o = opt(o);
    var S = VIEWS[setName];
    var cells = cols(setName, o).map(function (e) {
      var label = e.th;
      if (o.nameToggle && e.k === "horse") {   /* 出走马列头 = 马名语言切换按钮（比赛记录页专属交互） */
        label = nameToggleHTML(e.th.replace(/\s*⇄\s*$/, ""), o.nameTip, "");
      } else if (o.marksToggle && e.k === "race") {   /* 赛事列头 = 条件标签显隐按钮（默认关） */
        label = marksToggleHTML(e.th, o.marksTip, "");
      } else {
        label = esc(label);
      }
      return '<th class="' + S.thCls + '">' + label + '</th>';
    }).join("");
    return '<thead><tr class="border-b border-border bg-muted/40">' + cells + '</tr></thead>';
  }

  function rowHTML(setName, r, en, o) {
    o = opt(o);
    var dnf = isDnf(r);
    var cells = cols(setName, o).map(function (e) {
      return '<td class="' + e.cls + '">' + (e.pc ? e.pc(r, en, o) : "") + '</td>';
    }).join("");
    return '<tr class="border-b border-border last:border-b-0' + (dnf ? " text-muted-foreground" : "") + '">' + cells + '</tr>';
  }

  /* mb 卡片：顶部三槽（日期+场地 / 名称槽 / 着顺）+ 分组行；未完走整卡淡化。
   * 名称槽（BASE_TOP 的 "name"）= 馬名（基准首列）；当前视图没有馬名列时（profile 下段单马）
   * 退回赛事名，且该列在分组行里自动跳过（同一信息不重复出现）。
   * 分组行按列键取列定义：本视图 PC 列里没有的列键（如 embed 把距离并入后的 distMerged）
   * 直接回落 COL 表 → mb 分组与 PC 列集彼此独立，不要求一一对应。 */
  var MB_SLOT = { date: "yj-mb-date", race: "yj-mb-race", horse: "yj-mb-race", sexage: "yj-mb-sexage", place: "yj-mb-place" };
  function mbCardHTML(setName, r, en, o) {
    o = opt(o);
    var byKey = {};
    cols(setName, o).forEach(function (e) { byKey[e.k] = e; });
    var pick = function (k) {
      /* §164 共用分组 + §165 mb 全字段：分组行不再看视图 hide（hide 只作用于 PC 表）——
       * 回落 COL 是唯一通道（distMerged 等并入键、以及 embed 隐藏的 天候/頭数/着差/単勝 都走这里） */
      if (byKey[k]) return byKey[k];
      if (OFF_COLS.indexOf(k) >= 0) return null;   /* 下线列不走 COL 回落（否则 mb 卡片会把它显示回来） */
      var c = COL[k];
      if (!c) return null;
      return (byKey[k] = { k: k, def: c, thm: "", mbLabel: c.mbLabel ? T(c.mbLabel) : "", mbItem: c.mbItem, mbTop: c.mbTop });
    };
    var consumed = null;   /* 被名称槽用掉的列键 → 分组行里跳过 */
    var top = BASE_TOP.map(function (k) {
      var e;
      if (k === "name") {
        e = byKey.horse || byKey.race;         /* 馬名优先（基准首列）；无馬名上下文退回赛事名 */
        consumed = e ? e.k : null;
      } else {
        /* 顶部槽只认**本视图 PC 列集里存在**的列（date/place 恒在；sexage 在 embed 被隐藏 → 槽自动消失，
         * 不走 pick 的 COL 回落 —— 回落会让 embed mb 卡片渲染出视图已隐藏的列，§78） */
        e = byKey[k];
      }
      if (!e || !e.mbTop) return "";
      return '<span class="' + (MB_SLOT[e.k] || "yj-mb-race") + '">' + e.mbTop(r, en, o) + '</span>';
    }).join("");
    var lines = viewLines(setName).map(function (group) {
      var items = group.map(function (spec) {
        var k = (typeof spec === "string") ? spec : spec.k;
        if (k === consumed) return "";
        var e = pick(k);
        if (!e || !e.mbItem) return "";
        var lb = (typeof spec === "object" && spec.label != null) ? spec.label : e.mbLabel;   /* 行内标签覆盖（lib 的 体重/赔率） */
        return e.mbItem(r, en, o, lb) || "";
      }).join("");
      return items ? '<div class="yj-mb-line">' + items + '</div>' : "";
    }).join("");
    return '<div class="yj-mb' + (isDnf(r) ? " dnf" : "") + '">' +
      '<div class="yj-mb-top">' + top + '</div>' + lines + '</div>';
  }

  function mbListHTML(rows, o) {
    o = opt(o);
    return '<div id="yj-mb-list" class="rounded-[10px] border border-border bg-card' + (o.cls ? " " + o.cls : "") + '">' + rows + '</div>';
  }

  /* 内嵌表壳（表头 + 表体）：比赛记录页内嵌 / profile 下段 / 日期统计明细 同一份 */
  function embedTableHTML(rows, o) {
    o = opt(o);
    return '<div class="overflow-x-auto rounded-[10px] border border-border bg-card' + (o.cls ? " " + o.cls : "") + '">' +
      '<table class="w-full border-collapse text-[12.5px]">' +
      theadHTML("embed", o) +
      '<tbody>' + rows + '</tbody>' +
      '</table>' +
    '</div>';
  }

  /* 兼容别名（历史调用点语义不变） */
  function rowEmbedHTML(r, o) { return rowHTML("embed", r, null, o); }
  function rowEmbedMbHTML(r, o) { return mbCardHTML("embed", r, null, o); }
  function rowLibHTML(en, o) { return rowHTML("lib", en.r, en, o); }
  function rowLibMbHTML(en, o) { return mbCardHTML("lib", en.r, en, o); }
  function libTheadHTML(o) { return theadHTML("lib", o); }

  return {
    esc: esc, GRADE: GRADE, G: G, GLABEL: GLABEL, PLACE_BG: PLACE_BG,
    gradeBadge: gradeBadge, placeBadge: placeBadge, previewBadge: previewBadge,
    ninkiBadge: ninkiBadge, ninkiMbCls: ninkiMbCls,
    raceNameText: raceNameText, venueR: venueR, surfaceShort: surfaceShort,
    weight: weight, weightOf: weightOf, horseLink: horseLink,
    nameToggleHTML: nameToggleHTML,
    marksToggleHTML: marksToggleHTML, marksOn: marksOn, setMarks: setMarks,
    cols: cols, raceMeasure: raceMeasure,
    theadHTML: theadHTML, rowHTML: rowHTML, mbCardHTML: mbCardHTML, mbListHTML: mbListHTML,
    embedTableHTML: embedTableHTML,
    rowEmbedHTML: rowEmbedHTML, rowEmbedMbHTML: rowEmbedMbHTML,
    rowLibHTML: rowLibHTML, rowLibMbHTML: rowLibMbHTML, libTheadHTML: libTheadHTML
  };
})();
