/* 日期图 · 正式数据版 冒烟断言（Node stub DOM，不动浏览器；挂 run_update --ci/--check 与 CI 门禁）
 * 三段验证：
 *   [A] data/datechart.json 产物断言：字段同构性（29 键契约）、着顺段位合法、排序稳定
 *   [B] 产物 ↔ data/races 源数据 1:1 对账（独立第二实现，防 build 脚本单点 bug）
 *   [C] 页面冒烟（stub DOM + stub fetch 加载真实产物）：四口径 KPI / 场地范围 JRA·NAR·海外
 *       多选（默认 JRA）/ 日期选择器（Element 风格 日/周/月/年 面板）/ 点格下钻 / 周高亮（含跨月周
 *       补真实邻月日：邻月格灰显 M/D、不套 win/run 底色但数据照出）/
 *       年月卡 / 内嵌比赛表同款明细（PC 18 列 = 基准字段子集 + mb 软分行卡片），期望值全部从源数据独立重算
 * 用法: node scripts/datechart/verify_datechart.cjs */
"use strict";
const fs = require("fs");
const path = require("path");
const ROOT = path.join(__dirname, "..", "..");
const html = fs.readFileSync(path.join(ROOT, "front", "pages", "datechart.html"), "utf8");
const code = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).join("\n");

let fails = 0, passes = 0;
function ok(cond, msg) {
  if (cond) { passes++; console.log("  ok  " + msg); }
  else { fails++; console.log("  FAIL " + msg); }
}
const esc = s => String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, ">");

/* ═══════════ [A] 产物断言 ═══════════ */
const product = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "datechart.json"), "utf8"));
const RUNS = product.runs || [];
const EXPECTED_KEYS = ["d", "id", "h", "hc", "sx", "ya", "rid", "r", "g", "v", "R", "hs", "dist", "s", "p", "pr", "vt", "bk", "tn", "wk", "ub", "ki", "nk", "tm", "ts", "cs", "od", "ag", "ms", "bw", "dz", "jk", "tr"];
const DNF_SET = new Set(["中止", "取消", "除外", "失格"]);
const SURF_SET = new Set(["芝", "ダ", "障", "障害", "AW"]);   /* 存放口径 = 障（racelib 归一），障害 兼容旧值 */
const VT_SET = new Set(["中央", "地方", "海外"]);
const TROPHY_G = new Set(["GI", "GII", "GIII", "JGI", "JGII", "JGIII", "JpnI", "JpnII", "JpnIII"]);   /* 重赏口径同 races.html（L/OP 不算；障害重赏 2026-10 起计入） */

console.log("[A] data/datechart.json 产物断言");
{
  const st = (product.meta && product.meta.stats) || {};
  ok(RUNS.length > 0 && st.runs === RUNS.length, "meta.stats.runs = " + st.runs + " 与 runs[] 长度一致");
  ok(st.horses === new Set(RUNS.map(r => r.id)).size, "meta.stats.horses = " + st.horses);
  ok(st.wins === RUNS.filter(r => r.p === 1).length, "meta.stats.wins = " + st.wins);
  ok(st.trophy_wins === RUNS.filter(r => r.p === 1 && TROPHY_G.has(r.g)).length, "meta.stats.trophy_wins = " + st.trophy_wins + "（🏆 口径）");
  ok(st.prize_total === RUNS.reduce((a, r) => a + r.pr, 0), "meta.stats.prize_total = " + st.prize_total.toLocaleString() + " 円");
  ok(st.first_date === RUNS[0].d && st.last_date === RUNS[RUNS.length - 1].d, "first/last_date = " + st.first_date + " ~ " + st.last_date);
}
/* 数据末月/末日从产物推导（勿硬编码：数据推进到新月份即过期，2026-10 实测踩坑） */
const LAST_D = RUNS.length ? RUNS[RUNS.length - 1].d : "";
const LAST_MONTH = LAST_D.slice(0, 7);                                   // "2026-10"
const LAST_MONTH_CN = Number(LAST_MONTH.slice(0, 4)) + "年" + Number(LAST_MONTH.slice(5, 7)) + "月";  // "2026年10月"
const FIRST_D = RUNS.length ? RUNS[0].d : "";
const FIRST_MONTH = FIRST_D.slice(0, 7);
/* §183：页面锚点 = 当前自然月（Asia/Shanghai），与 datechart.html 的 todayParts() 同源。
 * 数据首/末月仍从产物派生，只用于「回最新」与步进边界断言；当前月无数据是合法状态，不报错。 */
const TODAY = (function () {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit"
  }).formatToParts(new Date());
  const o = {};
  for (const p of parts) if (p.type !== "literal") o[p.type] = p.value;
  return { y: +o.year, m: +o.month, d: +o.day };
})();
const TODAY_YM = TODAY.y + "-" + String(TODAY.m).padStart(2, "0");
let badKeys = 0, badField = 0, badSort = 0;
const rawOk = v => v === "" || typeof v === "number" || typeof v === "string";   // ki/nk/bw 原样透传（斤量可 55.5/"121lb"）
for (let i = 0; i < RUNS.length; i++) {
  const r = RUNS[i];
  const keys = Object.keys(r);
  if (keys.length !== EXPECTED_KEYS.length || !EXPECTED_KEYS.every(k => keys.includes(k))) badKeys++;
  if (!(typeof r.d === "string" && /^\d{4}-\d{2}-\d{2}$/.test(r.d))) badField++;
  if (!Number.isInteger(r.id)) badField++;
  if (!(typeof r.h === "string" && r.h)) badField++;
  if (!(typeof r.r === "string" && typeof r.g === "string" && typeof r.v === "string")) badField++;
  if (!(Number.isInteger(r.R) || typeof r.R === "string")) badField++;
  if (!(Number.isInteger(r.dist) || r.dist === "")) badField++;
  if (!SURF_SET.has(r.s)) badField++;
  if (!(Number.isInteger(r.p) ? (r.p >= 1 && r.p <= 18) : (typeof r.p === "string" && DNF_SET.has(r.p)))) badField++;
  if (!(Number.isInteger(r.pr) && r.pr >= 0)) badField++;
  if (!VT_SET.has(r.vt)) badField++;
  if (!(typeof r.bk === "string" && typeof r.tm === "string" && typeof r.dz === "string" && typeof r.hs === "string")) badField++;
  if (!(typeof r.jk === "string" && typeof r.tr === "string")) badField++;
  if (!(rawOk(r.ki) && rawOk(r.nk) && rawOk(r.bw) && rawOk(r.wk) && rawOk(r.ub))) badField++;
  if (!(typeof r.tn === "string" && typeof r.cs === "string" && rawOk(r.ts) && rawOk(r.od))) badField++;   /* tn/cs 字符串、ts/od 原样透传（§165 mb 全字段） */
  if (!(typeof r.hc === "string")) badField++;      /* hc = 中文名（切换马名用；无=空串） */
  if (!(typeof r.sx === "string") || !rawOk(r.ya)) badField++;   /* sx/ya = 性齢（明细列；ya int/str 原样） */
  if (!rawOk(r.rid)) badField++;                    /* rid = netkeiba 赛事 id（''=台账等无 id） */
  if (i && (RUNS[i - 1].d > r.d || (RUNS[i - 1].d === r.d && String(RUNS[i - 1].id) > String(r.id)))) badSort++;
}
ok(badKeys === 0, "字段同构：全部 " + RUNS.length + " 条恰为 " + EXPECTED_KEYS.length + " 键");
ok(badField === 0, "字段类型：d 格式 / id int / h 非空 / s∈芝·ダ·障·AW / p 着顺段位 / vt∈中央·地方·海外 / 明细字段齐全");
ok(badSort === 0, "排序：按 d → id → R 升序");

