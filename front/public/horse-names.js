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
 *   - 同一别名指向多匹马 → 用 yunji 节点自带的出生年（year）对字典
 *     birth_year 精确过滤，唯一命中才采用；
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

  var MAP = null;       /* { folded: [{sc, hk, birth_year, jbis_id, uid}] } */
  var PROMISE = null;
  var SUFFIX = /\s*\([A-Z]{2,3}\)$/;   /* 国别后缀：(USA) / (IRE) / (GER) … */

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
        if (!seen) arr.push({ sc: h.sc, hk: h.hk, birth_year: h.birth_year || null, jbis_id: h.jbis_id || null, uid: h.uid });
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

  function hit(raw, year) {
    if (raw == null || !MAP) return null;
    var s = String(raw).replace(SUFFIX, "");
    var arr = MAP[fold(s)];
    if (!arr || !arr.length) return null;
    if (arr.length === 1) return arr[0];
    /* 同名多匹 → 出生年过滤，唯一命中才采用 */
    if (year != null && year !== "") {
      var y = parseInt(String(year).slice(0, 4), 10);
      if (y === y) {   /* NaN 即 parseInt 失败则跳过 */
        var m = [];
        for (var i = 0; i < arr.length; i++) if (arr[i].birth_year === y) m.push(arr[i]);
        if (m.length === 1) return m[0];
      }
    }
    return null;
  }

  function cn(raw, year) {
    if (raw == null) return "";
    var h = hit(raw, year);
    return h ? h.sc : String(raw);
  }

  return { ready: ready, cn: cn, hit: hit, fold: fold };
})();
