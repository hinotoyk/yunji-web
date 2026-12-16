/* ============================================================
 * person-names.js —— 跨站译名展示层（maming-tongyi 人物名称字典）
 * ------------------------------------------------------------
 * 用途：本站比赛/血统等数据里的 `騎手` / `調教師` 存的是 netkeiba 原值
 *   （片假名写法 `Ｃ．ルメール`、英文短名 `M Glatt` 等）。本模块在**展示层**
 *   把外文表记姓名替换为 maming-tongyi 的简体中文名（names.sc）：
 *   查不到 / 字典未配置 / 加载失败 → **原样返回原文**，绝不空白、不造名。
 *   数据文件里的原值（筛选比较、URL `?f=jockey:<原值>`、编辑台回写）一律不动。
 *
 * 数据源：`config/sire.json` 的 `site.cross_site.maming_tongyi`（构建期注入
 *   window.YJ_SITE.crossSite.mm → YJ_DATA.remote.mm），产物为对方站
 *   `data/cross/person-names.json`（schema: cross/person-names/v1）。
 *   缺省 / 空串 = 功能关闭（回退原文），与 jbis-rank / racing-calendar 同一套
 *   fail-closed 语义；经 YJ.cache 的 `personNames` 条目缓存（12h，SWR）。
 *
 * 用法：
 *   YJ.personNames.ready()          → Promise（字典就绪；未配置/失败也 resolve）
 *   YJ.personNames.cn("jockey", r.騎手)   → 中文名；非外文表记 / 未命中 → 原文
 *   YJ.personNames.cn("trainer", r.調教師)
 * 归一规则（与 maming 导出 `_meta.fold` 一致）：NFKC + 小写 + 去空白 / . / ・ / · / •
 * 只处理含拉丁字母或片假名的外文表记姓名；日文汉字姓名保持原文。
 * ============================================================ */
window.YJ = window.YJ || {};
YJ.personNames = (function () {
  "use strict";

  var MAP = null;       /* { jockey: {folded: sc|""}, trainer: {folded: sc|""} }；"" = 同名冲突（不映射） */
  var PROMISE = null;
  var FOREIGN = /[A-Za-z\uFF21-\uFF3A\uFF41-\uFF5A\u30A0-\u30FF\uFF66-\uFF9F]/;

  function fold(s) {
    var t = String(s == null ? "" : s);
    if (t.normalize) t = t.normalize("NFKC");
    return t.toLowerCase().replace(/[\s.\u30FB\u00B7\u2022]/g, "");
  }

  function build(doc) {
    var out = { jockey: {}, trainer: {} };
    var persons = (doc && doc.persons) || [];
    for (var i = 0; i < persons.length; i++) {
      var p = persons[i];
      if (!p || !p.sc || (p.role !== "jockey" && p.role !== "trainer")) continue;
      var bucket = out[p.role];
      var aliases = p.aliases || [];
      for (var j = 0; j < aliases.length; j++) {
        var k = fold(aliases[j]);
        if (!k) continue;
        var cur = bucket[k];
        if (cur === undefined) bucket[k] = p.sc;
        else if (cur !== p.sc) bucket[k] = "";      /* 同角色同写法指向不同译名 → 歧义，回退原文 */
      }
    }
    return out;
  }

  function emptyMap() { return { jockey: {}, trainer: {} }; }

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
    var url = base.replace(/\/?$/, "/") + "data/cross/person-names.json";
    PROMISE = YJ.cache.fetch("personNames", { url: url }).then(function (doc) {
      MAP = build(doc);
      return MAP;
    }).catch(function () {
      MAP = MAP || emptyMap();
      return MAP;
    });
    return PROMISE;
  }

  function cn(role, raw) {
    if (raw == null) return "";
    var s = String(raw);
    if (!s || !MAP || !FOREIGN.test(s)) return s;
    var bucket = MAP[role === "trainer" ? "trainer" : "jockey"];
    var v = bucket && bucket[fold(s)];
    return v ? v : s;
  }

  return { ready: ready, cn: cn, fold: fold, isForeign: function (s) { return FOREIGN.test(String(s == null ? "" : s)); } };
})();