/* ═══════════ [B] 产物 ↔ 源数据 1:1 对账（独立第二实现） ═══════════ */
const basic = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "basic.json"), "utf8"));
const raw = v => (v == null ? "" : v);
const src = [];   // 直接从 data/races 重算的期望记录
for (const h of basic.horses) {
  if (!h.races_file) continue;
  let arr = [];
  try {
    const d = JSON.parse(fs.readFileSync(path.join(ROOT, h.races_file), "utf8"));
    arr = Array.isArray(d) ? d : (d.races || []);
  } catch (e) { continue; }
  /* 速览记录（`速览: "sp"`，SP 结果页当天先落）不进日期图（同 build_datechart.py 的
   * artifacts.records_of(calc=True)）→ 期望侧同口径剔除，否则「1:1 对账」会天天报差异。 */
  arr = arr.filter(r => String(r["速览"] || "") !== "sp");
  for (const r of arr) {
    const d = String(r["日付"] || "");
    if (!d) continue;
    const res = r["結果"];
    const p = typeof res === "number" ? res
      : (/^\d+$/.test(String(res || "").trim()) ? parseInt(res, 10) : String(res || "").trim());
    const pr = typeof r["賞金"] === "number" ? r["賞金"]
      : (String(r["賞金"] || "").trim() && !isNaN(Number(r["賞金"])) ? Math.round(Number(r["賞金"])) : 0);
    src.push({
      d,
      id: h.id,
      h: h["馬名"] || r["出走馬名"] || h["欧字馬名"] || "",
      hc: h["香港馬名"] || h["自译馬名"] || "",
      sx: String(r["性"] || ""),
      ya: raw(r["年齢"]),
      rid: raw(r["race_id"]),
      r: String(r["レース名"] || ""),
      g: String(r["格"] || ""),
      v: String(r["場名"] || ""),
      R: r["R"] == null || r["R"] === "" ? "" : r["R"],
      hs: String(r["発走"] || ""),
      dist: typeof r["距離"] === "number" ? r["距離"] : "",
      s: String(r["芝ダ"] || ""),
      p,
      pr,
      vt: String(r["venue_type"] || ""),
      bk: String(r["馬場"] || ""),
      tn: String(r["天候"] || ""),
      wk: raw(r["枠番"]),
      ub: raw(r["馬番"]),
      ki: raw(r["斤量"]),
      nk: raw(r["人気"]),
      tm: String(r["タイム"] || ""),
      ts: raw(r["頭数"]),
      cs: String(r["着差"] || ""),
      od: raw(r["単勝"]),
      ag: String(r["上り"] || ""),
      ms: String(r["末脚"] || ""),   /* 末脚 金/银/铜（後3F 徽章配色判断，§100/§101） */
      bw: raw(r["馬体重"]),
      dz: String(r["増減"] || ""),
      jk: String(r["騎手"] || ""),
      tr: String(r["調教師"] || ""),
    });
  }
}
src.sort((a, b) => a.d < b.d ? -1 : a.d > b.d ? 1 : String(a.id) < String(b.id) ? -1 : String(a.id) > String(b.id) ? 1 : String(a.R) < String(b.R) ? -1 : 1);

console.log("[B] 产物 ↔ data/races 源数据 1:1 对账");
ok(src.length === RUNS.length, "总条数：产物 " + RUNS.length + " = 源 " + src.length);
let diffCnt = 0, diffSample = "";
const n = Math.min(src.length, RUNS.length);
for (let i = 0; i < n; i++) {
  for (const k of EXPECTED_KEYS) {
    if (String(src[i][k]) !== String(RUNS[i][k])) {
      diffCnt++;
      if (!diffSample) diffSample = "#" + i + " " + k + ": 产物=" + JSON.stringify(RUNS[i][k]) + " 源=" + JSON.stringify(src[i][k]);
    }
  }
}
ok(diffCnt === 0, "逐条 " + EXPECTED_KEYS.length + " 字段全等" + (diffSample ? "（首例差异: " + diffSample + "）" : ""));
ok(src.reduce((a, r) => a + r.pr, 0) === RUNS.reduce((a, r) => a + r.pr, 0), "赏金合计一致（円）");
ok(src.filter(r => r.p === 1).length === RUNS.filter(r => r.p === 1).length, "一着数一致");
ok(src.filter(r => r.p === 1 && TROPHY_G.has(r.g)).length === RUNS.filter(r => r.p === 1 && TROPHY_G.has(r.g)).length, "🏆 重赏徽章胜数一致");
ok(src.filter(r => typeof r.p === "string").length === RUNS.filter(r => typeof r.p === "string").length, "未完走（字符串着顺）条数一致 = " + RUNS.filter(r => typeof r.p === "string").length);

