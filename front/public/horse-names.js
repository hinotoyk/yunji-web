/* ============================================================
 * horse-names.js —— 跨站译名展示层（maming-tongyi 马名字典）
 * ------------------------------------------------------------
 * 用途：本站血统图等数据里的马名存的是 netkeiba/JBIS 原值
 *   （片假名 `コントレイル`、英文 `Halo(USA)` 等）。本模块在**展示层**
 *   命中 maming-tongyi 马名字典时返回简体港译（names.sc）：
 *   查不到 / 字典未配置 / 加载失败 → **原样返回原文**，绝不空白、不造名。
 *   数据文件里的原值一律不动。
 *
 * 数据源：`config/sire.json` 的 `site.cross_site.maming_tongyi`（构建期注入
 *   window.YJ_SITE.crossSite.mm → YJ_DATA.remote.mm），产物为对方站
 *   `data/cross/horse-names.json`（schema: cross/horse-names/v1）。
 *   缺省 / 空串 = 功能关闭（回退原文），与 person-names 同一套 fail-closed
 *   语义；经 YJ.cache 的 `horseNames` 条目缓存（12h，SWR）。
 *
 * 重名处理（同名马不同匹）：
 *   - 同一别名指向多匹马 → 先按**国别**过滤，再按 yunji 节点自带的出生年
 *     （year）对字典 birth_year 精确过滤，唯一命中才采用；
 *   - 国别信号 = 名字尾部后缀（`ヒシマサル(USA)` → USA / `ヒシマサル` 无后缀
 *     → JBIS 惯例 = 日本产，优先 JPN），后缀 JBIS 码与字典 origin（ISO 3166-1
 *     alpha-3）经 ORIGIN_MAP 换算；
 *   - 过滤后仍不唯一 / 无年份 → 不映射，回退原文（宁可不出译名，不出错名）。
 *
 * 用法：
 *   YJ.horseNames.ready()               → Promise（字典就绪；未配置/失败也 resolve）
 *   YJ.horseNames.hit(name, year)       → { sc, hk, birth_year, jbis_id } | null
 *   YJ.horseNames.cn(name, year)        → 译名；未命中 → 原文
 * 归一规则（与 maming 导出 `_meta.fold` 一致）：NFKC + 小写 + 去空白 / . / ・ / · / •
 * 查询前先剥尾部国别后缀（`サンデーサイレンス(USA)` → `サンデーサイレンス`），
 * 后缀剥离只影响字典查询键，返回的原文仍带后缀。
 * ============================================================ */
