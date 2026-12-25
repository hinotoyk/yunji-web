/* 血统渲染（Tailwind 版）
 * 逻辑与原版完全一致（简约 2 代 / 完整 5 代 / 弹窗）；
 * 视觉全部用 Tailwind utility 类实现，grid-row 动态值走 inline style。
 * API 与原版相同：
 *   YJ.pedigree.load / simpleHTML / simpleFoot / contentHeight / fullHTML / openModal / bindSimple / parseCross
 */
window.YJ = window.YJ || {};
YJ.pedigree = (function () {
  "use strict";

  var cache = {};

  /* esc：单一出处 public/yj-util.js（2026-xx 收口，docs/重复代码审计.md B1）。
   * 原页内副本缺 .replace(/>/g,"&gt;") 已漂移（血统弹窗 title/名字含 > 不转义），此处顺带修复。 */
  var esc = YJ.util.esc;

  function load(id, base) {
    var key = String(id);
    if (cache[key]) return Promise.resolve(cache[key]);
    var url = (base || YJ_DATA.url('pedigree/')) + key + ".json";
    /* 12h 统一缓存（yj-cache）：注册表按 id 求址（URL 等价）；未引 yj-cache 时回退直连 */
    var p = (typeof window !== "undefined" && window.YJ && window.YJ.cache)
      ? window.YJ.cache.fetch("pedigree", { arg: key, url: url })
      : fetch(url).then(function (r) {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.json();
        });
    /* 跨站马名译名（horse-names.js）：渲染前等字典就绪（未引该模块/加载失败也 resolve，fail-closed）。
     * cell() 是同步取值，就绪时机必须在这里统一兜住——两页（pedigree/profile）都经 load() 取数。 */
    if (typeof window !== "undefined" && window.YJ && YJ.horseNames) {
      p = p.then(function (d) { return YJ.horseNames.ready().then(function () { return d; }); });
    }
    return p.then(function (d) { cache[key] = d; return d; });
  }

  /* 马名渲染：命中 maming-tongyi 马名字典 → ruby 注音式（译名为主，原名注上方）；
   * 未命中 / 字典未就绪 / 同名消歧失败 → 原文，fail-closed。title 悬浮补译名。 */
  function nameHTML(n) {
    var raw = esc(n.name);
    var h = (window.YJ && YJ.horseNames) ? YJ.horseNames.hit(n.name, n.year) : null;
    if (!h) return raw;
    return '<ruby>' + esc(h.sc) + '<rt>' + raw + '</rt></ruby>';
  }
  function nameTitle(n) {
    var h = (window.YJ && YJ.horseNames) ? YJ.horseNames.hit(n.name, n.year) : null;
    var arr = h ? [h.sc + "（译名）", n.name] : [n.name];
    if (n.year) arr.push(n.year + "年生");
    if (n.color) arr.push(n.color);
    return arr.filter(Boolean).join(" · ");
  }

  /* クロス名（2026-12-25）：传带国别后缀的全名（x.name）——后缀是同名马的
   * 国别消歧信号（hit() 内部处理）；クロス串不带出生年，全靠国别分层。 */
  function crossHit(name) {
    return (window.YJ && YJ.horseNames) ? YJ.horseNames.hit(name, null) : null;
  }

  /* 单元格：保留国籍后缀，显示年/毛色；深代年/毛色放名字后同行
   * 视觉用 Tailwind：.pcell.m 淡蓝底、.pcell.f 淡粉底、.pcell.x 斜纹空位 */
  function cell(n, g, i, off, rowsTotal) {
    var rows = rowsTotal / Math.pow(2, g);
    var rs = off + 1 + i * rows, re = off + 1 + (i + 1) * rows;
    if (!n) return '<div class="pcell x cursor-default" style="grid-row:' + rs + '/' + re + '"></div>';
    var cls = n.sex === "牝" ? "f" : "m";
    var fs = g <= 1 ? 14 : g === 2 ? 13 : 12;
    var meta = [n.year, n.color].filter(Boolean).join(" · ");
    var inline = g >= 2 ? " inline" : "";
    /* §158：JBIS 马页直达（节点自带 jbis 口径 id）→ data-pid 供委托点击（仅完整弹窗内生效，
     * 简约 2 代网格整卡点击 = 弹完整 5 代，不抢）；hover 提亮样式见下方注入 CSS */
    var pid = n.id ? ' data-pid="' + esc(n.id) + '"' : "";
    return '<div class="pcell ' + cls + inline + '" style="grid-row:' + rs + '/' + re + ';font-size:' + fs + 'px"' + pid + ' title="' +
      esc(nameTitle(n)) + '">' +
      '<span class="name">' + nameHTML(n) + '</span>' +
      (meta ? '<span class="meta">' + esc(meta) + '</span>' : '') +
    '</div>';
  }

  function side(arr, off, gens, rowsTotal) {
    var out = [];
    for (var g = 0; g < gens; g++) {
      var row = arr[g] || [];
      for (var i = 0; i < Math.pow(2, g); i++) out.push(cell(row[i], g, i, off, rowsTotal));
    }
    return out.join("");
  }

  /* クロス 串 → [{name, short, code}]。JBIS 血统页格式：
   *   "Storm Cat(USA) ：M3×S5 Halo(USA) ：S4×M5"
   * 名字里可能有空格（Hail to Reason / Mr. Prospector），所以必须按「名(国) ：世代」整体匹配，
   * 不能用空格 split（会在 "Hail to" 处切错）。同名祖先只出现一次，条数 = 祖先个数。 */
  function parseCross(s) {
    var out = [], re = /([^：]+?\([A-Z]{2,3}\))\s*：\s*([0-9SM×]+)/g, m;
    while ((m = re.exec(s || ""))) {
      out.push({
        name: m[1].trim(),
        short: m[1].replace(/\s*\([A-Z]{2,3}\)$/, "").trim(),
        code: m[2].trim()
      });
    }
    return out;
  }

  /* 简约版底部条（FNo + 完整 5 代入口 / クロス 两列小表）：
   * - FNo / クロス 本来只在完整版弹窗里，简单版这块空白被问「能不能放这里」→ 放精简版；
   * - 整串正文（最长 122 字符）在 320px 窄栏会折 3~5 行、标签被挤断，故拆成 2 列
   *   「名 + 世代」小表，去掉国别后缀（全名留 title），hover/弹窗仍可看全串；
   * - 底部 margin-top:auto 见注入 CSS：卡片被拉高时空白留在网格与底条之间，底条贴卡片底边。 */
  function simpleFoot(ped) {
    var cr = (ped && ped.cross) || "";
    var items = parseCross(cr);
    var fno = (ped && ped.fno)
      ? '<span class="pfno" title="家族编号"><b>FNo</b> ' + esc(ped.fno) + '</span>'
      : "";
    var rows = items.length
      ? '<div class="pcross">' + items.map(function (x) {
          var h = crossHit(x.name);
          return '<div title="' + esc((h ? h.sc + " · " : "") + x.name + " ：" + x.code) + '"><span>' + esc(h ? h.sc : x.short) + '</span><i>' + esc(x.code) + '</i></div>';
        }).join("") + '</div>'
      : '<div class="pcross"><div class="pnone">无クロス</div></div>';
    /* 头部只留「FNo 胶囊 + 完整 5 代入口」两项并排：原先的「クロス」标签已删（祖先列表本身自明），
     * 入口文案从右端挪到标签原位 —— 窄卡里靠右会与折行的祖先名抢视线，靠左紧接 FNo 更像一句话。 */
    return '<div class="pfoot">' +
      '<div class="pfoot-h">' + fno +
        '<span class="plink">完整 5 代血统图 <b>→</b></span>' +
      '</div>' + rows +
    '</div>';
  }

  /* 简约版：前 2 代（父上母下，紧凑适配容器）+ 底部 FNo/完整 5 代入口/クロス */
  function simpleHTML(ped) {
    var p = (ped && ped.pedigree) || {};
    var f = p.父 || [], m = p.母 || [];
    var foot = simpleFoot(ped);
    if (!f.length && !m.length) return foot + '<div class="py-2.5 text-[13px] text-muted-foreground">暂无血统数据</div>';
    var grid = '<div class="pside pside-simple">' +
      side(f, 0, 2, 8) +
      side(m, 8, 2, 8) +
    '</div>';
    return grid + foot;
  }

  /* 内嵌时的「内容自然高」（父页 fitFrames 用来决定卡片该不该长高）：
   * ★ 不能用 documentElement.scrollHeight —— embed 模式下 html/body/#page/#body/#pedBody 全链路
   *   height:100%（底条贴底所需），文档高度会被 iframe 当前高度反喂：一旦某次撑高，内容高就永远
   *   等于 iframe 高、再也降不回来（卡片只会越撑越大）。故按 #pedBody 的子元素逐个求和 + gap + padding。 */
  function contentHeight() {
    var pb = document.getElementById("pedBody");
    if (!pb) return 0;
    var cs = getComputedStyle(pb);
    var gap = parseFloat(cs.rowGap || cs.gap) || 0;
    var h = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
    var n = 0;
    for (var i = 0; i < pb.children.length; i++) {
      var el = pb.children[i];
      if (!el.offsetHeight) continue;
      h += el.getBoundingClientRect().height;
      n++;
    }
    if (n > 1) h += gap * (n - 1);
    return Math.ceil(h);
  }

  /* 完整版：父母各 5 代 */
  function fullHTML(ped) {
    var p = (ped && ped.pedigree) || {};
    var f = p.父 || [], m = p.母 || [];
    var foot = [];
    if (ped && ped.fno) foot.push('<span class="flex gap-1.5"><b class="font-semibold text-primary">FNo</b> ' + esc(ped.fno) + '</span>');
    /* クロス：从 parseCross 条目重建（命中字典 → ruby 注音式 .mcross：译名为主、
     * 原名（含国别后缀）注上方、世代码与译名同基线对齐；未命中 → 原文+代码同款排版）；
     * 原文整串进 title 兜底（正则没匹配到的残段不会丢） */
    if (ped && ped.cross) {
      var citems = parseCross(ped.cross);
      var chtml = citems.length ? citems.map(function (x) {
        var h = crossHit(x.name);
        return h
          ? '<span class="mcross" title="' + esc(x.name + " ：" + x.code) + '"><ruby>' + esc(h.sc) + '<rt>' + esc(x.name) + '</rt></ruby><i class="mcode">' + esc(x.code) + '</i></span>'
          : '<span class="mcross" title="' + esc(x.name + " ：" + x.code) + '"><span>' + esc(x.name) + '</span><i class="mcode">' + esc(x.code) + '</i></span>';
      }).join("") : '<span>' + esc(ped.cross) + '</span>';
      foot.push('<span class="flex flex-wrap items-baseline gap-x-4 gap-y-1"><b class="font-semibold text-primary">クロス</b>' + chtml + '</span>');
    }
    /* items-baseline：クロス条目带 ruby（盒子比纯文本高），容器不锁基线的话
     * FNo 会被 stretch 顶在上方、クロス 整体下沉（2026-12-25 用户反馈） */
    var info = foot.length ? '<div class="mt-2 flex flex-wrap items-baseline gap-4 text-[12.5px] text-secondary-foreground">' + foot.join("") + '</div>' : "";
    if (!f.length && !m.length) {
      return info + '<div class="py-2.5 text-[13px] text-muted-foreground">暂无血统数据</div>';
    }
    var grid = '<div class="pside">' + side(f, 0, 5, 16) + side(m, 16, 5, 16) + '</div>';
    return info + grid;
  }

  /* 弹窗 */
  /* openModal 入口（2026-12-25 外壳版弹窗）：profile 等页在有外壳时 postMessage 给父页，
   * 由**外壳 index.html** 调本函数渲染——渲染上下文 ≠ iframe 页。外壳已引 horse-names.js
   * （+data-config/yj-cache），这里渲染前等字典就绪；字典常经 yj-cache 的 localStorage
   * 命中（iframe 取过的同 URL），秒回。未引该模块 → 直接渲染（fail-closed 原文）。 */
  function openModal(ped, title) {
    var render = function () { openModalNow(ped, title); };
    if (typeof window !== "undefined" && window.YJ && YJ.horseNames) {
      YJ.horseNames.ready().then(render);
    } else render();
  }

  function openModalNow(ped, title) {
    var ov = document.createElement("div");
    ov.className = "pg-overlay fixed inset-0 z-200 flex items-center justify-center bg-black/40 p-4";
    ov.innerHTML =
      '<div class="pg-modal flex max-h-[96vh] max-w-[98vw] flex-col overflow-hidden rounded-xl border border-border bg-card shadow-[0_20px_60px_rgba(0,0,0,.25)]">' +
        '<div class="flex items-center justify-between border-b border-border px-4 py-3">' +
          '<span class="pg-modal-title text-[15px] font-semibold">' + esc(title || "血统图") + '</span>' +
          '<button class="pg-close h-[30px] w-[30px] cursor-pointer rounded-lg border-none bg-muted/50 text-[18px] leading-none text-foreground hover:bg-muted" type="button">×</button>' +
        '</div>' +
        /* mb 横滚适配（2026-10-31）：body 包一层 relative 承载左右渐隐提示——
         * 网格超出视口时右缘先亮（示意「还有内容」），滚到最右渐隐、左缘渐亮；
         * 可横滚时（宽>视口）mb 才显示「左右滑动」提示条，PC 网格不超宽全部不出现 */
        '<div class="pg-modal-wrap relative flex min-h-0 flex-1 flex-col">' +
          '<div class="pg-modal-body min-h-0 min-w-0 max-w-[96vw] flex-1 overflow-auto p-3.5 max-md:p-2.5">' + fullHTML(ped) + '</div>' +
          '<div class="pg-fade pg-fade-l pointer-events-none absolute inset-y-0 left-0 w-7 bg-linear-to-r from-black/10 to-transparent opacity-0 transition-opacity duration-200"></div>' +
          '<div class="pg-fade pg-fade-r pointer-events-none absolute inset-y-0 right-0 w-7 bg-linear-to-l from-black/10 to-transparent opacity-0 transition-opacity duration-200"></div>' +
        '</div>' +
        '<div class="pg-hint hidden max-md:flex items-center justify-center gap-1 pb-2 pt-0.5 text-[11px] text-muted-foreground">' +
          '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/></svg>' +
          '左右滑动查看全部世代' +
        '</div>' +
      '</div>';
    function close() {
      window.removeEventListener("resize", updScrollHint);   /* function 声明提升，先于定义引用安全 */
      if (ov.parentNode) ov.parentNode.removeChild(ov);
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKey);
    }
    var prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    function onKey(e) { if (e.key === "Escape") close(); }
    /* 渐隐/提示状态机：scrollLeft>阈值 → 左缘亮；未到最右 → 右缘亮；
     * 横向不可滚（PC 或内容不超宽）→ 全部隐藏，提示条一并收起 */
    var bodyEl = ov.querySelector(".pg-modal-body");
    var fadeL = ov.querySelector(".pg-fade-l"), fadeR = ov.querySelector(".pg-fade-r");
    var hint = ov.querySelector(".pg-hint");
    function updScrollHint() {
      var max = bodyEl.scrollWidth - bodyEl.clientWidth;
      var scrollable = max > 8;
      if (fadeL) fadeL.style.opacity = (scrollable && bodyEl.scrollLeft > 4) ? 1 : 0;
      if (fadeR) fadeR.style.opacity = (scrollable && bodyEl.scrollLeft < max - 4) ? 1 : 0;
      if (hint) hint.style.display = scrollable ? "" : "none";
    }
    bodyEl.addEventListener("scroll", updScrollHint, { passive: true });
    window.addEventListener("resize", updScrollHint);
    ov.querySelector(".pg-close").addEventListener("click", close);
    ov.addEventListener("mousedown", function (e) { if (e.target === ov) close(); });
    window.addEventListener("keydown", onKey);
    document.body.appendChild(ov);
    updScrollHint();   /* 首帧即算（1120px 网格在 mb 上右缘应立即亮起） */
    /* §158：弹窗内单元格 = JBIS 直达入口 → 补悬停提示（简约 2 代网格点击仍是弹窗语义，不加） */
    Array.prototype.forEach.call(ov.querySelectorAll(".pcell[data-pid]"), function (c) {
      c.title = (c.title ? c.title + " · " : "") + "点击打开 JBIS 资料 ↗";
    });
  }

  function bindSimple(el, ped, title) {
    el.addEventListener("click", function () { openModal(ped, title); });
  }

/* §158 血统单元格交互（模块加载即绑一次，简约/弹窗两处共享）：
 * hover 提亮 + 内描边（CSS 注入见下）；完整 5 代弹窗内点击单元格 → 新标签打开 JBIS 马页
 * （id = 台账 jbis 口径，与 basic.json 的 jbis_id 同源）。简约 2 代网格点击 = 弹完整版（既有语义），
 * 显式排除。空位格（.x）无 data-pid 天然不参与。 */
document.addEventListener("click", function (e) {
  var c = e.target && e.target.closest ? e.target.closest(".pcell[data-pid]") : null;
  if (!c || !c.closest(".pg-modal")) return;
  window.open("https://www.jbis.or.jp/horse/" + c.getAttribute("data-pid") + "/", "_blank", "noopener");
});

/* 注入网格样式（Tailwind utility 已覆盖配色/字号/间距；
 * 仅 grid 布局机制与紧凑版行高需要少量结构性 CSS，定义在这里） */
  var css = `
/* 血统网格（5 列，行列照抄旧版；配色用 Tailwind 类）
 * min-width:760px 是「5 代名字不被挤成省略号」的底线，PC 与窄屏同用：
 * 窄屏（≤768px）不再缩档压字（2026-10-30 曾改为一屏缩档版，名字大面积省略，
 * 2026-10-31 用户拍板改回横滚版）——弹窗 body 的 overflow-auto 承担横向滚动，
 * 简约 2 代版（.pside-simple，内嵌卡片）仍由自身规则锁 min-width:0 不参与横滚。 */
.pside{display:grid;grid-template-columns:repeat(5,1fr);grid-auto-rows:minmax(26px,auto);gap:1px;background:#e5e5e5;border:1px solid #e5e5e5;border-radius:8px;overflow:hidden;min-width:760px}
.pcell{min-width:0;padding:2px 8px;display:flex;flex-direction:column;justify-content:center;overflow:hidden;cursor:pointer;background:#fff}
/* 窄屏横滚缩档（2026-10-31 二轮：用户反馈 PC 原样搬 1120px 太臃肿）：横滚与提示保留，
 * 行高 26→19px、名字字号 14/13/12→11/10.5/10px（!important 压过 cell() 的 inline 字号）、
 * meta 9→8px、内距收窄，宽度 1120→880px（字小了同宽度能容纳更多字符，实测仍零省略）；
 * 简约 2 代版不受影响 */
@media (max-width:768px){
  .pside{min-width:880px;grid-auto-rows:minmax(19px,auto)}
  .pg-modal .pcell{padding:1px 6px}
  .pg-modal .pcell{font-size:10px !important}
  .pg-modal .pcell .name{font-size:11px !important}
  .pg-modal .pcell.inline .name{font-size:10px !important}
  .pg-modal .pcell .meta{font-size:8px !important}
}
/* 父系/母系配色 = 基本信息性别徽章全站基准（profile sexBadge / theme.css §性别三等分列同源）：
 * 牡蓝 #C9EFFE/#0B5A8C · 牝粉 #FFDBD5/#B03A30（2026-10-31 用户要求统一，替换旧 #e9f1f7/#f8eeee） */
.pcell.m{background:#C9EFFE}
.pcell.f{background:#FFDBD5}
.pcell.m .name{color:#0B5A8C}
.pcell.f .name{color:#B03A30}
.pcell.x{background:repeating-linear-gradient(45deg,transparent,transparent 6px,rgba(0,0,0,.02) 6px,rgba(0,0,0,.02) 12px);cursor:default}
.pcell .name{font-weight:600;color:#0a0a0a;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pcell .meta{color:#737373;white-space:nowrap}
/* §158 hover 提亮 + 内描边（简约/弹窗共用；空位格 .x 排除） */
.pcell{transition:filter .15s ease,box-shadow .15s ease}
.pcell:not(.x):hover{filter:brightness(.955);box-shadow:inset 0 0 0 1.5px rgba(0,0,0,.10)}
@media (prefers-reduced-motion:reduce){.pcell{transition:none}}
.pcell:not(.inline) .name{display:block}
.pcell:not(.inline) .meta{display:block;font-size:9px;margin-top:1px;overflow:hidden;text-overflow:ellipsis}
.pcell.inline{flex-direction:row;align-items:center;gap:6px}
.pcell.inline .meta{flex:none;font-size:10px;margin-left:auto;padding-left:6px}

/* 简约版：2 列，紧凑 */
.pside-simple{grid-template-columns:repeat(2,1fr);min-width:0;grid-auto-rows:minmax(17px,auto);border-radius:6px}
.pside-simple .pcell{padding:1px 8px}
.pside-simple .pcell .name{font-size:11.5px}
.pside-simple .pcell .meta{font-size:8px}

/* 跨站马名 ruby 注音式（2026-12-25，horse-names.js 命中时由 cell() 输出）：
 * 译名为主名，原名（片假名/英文，含国别后缀）小字注上方，像假名注音。
 * rt 沿用 .name 的蓝/粉主色（m/f）加透明度弱化；行高不用改死值——
 * .pside 行高已是 minmax(auto)，只有含 ruby 的深代单行格子（26px 放不下
 * 译名+注音两层）会自动长到 ~31px，其余行保持原高度，整图不膨胀。 */
.pcell .name ruby{ruby-align:center}
.pcell .name rt{font-size:9px;font-weight:400;letter-spacing:.3px;line-height:1.15;opacity:.62;white-space:nowrap}
@media (max-width:768px){.pg-modal .pcell .name rt{font-size:7.5px}}

/* 简约版底条：FNo + 完整 5 代入口（同一行）· クロス 两列小表
 * 用 margin-top:auto 把它钉在卡片底部——卡片比内容高时（profile 三栏等高），
 * 空白留在网格与底条之间，而不是卡片下方的「假空白」。 */
.pfoot{margin-top:auto;padding-top:6px;border-top:1px dashed #ececec;font-size:10.5px;line-height:1.45;color:#525252;container-type:inline-size}
.pfoot-h{display:flex;align-items:center;gap:8px;min-width:0;flex-wrap:wrap}
.pfno{display:inline-flex;align-items:baseline;gap:3px;border:1px solid #d4d4d4;border-radius:99px;padding:0 6px;font-size:10px;line-height:16px;background:#fafafa;color:#404040;flex:none}
.pfno b{color:#0aa7a0;font-weight:700}
.plink{font-size:10.5px;color:#525252;white-space:nowrap;flex:none}
.plink b{color:#0aa7a0;font-weight:500}
.pcross{display:grid;grid-template-columns:1fr 1fr;gap:1px 10px;margin-top:4px}
.pcross>div{display:flex;align-items:baseline;gap:3px;min-width:0;font-size:10px;line-height:15px}
.pcross span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#404040}
.pcross i{font-style:normal;color:#8a8a8a;font-size:9px;flex:none}
.pcross .pnone{color:#a3a3a3}
/* 列数看「底条自身宽度」而不是视口：profile 三栏时卡片只有 ~230px，用 @media 会按视口 1440
 * 误判成 4 列，把 Storm Cat / Halo 全压成「S·」「H·」（iframe 时代靠 iframe 宽度蒙对过）。
 * 容器查询：窄卡 2 列、独立血统页/宽卡 4 列；卡片再窄到 240px 以下（三栏被挤）改 1 列，
 * 宁可多占一行也不把每格压成「Norther…」。不支持容器查询的浏览器一律 2 列（安全降级）。 */
@container (min-width:560px){.pcross{grid-template-columns:repeat(4,1fr)}}
@container (max-width:239px){.pcross{grid-template-columns:1fr}}

/* クロス行译名（2026-12-25）：弹窗 info 行的 .mcross 用 ruby 注原名（与格子同款）；
 * 名字与世代码 flex baseline 对齐（代码贴译名基线，不随 rt 抬高），条目间 gap 撑开；
 * 简约底条 .pcross 窄格只出译名、原名进 title（10px 小字放不下两层，也不加行高）。 */
.mcross{display:inline-flex;align-items:baseline;gap:5px}
.mcross ruby{ruby-align:center}
.mcross rt{font-size:9px;font-weight:400;letter-spacing:.3px;line-height:1.15;opacity:.6;white-space:nowrap}
.mcross .mcode{font-style:normal;font-size:11px;color:#737373;white-space:nowrap}

/* 弹窗横滚体：iOS 惯性滚动（触屏横滑更顺） */
.pg-modal-body{-webkit-overflow-scrolling:touch}
`;
  var st = document.createElement("style");
  st.textContent = css;
  document.head.appendChild(st);

  return { load, simpleHTML, simpleFoot, contentHeight, fullHTML, openModal, openModalNow, bindSimple, parseCross };
})();