/* ═══════════ [C] 页面冒烟（stub DOM + 真实产物；期望值从源数据独立重算） ═══════════ */
/* ---- 最小 DOM stub ---- */
const els = {};
function el(id) {
  return {
    id, _html: "", text: "", attrs: {}, handlers: {}, value: "", style: {},
    set innerHTML(v) { this._html = String(v); }, get innerHTML() { return this._html; },
    set textContent(v) { this.text = String(v); }, get textContent() { return this.text; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
    addEventListener(t, f) { (this.handlers[t] = this.handlers[t] || []).push(f); },
    closest() { return null; },
    querySelectorAll() { return []; },
    getBoundingClientRect() { return { left: 0, right: 0, top: 0, bottom: 0, width: 0, height: 0 }; },
    /* 页面 render/fadeIn 等用到 classList（2026-10-31 补：页面演进引入后 stub 缺失 → render 中途抛错、明细全空） */
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
  };
}
global.document = {
  _handlers: {},
  getElementById(id) { return els[id] || (els[id] = el(id)); },
  querySelectorAll() { return []; },
  addEventListener(t, f) { (this._handlers[t] = this._handlers[t] || []).push(f); },
};
global.window = global;
global.location = { href: "", search: "", pathname: "/pages/datechart.html", replace() {} };   /* 补全：页面「独立打开=自动回壳」分支（§82.13）要读 search/pathname 并调 replace */
global.YJ = { i18n: {
  t(k) { return ({ "日付":"日期", "馬名":"马名", "性齢":"性龄", "レース名":"赛事", "場名":"场地", "距離":"距离", "芝ダ":"跑道", "着順":"着顺", "賞金":"赏金", "馬場":"马场", "斤量":"负磅", "人気":"人气", "タイム":"时间", "馬体重":"马体重", "騎手":"骑手", "調教師":"调教师" })[k] || k; },
  e(k, v) { return ({ 芝:"草地", ダ:"泥地", 障害:"障碍", AW:"全天候" })[v] || v; },
} };
global.YJ_DATA = { url(p) { return "data/" + p; } };
/* 页面已把「比赛行/徽章渲染」下沉到共享模块 front/public/race-rows.js（与比赛页同一份代码，
 * 见 docs/DESIGN.md §42）；§48 后页面还依赖 yj-util.js 的 YJ.util.esc（页内薄别名）。
 * 浏览器里它们先于页面脚本加载，stub 环境须保持同样顺序（yj-util → race-rows），
 * 否则页面脚本取不到 YJ.raceRows / YJ.util。 */
/* race-rows.js 已改读 window.YJ_GRADE、页面 GRADED 由徽章类派生
 * → stub 环境须先注入与浏览器一致的 YJ_SITE / YJ_GRADE（node 侧 fs 读 config 两个 JSON）。 */
const _sireCfg = JSON.parse(fs.readFileSync(path.join(ROOT, "config", "sire.json"), "utf8"));
const _gradeCfg = JSON.parse(fs.readFileSync(path.join(ROOT, "config", "grade-table.json"), "utf8"));
window.YJ_SITE = _sireCfg.site || {};
window.YJ_GRADE = _gradeCfg.GRADE || {};
eval(fs.readFileSync(path.join(ROOT, "front", "public", "yj-util.js"), "utf8"));
eval(fs.readFileSync(path.join(ROOT, "front", "public", "race-rows.js"), "utf8"));
/* 页面 init 已改走 YJ.cache.fetch('datechart')：node 无 caches → 控制器自动降级直连 fetch stub */
eval(fs.readFileSync(path.join(ROOT, "front", "public", "yj-cache.js"), "utf8"));
/* 2026-12-16 起页面 init 等 YJ.personNames.ready() → stub 同浏览器顺序补加载（未配置/失败也 resolve） */
eval(fs.readFileSync(path.join(ROOT, "front", "public", "person-names.js"), "utf8"));
global.fetch = function (url) {
  const txt = fs.readFileSync(path.join(ROOT, String(url)), "utf8");
  return Promise.resolve({ ok: true, json() { return Promise.resolve(JSON.parse(txt)); } });
};

eval(code);   /* 执行页面脚本（strict eval 作用域隔离，仅驱动 stub DOM） */

/* 源数据独立聚合工具（全部从 src 算，不读产物；VT 镜像页面 st.vts 场地范围） */
let VT = new Set(["中央"]);                       // 页面默认只统计 JRA（中央）
const scope = arr => arr.filter(r => VT.has(r.vt));
const pad2 = x => (x < 10 ? "0" + x : "" + x);
const sMonth = ym => scope(src.filter(r => r.d.slice(0, 7) === ym));
const sYear = y => scope(src.filter(r => r.d.slice(0, 4) === String(y)));
const sDay = ds => scope(src.filter(r => r.d === ds));
function isoWeek(ds) {   /* 与页面同法的独立实现 */
  const dt = new Date(ds + "T00:00:00");
  let d = new Date(Date.UTC(dt.getFullYear(), dt.getMonth(), dt.getDate()));
  d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7) + 3);
  const isoY = d.getUTCFullYear();
  let f = new Date(Date.UTC(isoY, 0, 4));
  f.setUTCDate(f.getUTCDate() - ((f.getUTCDay() + 6) % 7) + 3);
  return { y: isoY, w: 1 + Math.round((d - f) / 604800000) };
}
const sWeek = (y, w) => scope(src.filter(r => { const q = isoWeek(r.d); return q.y === y && q.w === w; }));
const man = pr => {                                     /* 同页面 manYen：≥1亿 转「x亿x万」 */
  if (!pr) return "";
  if (pr >= 1e8){
    const oku = Math.floor(pr / 1e8), m = Math.floor((pr % 1e8) / 10000);
    return oku + "亿" + (m ? m.toLocaleString() + "万" : "");
  }
  return Math.round(pr / 10000).toLocaleString() + "万";
};
const kpiOf = (label, khtml) => {
  const m = String(khtml).match(new RegExp('k">' + label + '</div><div class="v(?: hi| dim)?">([\\s\\S]*?)</div>'));
  return m ? m[1] : null;
};
/* 未出走（取消/除外）＝未出闸：不计出走、不进通算战绩后四段、不计赏金/胜场
 * （与 datechart.html statsOf、stats.html starts()、races.html 模块 34 同口径） */
const NR_SET = new Set(["取消", "除外"]);
const starts = arr => arr.filter(r => !NR_SET.has(String(r.p)));
const slot4 = p => (typeof p === "number" ? (p >= 1 && p <= 3 ? p - 1 : 3) : 3);
const br4 = arr => { const b = [0, 0, 0, 0]; starts(arr).forEach(r => b[slot4(r.p)]++); return b; };
/* 页面括号 = 四段 [1着, 2着, 3着, 着外]（§76 去掉首位出走段）；四段之和恒等于出走（starts(arr).length） */
const winsOf = arr => starts(arr).filter(r => r.p === 1).length;
const trophyOf = arr => starts(arr).filter(r => r.p === 1 && TROPHY_G.has(r.g)).length;
const prizeOf = arr => starts(arr).reduce((a, r) => a + r.pr, 0);
const seg = ev => els["seg"].handlers.click[0].call(els["seg"], { target: { closest: () => ({ getAttribute: () => ev }) } });
const vseg = ev => els["vseg"].handlers.click[0].call(els["vseg"], { target: { closest: () => ({ getAttribute: () => ev, setAttribute: (k, v) => {} }) } });
const dpTrigger = () => els["dpTrigger"].handlers.click[0].call(els["dpTrigger"]);
const dpClick = attr => els["dpPanel"].handlers.click[0].call(els["dpPanel"], { target: { closest: sel => sel === "[" + attr.name + "]" ? { getAttribute: () => attr.v } : null } });
const calClick = attr => els["cal"].handlers.click[0].call(els["cal"], {
  target: { closest: sel => sel === "[" + attr.name + "]" ? { getAttribute: () => attr.v } : null }
});
const weekdayCn = ds => "日一二三四五六"[new Date(ds + "T00:00:00").getDay()];