window.YJ = window.YJ || {};
YJ.horseNames = (function () {
  "use strict";

  var MAP = null;       /* { folded: [{sc, hk, birth_year, jbis_id, origin, uid}] } */
  var PROMISE = null;
  var SUFFIX = /\s*\(([A-Z]{2,3})\)$/;   /* 国别后缀：(USA) / (IRE) / (GER) … */

  /* 后缀 JBIS 码 → 字典 origin（ISO 3166-1 alpha-3）。两套码都收：
   * yunji 数据用 JBIS 惯例（GB/IRE/SAF/GER/NZ/BRZ/ITY/CHI/URU…），
   * 字典 origin 用 ISO（GBR/IRL/ZAF/DEU/NZL/BRA/ITA/CHL/URY…）。 */
  var ORIGIN_MAP = {
    USA:"USA", GBR:"GBR", GB:"GBR", IRL:"IRL", IRE:"IRL", AUS:"AUS",
    FRA:"FRA", FR:"FRA", DEU:"DEU", GER:"DEU",
    ZAF:"ZAF", SAF:"ZAF", NZL:"NZL", NZ:"NZL", HKG:"HKG", HK:"HKG",
    ARG:"ARG", KOR:"KOR", SGP:"SGP", SIN:"SGP", BRA:"BRA", BRZ:"BRA",
    CAN:"CAN", CHL:"CHL", CHI:"CHL", ITA:"ITA", ITY:"ITA", SWE:"SWE",
    TUR:"TUR", PER:"PER", CZE:"CZE", ESP:"ESP", SPA:"ESP", AUT:"AUT",
    HRV:"HRV", CRO:"CRO", DNK:"DNK", DEN:"DEN", HUN:"HUN", SAU:"SAU",
    BEL:"BEL", NLD:"NLD", NED:"NED", MAR:"MAR", POL:"POL", JPN:"JPN",
    MEX:"MEX", URY:"URY", URU:"URY"
  };


  function fold(s) {
    var t = String(s == null ? "" : s);
    if (t.normalize) t = t.normalize("NFKC");
    return t.toLowerCase().replace(/[\s.\u30FB\u00B7\u2022]/g, "");
  }

  function build(doc) {
    var out = {};
    var horses = (doc && doc.horses) || [];
    for (var i = 0; i < horses.length; i++) {
      var h = horses[i];
      if (!h || !h.sc) continue;
      var aliases = h.aliases || [];
      for (var j = 0; j < aliases.length; j++) {
        var k = fold(aliases[j]);
        if (!k) continue;
        var arr = out[k] || (out[k] = []);
        var seen = false;
        for (var m = 0; m < arr.length; m++) { if (arr[m].uid === h.uid) { seen = true; break; } }
        if (!seen) arr.push({ sc: h.sc, hk: h.hk, birth_year: h.birth_year || null, jbis_id: h.jbis_id || null, origin: h.origin || null, uid: h.uid });
      }
    }
    return out;
  }

  function emptyMap() { return {}; }

  /* 跨站宿主地址：缺省/空串 = 关闭；本地联调可用 ?mmdev=1 指向本机 maming-tongyi（serve.py 9094，已带 CORS） */
  function baseUrl() {
    if (/[?&]mmdev=1/.test(location.search)) return "http://127.0.0.1:9094/maming-tongyi/";
    return (window.YJ_DATA && YJ_DATA.remote && YJ_DATA.remote.mm) || "";
  }

  function ready() {
    if (PROMISE) return PROMISE;
    var base = baseUrl();
    if (!base || !(window.YJ && YJ.cache && YJ.cache.fetch)) {
      MAP = emptyMap();
      PROMISE = Promise.resolve(MAP);
      return PROMISE;
    }
    var url = base.replace(/\/?$/, "/") + "data/cross/horse-names.json";
    PROMISE = YJ.cache.fetch("horseNames", { url: url }).then(function (doc) {
      MAP = build(doc);
      return MAP;
    }).catch(function () {
      MAP = MAP || emptyMap();
      return MAP;
    });
    return PROMISE;
  }

  /* 出生年过滤：arr 里 birth_year === y 的唯一命中才返回，否则 null */
  function byYear(arr, year) {
    if (year == null || year === "") return null;
    var y = parseInt(String(year).slice(0, 4), 10);
    if (y !== y) return null;   /* NaN 即 parseInt 失败则跳过 */
    var m = [];
    for (var i = 0; i < arr.length; i++) if (arr[i].birth_year === y) m.push(arr[i]);
    return m.length === 1 ? m[0] : null;
  }

  /* 信号冲突检测：唯一候选也不许带着矛盾被采用（2026-12-25 用户反馈，
   * jbis-sire-rank-history 站实 case：ナダル(USA) 2017 唯一候选是字典
   * au-nadal（AUS 2020），短路直接错配「网坛巨星」）。
   *   国别：查询带后缀码且字典 origin 与之矛盾 → 冲突；
   *   出生年：查询带年份且字典 birth_year 与之矛盾 → 冲突。
   * 只拦「确定的矛盾」，缺信号（origin/birth_year 为 null、查询没带年份）不拦。 */
  function conflict(entry, code, year) {
    if (!entry) return true;
    var target = code ? ORIGIN_MAP[code] : null;
    if (target && entry.origin && entry.origin !== target) return true;
    if (year != null && year !== "") {
      var y = parseInt(String(year).slice(0, 4), 10);
      if (y === y && entry.birth_year != null && entry.birth_year !== y) return true;
    }
    return false;
  }

  /* 国别过滤：origin 与目标一致的候选；无一致者返回 null（调用方回退全量） */
  function byOrigin(arr, target) {
    if (!target) return null;
    var m = [];
    for (var i = 0; i < arr.length; i++) if (arr[i].origin === target) m.push(arr[i]);
    return m.length ? m : null;
  }

  function hit(raw, year) {
    if (raw == null || !MAP) return null;
    var s = String(raw);
    var sm = s.match(SUFFIX);           /* 抓后缀国别码（仅查询用，原文不动） */
    var code = sm ? sm[1] : null;
    var arr = MAP[fold(s.replace(SUFFIX, ""))];
    if (!arr || !arr.length) return null;
    if (arr.length === 1) return conflict(arr[0], code, year) ? null : arr[0];
    /* 同名多匹 → 两级消歧：出生年（精确，最强信号）→ 国别（后缀码；
     * 无后缀按 JBIS 惯例优先日本产）。每级唯一命中即采用（先过 conflict 矛盾否决）；
     * 国别过滤落空回退全量出生年，仍不唯一 → 原文。 */
    if (code) {
      var sub = byOrigin(arr, ORIGIN_MAP[code]);
      if (sub) {
        var hitY = byYear(sub, year);
        if (hitY) return hitY;
        if (sub.length === 1 && !conflict(sub[0], code, year)) return sub[0];   /* 国别唯一：后缀即身份信号 */
      }
      return byYear(arr, year);                /* 后缀码认不出/落空 → 只剩年份 */
    }
    var hitY2 = byYear(arr, year);
    if (hitY2) return hitY2;
    var jpn = byOrigin(arr, "JPN");
    return (jpn && jpn.length === 1 && !conflict(jpn[0], code, year)) ? jpn[0] : null;
  }

  function cn(raw, year) {
    if (raw == null) return "";
    var h = hit(raw, year);
    return h ? h.sc : String(raw);
  }

  return { ready: ready, cn: cn, hit: hit, fold: fold };
})();