setTimeout(function () {   /* 等 fetch promise 链走完 */
  console.log("[C1] 初始加载（锚点 = 当前自然月 · 默认只统计 JRA；空月按零值/空态对账）");
  /* lastWin 只供 [C5] 定位「最近有胜场的月」，不再是初始锚点（§183） */
  const lastWin = scope(src.filter(r => r.p === 1)).reduce((a, r) => (!a || r.d > a.d ? r : a), null);
  const ay = TODAY.y, am = TODAY.m;
  let ym = TODAY_YM;
  let sm = sMonth(ym);
  ok(els["winLabel"].textContent === ay + "年" + am + "月", "窗口标签 → " + els["winLabel"].textContent + "（当前月，与数据末月/最新一着无关）");
  ok(kpiOf("出走", els["kpis"]._html) === String(starts(sm).length), "KPI 出走 " + starts(sm).length + "（仅 JRA，剔除未出走；空月=0）");
  const nStart = starts(sm).length, pSum = prizeOf(sm);
  const wantPrize = !nStart ? "—" : (pSum ? man(pSum) : "0万");   /* 镜像页面 renderKpis：s.pr ? manYen : (s.n ? "0万" : "—") */
  ok(String(kpiOf("总赏金", els["kpis"]._html)) === wantPrize, "KPI 总赏金 " + wantPrize + "（空月=—）");
  ok(/^<span class="trophy"><svg[\s\S]*<\/svg><\/span>\d+$/.test(String(kpiOf("重赏胜利", els["kpis"]._html) || "")) &&
     (String(kpiOf("重赏胜利", els["kpis"]._html) || "").match(/<\/span>(\d+)$/) || [])[1] === String(trophyOf(sm)),
    "KPI 重赏胜利 = trophy SVG 徽章 + " + trophyOf(sm) + "（🏆 emoji 已换内联 SVG，2026-10-31 页面美化）");
  ok(String(kpiOf("通算战绩", els["kpis"]._html) || "").replace(/<[^>]+>/g, "") === "[" + br4(sm).join("-") + "]",
    "KPI 通算战绩 4 段 [" + br4(sm).join("-") + "]（§76 去首位出走；标签剥离后逐段比对，格式保留 - 连字符）");
  const brkHtml = String(kpiOf("通算战绩", els["kpis"]._html) || "");
  ok(brkHtml.includes("#FEED88") && brkHtml.includes("#CCDFFD") && brkHtml.includes("#ECC6A2") && brkHtml.includes("#ececec") && !brkHtml.includes("#E0F5F4")
    && /<i[^>]*>-<\/i>/.test(brkHtml) && brkHtml.includes("linear-gradient") && !brkHtml.includes("#0aa7a0"),
    "通算战绩 = 4 段（含 - 连字符）+ 1/2/3 浅色做底（#FEED88/#CCDFFD/#ECC6A2）+ 着外浅灰，连字符带渐变接缝使底色连成一整条（无出走青绿 #E0F5F4）");
  ok(man(1150345000) === "11亿5,034万" && man(1e8) === "1亿" && man(25140000) === "2,514万" && man(99990000) === "9,999万" && man(0) === "",
    "manYen 亿转换：11亿5,034万 / 1亿 / 2,514万 / 9,999万 / 空");
  const winDays = new Set(sm.filter(r => r.p === 1).map(r => r.d)).size;
  const runDays = new Set(starts(sm).map(r => r.d)).size;
  ok((String(els["cal"]._html).match(/class="dc-cell win/g) || []).length === winDays, "日历有胜格 " + winDays);
  ok((String(els["cal"]._html).match(/class="dc-cell run/g) || []).length === runDays - winDays, "日历有出走无胜格 " + (runDays - winDays));
  /* §183 派生式：› 仅当当前月 < 数据末月时可用；‹ 仅当当前月 > 数据首月时可用。
   * 当前月超出数据范围（数据滞后 / 未来月）时 › 禁用、‹ 可用，空月同样成立。 */
  ok(!!els["navPrev"] && els["navPrev"].disabled === (ym <= FIRST_MONTH) &&
     els["navNext"].disabled === (ym >= LAST_MONTH),
    "步进边界：当前月 " + ym + " · 数据 " + FIRST_MONTH + "~" + LAST_MONTH +
    " → ‹" + (ym <= FIRST_MONTH ? "禁用" : "可用") + " / ›" + (ym >= LAST_MONTH ? "禁用" : "可用"));
  ok(/明细 · \d{4}年\d+月 · \d+ 条/.test(els["dTitle"]._html), "明细标题带记录条数（单位「条」，与 KPI 出走区分）");
  /* §183：当前月无记录时，[C1] 的零值/空态/步进断言已先跑完；后续需要真实明细的交互断言
   * 切到数据末月再跑（ym/sm 随之更新）——空月覆盖不丢，也不把「没有数据」当成失败。 */
  if (!sm.length) {
    ok(String(els["dBody"]._html).includes("该口径暂无出走记录"), "空月明细 = 空态提示（当前月无记录不报错）");
    dpTrigger(); dpClick({ name: "data-latest", v: "1" });
    ym = LAST_MONTH;
    sm = sMonth(ym);
    /* 数据末月可能**只含别的场地**（例：2026-12-01 用 SP 先落的是地方 NAR 赛果，末月暂无 JRA）→
     * 「回最新」落点仍是空的。逐月回退到最近一个有当前口径记录的月份，否则 [C2] 起的明细断言全空跑。
     * 这是断言侧的稳健性处理，不改页面「锚点=当前自然月 / 回最新=RANGE.max」的行为（§183）。 */
    const prevYm = s => {                                  /* "2026-01" → "2025-12" */
      const mi = +s.slice(0, 4) * 12 + (+s.slice(5, 7) - 1) - 1;
      return Math.floor(mi / 12) + "-" + pad2(mi % 12 + 1);
    };
    while (!sm.length && ym > FIRST_MONTH) {
      els["navPrev"].handlers.click[0].call(els["navPrev"]);
      ym = prevYm(ym);
      sm = sMonth(ym);
    }
  }

  console.log("[C2] 内嵌比赛表同款明细（PC 18 列 = 基准字段子集，列序随基准 + mb 软分行卡片）");
  const pcHtml = String(els["dBody"]._html).split('md:hidden')[0] || "";
  /* 字段基准（§53.5/§78/§101/§159/§185）= 比赛记录页跨马主表；明细 = 隐藏 天候/頭数/着差/賠率 后的列
   * （§101 上り 解禁 → 上り 紧随着順；§159 枠番/馬番 解禁 → 产物已补 wk/ub；2026-12-13 起 枠番/馬番 在 PC 表
   *   合并为一列「枠/马番」→ 19 − 1 = 18 列，与 profile 内嵌表同口径；
   *   §185 動画（视频回放）末位——stub 无 YJ.video → 空单元格，列头仍在），
   * 且列序必须与基准一致（馬名首列、跑道并入距离、马体重在赏金前） */
  const ths = (pcHtml.match(/<th[^>]*>[\s\S]*?<\/th>/g) || [])
    .map(h => h.replace(/<[^>]+>/g, "").replace(/⇄/g, "").trim());   /* 馬名列头含 ⇄ 切换按钮 → 取纯文案 */
  /* 期望列序用 stub 自己的 i18n 生成（断言的是**顺序与字段集**，不重复断言翻译文案本身） */
  const EXPECT_TH = ["馬名", "性齢", "日付", "場名", "レース名", "距離", "馬場", "枠/马番", "斤量", "人気", "着順", "上り", "タイム", "馬体重", "賞金", "騎手", "調教師", "動画"]
    .map(k => k === "賞金" ? YJ.i18n.t(k) + "(万円)" : YJ.i18n.t(k));
  ok(ths.length === 18, "PC 表头 18 列（基准 − 隐藏 4 列 − 枠/馬番 合并 1 列，含 性齢 §78.1 + 上り §101 + 動画 §185）");
  ok(JSON.stringify(ths) === JSON.stringify(EXPECT_TH), "列序随基准：" + ths.join("|"));
  ok(ths.indexOf("性龄") === 1, "性齢 列紧随马名（列头 性龄，§78.1）");
  ok(String(els["dBody"]._html).includes("yj-mb-sexage"), "mb 明细卡片含 性齢 槽（datechart 短键产物已补 sx/ya）");
  ok(ths.indexOf("跑道") < 0 && /(草|泥|障|AW)\d{3,4}/.test(pcHtml), "跑道并入距离列（无独立跑道列，值如 草1800）");
  ok(pcHtml.includes(">日期<") && pcHtml.includes(">调教师<") && pcHtml.includes("赏金(万元)") === false && pcHtml.includes("赏金(万円)"), "表头走 i18n（日期/调教师/賞金(万円)；马名列表头是切换按钮，见下）");
  ok(pcHtml.includes("hjump") && pcHtml.includes("profile.html?horse=") && pcHtml.includes('target="_blank"'), "出走马列跳档案链接（新标签页 §80）");
  ok(pcHtml.includes("race.netkeiba.com/race/result.html?race_id=") && pcHtml.includes('class="yj-rlink"'),
    "赛事名 → netkeiba SP 比赛页（中央 race.* 子域、无提醒样式、新标签页；地方 nar.* 断言见 [C3] +NAR，§80.2）");
  /* 明细走共享模块 race-rows.js：人气 1/2/3 必须是「与着顺同款徽章」（yj-no yj-nk*），
   * 与比赛页内嵌表同源；窗口内无 1/2/3 人气时不假通过，而是断言确实没有彩色徽章 */
  const nkChipCnt = (pcHtml.match(/yj-no yj-nk[123]/g) || []).length;
  const nk123InWin = sMonth(ym).filter(r => r.nk === 1 || r.nk === 2 || r.nk === 3).length;
  ok(nk123InWin > 0 ? nkChipCnt > 0 : nkChipCnt === 0,
    "人气 1/2/3 = 与着顺同款徽章（yj-no yj-nk*）：徽章 " + nkChipCnt + " 处 / 窗口内 1-3 人气 " + nk123InWin + " 匹次");
  ok(els["dBody"]._html.includes("yj-mb") && els["dBody"]._html.includes("yj-mb-line"), "mb 软分行卡片（yj-mb*）");
  ok(els["dBody"]._html.includes("騎手") === false && els["dBody"]._html.includes("骑手："), "mb 卡 label：value 中文标签（骑手：）");
  ok(/\d+\(\+\d+\)|\d+\(-\d+\)/.test(String(els["dBody"]._html)), "马体重合并 500(+2) 格式存在");

  /* 马名语言切换（§53.7 / §183）：样本从**当前页实际明细 DOM** 派生，不要求该月恰有中文名马——
   * 有中文名 → 切成中文名再切回；无中文名 → 验证回退日文名；整月无记录 → 验证空态提示、不报失败。 */
  const domHtml0 = String(els["dBody"]._html);
  const pick = r => RUNS.find(x => x.d === r.d && x.id === r.id) || null;
  const sample = sm.map(pick).find(p => p && domHtml0.includes(">" + esc(p.h) + "</a>")) || null;
  const jpName = sample ? sample.h : "";
  const hcName = sample ? sample.hc : "";
  ok(String(els["dBody"]._html).includes("yj-name-toggle"), "PC 列头/明细标题存在马名切换按钮（yj-name-toggle）");
  const tgl = document._handlers.click.find(f => String(f).indexOf("yj-name-toggle") >= 0);
  ok(!!tgl, "页面挂了 .yj-name-toggle 的点击委托");
  if (!sm.length) {
    ok(domHtml0.includes("该口径暂无出走记录"), "空月明细 = 空态提示（当前月无记录不报错）");
    console.log("  --  马名切换：当前月无明细，跳过（空月不算失败）");
  } else {
    ok(/<th[^>]*><button type="button" class="yj-name-toggle"/.test(pcHtml), "PC「马名」列头即切换按钮");
    ok(!!sample, "切换前馬名列 = 日文名（" + jpName + "，样本取自当前页明细）");
    if (tgl) {
      tgl.call(document, { target: { closest: sel => sel === ".yj-name-toggle" ? {} : null } });
      const pcAfter = String(els["dBody"]._html).split('md:hidden')[0] || "";
      if (hcName) {
        ok(pcAfter.includes(">" + esc(hcName) + "</a>"), "切换后馬名列 = 中文名（" + hcName + "）");
        ok(!pcAfter.includes(">" + esc(jpName) + "</a>"), "切换后不再显示原日文名");
      } else {
        ok(pcAfter.includes(">" + esc(jpName) + "</a>"), "无中文名的马切换后回退日文名（" + jpName + "）");
      }
      /* [C2.3] 再点一次切回日文名（幂等往返） */
      tgl.call(document, { target: { closest: sel => sel === ".yj-name-toggle" ? {} : null } });
      const pcBack = String(els["dBody"]._html).split('md:hidden')[0] || "";
      ok(pcBack.includes(">" + esc(jpName) + "</a>"), "再点一次切回日文名");
      ok(!/#\d+<\/a>/.test(pcBack), "无中文名的马回退日文名（不显示 #id）");
    }
  }

  console.log("[C3] 场地范围 JRA/NAR/海外（多选，默认 JRA；最后一个不关）");
  const kpiRuns = () => kpiOf("出走", els["kpis"]._html);
  const baseRuns = +kpiRuns();
  ok(baseRuns === starts(sm).length, "初始 KPI 出走 = JRA 场数 " + baseRuns);
  const nar = starts(src.filter(r => r.vt === "地方" && r.d.slice(0, 7) === ym)).length;
  const ovs = starts(src.filter(r => r.vt === "海外" && r.d.slice(0, 7) === ym)).length;
  vseg("中央");   /* 只剩中央时点关 → 不生效 */
  ok(+kpiRuns() === baseRuns && VT.has("中央"), "唯一启用项不可关闭（JRA 保持）");
  vseg("地方"); VT.add("地方");
  ok(+kpiRuns() === starts(sm).length + nar, "+NAR → 出走 " + (starts(sm).length + nar) + "（中央+地方）");
  ok(String(els["dBody"]._html).includes("nar.netkeiba.com/race/result.html?race_id="),
    "+NAR 明细赛事名 → nar.netkeiba.com SP 页（地方独立子域分流，§80.2）");
  vseg("海外"); VT.add("海外");
  ok(+kpiRuns() === starts(sm).length + nar + ovs, "+海外 → 出走 " + (starts(sm).length + nar + ovs) + "（全部场地）");
  ok(nar >= 0 && ovs >= 0, "窗口月地方场 " + nar + " 条 / 海外 " + ovs + " 条（空月/数据滞后可为 0，数据形态核对）");
  vseg("海外"); VT.delete("海外");
  vseg("地方"); VT.delete("地方");
  ok(+kpiRuns() === baseRuns, "回退默认 JRA → 出走 " + baseRuns);

  console.log("[C4] 日期选择器（Element 风格，随口径出 日/周/月/年 面板）");
  /* 月口径 → 月面板 */
  dpTrigger();
  ok(els["dpPanel"].hidden === false, "打开面板（月口径 → 12 月格）");
  ok((String(els["dpPanel"]._html).match(/data-mi=/g) || []).length === 12, "面板 12 个月格");
  /* 范围外月份禁用：面板显示锚点所在年 → 该年落在 [FIRST_MONTH, LAST_MONTH] 之外的月格必须 dis。
   * 期望数量从首末月推导（不硬编码「一定有禁用」：数据末月 = 当年 12 月时，该年 12 格全在范围内，
   * 2026-12-01 实测踩坑——此时断言反向成立，不报失败） */
  const panelYear = (els["winLabel"].textContent.match(/\d{4}/) || [String(TODAY.y)])[0];
  const outCnt = Array.from({ length: 12 }, (_, i) => panelYear + "-" + pad2(i + 1))
    .filter(m => m < FIRST_MONTH || m > LAST_MONTH).length;
  const disCnt = (String(els["dpPanel"]._html).match(/dc-dp-cell[^"]*\bdis\b/g) || []).length;
  ok(disCnt === outCnt, "范围外月份禁用（dis）: " + disCnt + " 格 / 期望 " + outCnt +
    "（" + panelYear + " 年 · 数据 " + FIRST_MONTH + "~" + LAST_MONTH + "）");
  dpClick({ name: "data-mi", v: "8" });
  ok(els["winLabel"].textContent === "2026年8月", "点「8月」→ " + els["winLabel"].textContent);
  ok(els["dpPanel"].hidden === true, "选中后面板关闭");
  /* 天口径 → 日历面板 */
  seg("day");
  dpTrigger();
  ok((String(els["dpPanel"]._html).match(/data-d=/g) || []).length === 31, "日面板出 2026-08 网格（31 天）");
  dpClick({ name: "data-nav", v: "nm" });
  const lastD = RUNS[RUNS.length - 1].d;   // 数据末日从产物推导（此前硬编码 9/12，数据更新到 9/13 即过期）
  const nextD = new Date(Date.parse(lastD) + 86400000).toISOString().slice(0, 10);
  /* 面板步进到 末日次日 所在月（数据推进后不依赖固定步数——2026-10 数据踩坑：从 8 月 1 步只到 9 月，10-19 不在格内）；
   * 停止条件 = 面板 HTML 已含该日格（eval 作用域隔离读不到页面 DP 状态，只能看渲染结果），上限 36 步防死循环 */
  let guard = 0;
  while (guard++ < 36 && !(new RegExp('data-d="' + nextD + '"')).test(String(els["dpPanel"]._html))) {
    dpClick({ name: "data-nav", v: "nm" });
  }
  // 类顺序无关匹配：末日次日若恰为「今天」会是 class="dc-dp-cell today dis"（2026-09-16 实测踩坑），不能硬编码子串
  const disRe = new RegExp('class="dc-dp-cell[^"]*\\bdis\\b[^"]*"[^>]*data-d="' + nextD + '"');
  ok(disRe.test(String(els["dpPanel"]._html)), "数据末日（" + lastD.slice(5) + "）之后禁用");
  dpClick({ name: "data-nav", v: "pm" });
  dpClick({ name: "data-d", v: "2026-08-09" });
  ok(els["winLabel"].textContent === "2026/08/09（" + weekdayCn("2026-08-09") + "）", "点 8/9 → " + els["winLabel"].textContent);
  const sd = sDay("2026-08-09");
  ok(+kpiRuns() === starts(sd).length, "天 KPI 出走 " + starts(sd).length + "（J·GIII 胜日）");
  ok(/^<span class="trophy"><svg[\s\S]*<\/svg><\/span>\d+$/.test(String(kpiOf("重赏胜利", els["kpis"]._html) || "")) &&
     (String(kpiOf("重赏胜利", els["kpis"]._html) || "").match(/<\/span>(\d+)$/) || [])[1] === String(trophyOf(sd)),
    "天 KPI 重赏胜利 = trophy SVG + " + trophyOf(sd) + "（G1-3/JG1-3/Jpn1-3 口径）");
  /* 周口径 → 带周号日历面板 */
  seg("week");
  dpTrigger();
  ok((String(els["dpPanel"]._html).match(/data-w=/g) || []).length >= 5, "周面板出周号列");
  ok(String(els["dpPanel"]._html).includes("dc-dp-wrow hl"), "当前周行高亮 hl");
  dpClick({ name: "data-w", v: "2026-08-06" });
  const iw831 = isoWeek("2026-08-06");
  const sw831 = sWeek(iw831.y, iw831.w);
  ok(els["winLabel"].textContent === iw831.y + "年 第" + iw831.w + "周（8/3–8/9）", "点第 " + iw831.w + " 周行 → " + els["winLabel"].textContent);
  ok(+kpiRuns() === starts(sw831).length, "周 KPI 出走 " + starts(sw831).length + "（与源一致）");
  /* 周面板翻周：‹ › = ±7 天（跨月连续翻），« » = 翻月；翻页只改浏览态、面板保持打开 */
  dpTrigger();
  dpClick({ name: "data-nav", v: "nw" });
  ok(els["dpPanel"].hidden === false, "周面板翻页后面板保持打开（修复 innerHTML detachment 误关闭）");
  dpClick({ name: "data-nav", v: "nw" });
  dpClick({ name: "data-nav", v: "nw" });
  ok(String(els["dpPanel"]._html).includes("2026年 8月"), "‹› 翻 3 周到 8/27 仍在 8月");
  dpClick({ name: "data-nav", v: "nw" });
  ok(String(els["dpPanel"]._html).includes("2026年 9月"), "翻第 4 周（9/3）跨月 → 2026年 9月 网格");
  ok(els["winLabel"].textContent === iw831.y + "年 第" + iw831.w + "周（8/3–8/9）", "翻周只改浏览态，锚点不动");
  dpClick({ name: "data-nav", v: "pw" });
  dpClick({ name: "data-nav", v: "pw" });
  dpClick({ name: "data-nav", v: "pw" });
  dpClick({ name: "data-nav", v: "pw" });
  ok(String(els["dpPanel"]._html).includes("2026年 8月"), "‹ 翻回 8月");
  dpClick({ name: "data-w", v: "2026-08-13" });
  const iw810 = isoWeek("2026-08-13");
  const sw810 = sWeek(iw810.y, iw810.w);
  ok(els["winLabel"].textContent === iw810.y + "年 第" + iw810.w + "周（8/10–8/16）", "选翻到的周 → " + els["winLabel"].textContent);
  ok(+kpiRuns() === starts(sw810).length, "W" + iw810.w + " KPI 出走 " + starts(sw810).length + "（与源一致）");
  /* 年口径 → 十年面板 */
  seg("year");
  dpTrigger();
  ok((String(els["dpPanel"]._html).match(/data-y=/g) || []).length === 10, "年面板 10 个年份");
  ok(String(els["dpPanel"]._html).includes("dc-dp-cell dis"), "范围外年份禁用（2024 及以前 dis）");
  dpClick({ name: "data-y", v: "2025" });
  ok(els["winLabel"].textContent === "2025年", "点 2025 → " + els["winLabel"].textContent);
  const sy25 = sYear(2025);
  ok(+kpiRuns() === starts(sy25).length, "2025 年 KPI 出走 " + starts(sy25).length + "（JRA）");
  /* 面板浏览不改锚点 + 选中落锚 + 回最新 */
  seg("month");
  dpTrigger();
  ok(String(els["dpPanel"]._html).includes("2025年"), "面板浏览态 = 2025年（锚点年）");
  ok(els["winLabel"].textContent === "2025年1月", "打开面板不改锚点（窗口仍 2025年1月）");
  dpClick({ name: "data-mi", v: "7" });
  ok(els["winLabel"].textContent === "2025年7月", "选 2025年7月 → " + els["winLabel"].textContent);
  dpTrigger();
  dpClick({ name: "data-latest", v: "1" });
  ok(els["winLabel"].textContent === LAST_MONTH_CN, "「回最新」→ " + els["winLabel"].textContent + "（数据末月）");

  console.log("[C5] 点格下钻 + ‹ › 步进（含空日归零）");
  /* 末月可能整月只有地方/海外出走（JRA 口径下 sMonth 为空，如 kzn 2026-11 仅 2 场地方）→
   * 依次退化：本口径有数据的日 → 该月任意有数据的日 → 月初。断言全部按同口径 sDay 对账，空日也成立。 */
  /* C5 在「最近有胜场的月」内下钻：末月可能整月只有地方/海外（JRA 口径为空）或就是数据末日（› 被禁用） */
  const C5_YM = lastWin.d.slice(0, 7);
  if (C5_YM !== LAST_MONTH) {
    dpTrigger(); dpClick({ name: "data-y", v: C5_YM.slice(0, 4) });
    dpTrigger(); dpClick({ name: "data-mi", v: String(+C5_YM.slice(5, 7)) });
  }
  const dayInCur = [...new Set(sMonth(C5_YM).map(r => r.d))].sort()[0]
    || [...new Set(src.filter(r => r.d.slice(0, 7) === C5_YM).map(r => r.d))].sort()[0]
    || C5_YM + "-01";
  calClick({ name: "data-d", v: dayInCur });
  ok(els["winLabel"].textContent === dayInCur.replace(/-/g, "/") + "（" + weekdayCn(dayInCur) + "）", "点格 → " + els["winLabel"].textContent);
  els["navPrev"].handlers.click[0]();
  const prevDs = els["winLabel"].textContent.slice(0, 10).replace(/\//g, "-");
  ok(+kpiRuns() === sDay(prevDs).length, "‹ 步进日 KPI 与源一致（" + prevDs + (sDay(prevDs).length ? "" : " 空日") + "）");
  if (sDay(prevDs).length === 0) ok(els["kpis"]._html.includes(">—<"), "空日 KPI 赏金 —");
  els["navNext"].handlers.click[0]();
  ok(els["winLabel"].textContent === dayInCur.replace(/-/g, "/") + "（" + weekdayCn(dayInCur) + "）", "› 回到原日");

  console.log("[C6] 周口径（ISO 周 + 行高亮 + 跨月周补真实邻月日）");
  seg("week");
  const iw = isoWeek(dayInCur);
  const sw = sWeek(iw.y, iw.w);
  ok(/第\d+周（\d+\/\d+–\d+\/\d+）/.test(els["winLabel"].textContent), "窗口标签 → " + els["winLabel"].textContent);
  ok((String(els["cal"]._html).match(/dc-wrow hl/g) || []).length === 1, "所在周行高亮 ×1");
  ok(+kpiRuns() === starts(sw).length, "周 KPI 出走 " + starts(sw).length + "（与源 ISO 周聚合一致）");
  /* 高亮行提取：行内只有 button/span（无嵌套 div）→ 首个 </div> 即行尾 */
  const rowOf = tag => { const h = String(els["cal"]._html), i = h.indexOf(tag); return i < 0 ? "" : h.slice(i + tag.length).split("</div>")[0]; };
  const rowDs = h => [...String(h).matchAll(/data-d="(\d{4}-\d{2}-\d{2})"/g)].map(x => x[1]);
  const cellOf = (h, ds) => (String(h).match(new RegExp('<button[^>]*data-d="' + ds + '"[\\s\\S]*?</button>')) || [""])[0];
  ok(!/"dc-cell dc-out"/.test(String(els["cal"]._html)), "空白补位格（dc-out）已废除，网格每格都是可点的真实日期");
  const mon = new Date(dayInCur + "T00:00:00");
  mon.setDate(mon.getDate() - ((mon.getDay() + 6) % 7));                 /* 独立回推到周一 */
  const wantDs = [];
  for (let k = 0; k < 7; k++){ const t = new Date(mon); t.setDate(mon.getDate() + k);
    wantDs.push(t.getFullYear() + "-" + pad2(t.getMonth() + 1) + "-" + pad2(t.getDate())); }
  ok(JSON.stringify(rowDs(rowOf('class="dc-wrow hl">'))) === JSON.stringify(wantDs),
    "高亮行 = 该 ISO 周完整 7 日（含跨月日 " + wantDs.filter(x => x.slice(0, 7) !== dayInCur.slice(0, 7)).join(",") + "）");
  /* 复现用户报回场景：同一周把锚点放回 7 月 → 补位落在行尾，8/1·8/2 必须出数据
   * （2026-W31 JRA 出走 18 场全在这两天，补位若是空格则高亮行整行空白） */
  dpTrigger(); dpClick({ name: "data-nav", v: "pm" }); dpClick({ name: "data-nav", v: "pm" });
  dpClick({ name: "data-d", v: "2026-07-30" });
  ok(els["winLabel"].textContent === "2026年 第31周（7/27–8/2）", "锚点回 7 月同一周 → " + els["winLabel"].textContent);
  const r31 = rowOf('class="dc-wrow hl">');
  ok(JSON.stringify(rowDs(r31)) === JSON.stringify(["2026-07-27","2026-07-28","2026-07-29","2026-07-30","2026-07-31","2026-08-01","2026-08-02"]),
    "行尾补出 8/1·8/2（跨月周 7 日齐全）");
  const c801 = cellOf(r31, "2026-08-01"), c802 = cellOf(r31, "2026-08-02");
  ok(c801.startsWith('<button type="button" class="dc-cell dc-outm"'), "邻月格不套 win/run 底色（class 恰为 dc-cell dc-outm）");
  ok(c801.includes(">8/1<") && c802.includes(">8/2<"), "邻月格日期写成 M/D 以区分月份");
  ok(c801.replace(/<[^>]+>/g, "").includes("[" + br4(sDay("2026-08-01")).join("-") + "]") && c801.includes("dc-prz"),
    "邻月格带数据：8/1 通算战绩 [" + br4(sDay("2026-08-01")).join("-") + "] + 赏金 " + man(prizeOf(sDay("2026-08-01"))));
  ok(c802.replace(/<[^>]+>/g, "").includes("[" + br4(sDay("2026-08-02")).join("-") + "]"),
    "邻月格带数据：8/2 通算战绩 [" + br4(sDay("2026-08-02")).join("-") + "]");
  ok(+kpiRuns() === starts(sWeek(2026, 31)).length && starts(sWeek(2026, 31)).length ===
     starts(sDay("2026-08-01")).length + starts(sDay("2026-08-02")).length,
    "KPI 出走 " + starts(sWeek(2026, 31)).length + " 全部来自补位格（修复前高亮行整行无数据）");

  console.log("[C7] 年口径（12 月卡 + 下钻）与未完走降灰");
  seg("year");
  /* §183：跨年 / 数据滞后时当前年可能一条记录都没有 → 年卡仍应正常画 12 个零值卡；
   * 需要真实记录的下钻断言改在数据末年跑，不把「未来空年」当成失败。 */
  let ay7 = ay;
  if (sYear(ay7).length === 0) {
    ay7 = +LAST_D.slice(0, 4);
    dpTrigger(); dpClick({ name: "data-y", v: String(ay7) });
  }
  const sy = sYear(ay7);
  ok(els["winLabel"].textContent === ay7 + "年", "窗口标签 → " + els["winLabel"].textContent);
  ok((String(els["cal"]._html).match(/class="dc-ym( zero)?"/g) || []).length === 12, "12 个月卡");
  ok(+kpiRuns() === starts(sy).length, "年 KPI 出走 " + starts(sy).length);
  ok(String(kpiOf("通算战绩", els["kpis"]._html) || "").replace(/<[^>]+>/g, "") === "[" + br4(sy).join("-") + "]", "年通算战绩 4 段 [" + br4(sy).join("-") + "]（格式保留 - 连字符）");
  ok(br4(sy).reduce((a, b) => a + b, 0) === starts(sy).length,
    "四段之和==出走（" + starts(sy).length + "）→ 未出走(取消/除外)不进任何段");
  const dnfAll = src.filter(r => typeof r.p === "string");
  const nrAll = src.filter(r => NR_SET.has(String(r.p)));
  ok(dnfAll.length > 0, "源数据含未完走/未出走 " + dnfAll.length + " 条（中止/失格 " + (dnfAll.length - nrAll.length) + " · 取消/除外 " + nrAll.length + "）");
  const dnf = dnfAll.find(r => +r.d.slice(0, 4) === ay7) || dnfAll[0];
  if (!VT.has(dnf.vt)) { VT.add(dnf.vt); vseg(dnf.vt); }   /* 目标场 地未激活则激活（勿硬编码 venue：kzn/yunji 数据分布不同） */
  calClick({ name: "data-m", v: String(+dnf.d.slice(5, 7)) });
  const dnfM = ay7 + "-" + pad2(+dnf.d.slice(5, 7));   /* 下钻落在页面当前年（空年时已切到数据末年） */
  ok(els["winLabel"].textContent === ay7 + "年" + (+dnf.d.slice(5, 7)) + "月", "年卡下钻 → " + els["winLabel"].textContent);
  const sdm = sMonth(dnfM);
  ok(+kpiRuns() === starts(sdm).length, "月 KPI 出走 " + starts(sdm).length + "（" + dnfM + "）");
  ok(String(els["dBody"]._html).includes("yj-mb dnf") || String(els["dBody"]._html).includes("text-muted-foreground"), "未完走降灰（mb 卡 dnf / PC 行 muted）（" + dnf.d + " " + dnf.p + "）");
  /* 明细分页（§101）：目标行可能不在第 1 页 → 从第 1 页起逐页翻找
   * （st.dp 跨 render 持久化，先显式回第 1 页；勿假设 dnf 落在首页：kzn/yunji 数据分布不同） */
  const dpg = pg => els["dBody"].handlers.click[0].call(els["dBody"], { target: { closest: s => s === "[data-dp]" ? { getAttribute: k => (k === "data-dp" ? "pc" : String(pg)) } : null } });
  dpg(1);
  let dnfShown = String(els["dBody"]._html).includes(">" + esc(dnf.p) + "<");
  for (let pg = 2; !dnfShown && pg <= 60; pg++) {
    dpg(pg);
    dnfShown = String(els["dBody"]._html).includes(">" + esc(dnf.p) + "<");
  }
  ok(dnfShown, "未完走着顺灰字展示（" + dnf.p + "）");

  console.log("[C8] 马名口径收口（§64）· 生产国尾缀不展示 + 无登録名兜底「母名の生年」");
  const SUF_RE = /[（(](JPN|USA|GB|IRE|NZ|AUS|AU|FR|CAN|GER|ITY|SA|ARG|BRZ|CHI|URU|HK|SGP|UAE|NZL)[）)]$/;
  const sufH = basic.horses.filter(h => SUF_RE.test(String(h["馬名"] || "")));
  ok(sufH.length > 0 && sufH.every(h => !SUF_RE.test(YJ.util.mainName(h))),
    "单一出处 YJ.util.mainName：全库带生产国尾缀 " + sufH.length + " 匹（" +
    sufH.map(h => h.id + " " + h["馬名"] + " → " + YJ.util.mainName(h)).join("、") + "）全部剥净");
  const nlH = basic.horses.filter(h => !h["馬名"] && !h["欧字馬名"]);
  ok(nlH.length > 0 && nlH.every(h => YJ.util.fallbackName(h) === h["母名"] + "の" + h["生年"]),
    "无 馬名/欧字名 " + nlH.length + " 匹兜底 =「母名の生年」（" +
    nlH.slice(0, 2).map(h => h.id + "=" + YJ.util.fallbackName(h)).join("、") + " 等），不再降级成 #id");
  ok(YJ.util.fallbackName({ id: 999 }) === "#999", "母名也缺才退化 #id（兜底的兜底）");
  /* 页面接线：明细马名列取自产物 runs[].h（= 后端直取的基本信息 馬名 原值，带尾缀）。
   * 目标马从产物动态取（勿硬编码：kzn/yunji 数据不同，yunji=Grand Warrior(JPN)） */
  const sR = src.find(r => SUF_RE.test(String(r.h || "")));
  ok(!!sR, "产物存在带生产国尾缀的出走（" + (sR ? sR.h + " " + sR.d : "-") + "）");
  if (sR) {
    /* vseg = 开关切换：仅当目标场地未激活才点击（已激活再点会把它切掉） */
    const sAdded = !VT.has(sR.vt);
    if (sAdded) { VT.add(sR.vt); vseg(sR.vt); }
    dpTrigger();
    /* 逐月导航到目标月（month 模式面板无 data-y 年份直选；勿硬编码当前锚点 = 目标年） */
    const mLbl = String(els["winLabel"].textContent).match(/(\d+)年(\d+)月/);
    if (mLbl) {
      let diff = (+sR.d.slice(0, 4) - +mLbl[1]) * 12 + (+sR.d.slice(5, 7) - +mLbl[2]);
      const step = diff > 0 ? "nm" : "pm";
      for (let i = 0; i < Math.abs(diff); i++) dpClick({ name: "data-nav", v: step });
    }
    dpClick({ name: "data-mi", v: String(+sR.d.slice(5, 7)) });
    const gwHtml = String(els["dBody"]._html);
    const sName = String(sR.h).replace(SUF_RE, "");
    dpg(1);   /* 同上：清掉上一月份残留的分页态，从第 1 页起翻找 */
    let sShown = String(els["dBody"]._html).includes(">" + sName + "<") && !String(els["dBody"]._html).includes(sR.h);
    for (let pg = 2; !sShown && pg <= 60; pg++) {
      dpg(pg);
      sShown = String(els["dBody"]._html).includes(">" + sName + "<") && !String(els["dBody"]._html).includes(sR.h);
    }
    ok(sShown,
      "日期统计明细 " + sR.d.slice(0, 7) + "（含" + sR.vt + "）马名列 = " + sName + "（尾缀已剥）");
    if (sAdded) { VT.delete(sR.vt); vseg(sR.vt); }
  }

  console.log((fails ? "FAILED: " + fails : "ALL PASS") + "（" + (passes + fails) + " assertions）");
  process.exit(fails ? 1 : 0);
}, 30);

