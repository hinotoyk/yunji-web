#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SP 结果页（race/nar.netkeiba.com/race/result.html）→ 规范比赛记录（**不经 db 马匹成绩页**）。

存在理由（2026-12 用户定稿）：db.netkeiba.com 的马匹成绩页（/horse/result/）对当天赛果滞后
2~3 天，`--day` 靠 SP 页「发现」到命中马之后，仍要回 db 取其逐场记录 —— db 不更新 → 新增 0 条。
本模块把取值也搬到 SP 页上，于是「发现」与「取值」同源同页：**发现即落库**，与 db 的更新节奏脱钩。

**它产出的记录与成绩页记录同字段同口径**（docs/SCHEMA.md §2），差异只在两处，都由本模块归一：
  1. 着差：SP 是馬身制（`クビ`/`1.3/4`）且相对前一名；db **马匹成绩页**是秒制（相对 1 着，1着取负差）。
     本模块用同页「タイム」列换算成与成绩页一致的秒值写入 `着差`，**原始馬身串另写 `馬身`**
     （`クビ`/`アタマ` 无法精确折马身，页面展示只用原值；详见 racelib.margin_value）。
  2. ペース：SP 页有 ラップタイム 表（200m 累计 + 单段），取「前半3F」与「末3F 之和」拼成
     `35.8-34.5`，与成绩页同式（无ラップ表的场次，如多数地方场 → 空串）。

SP 页拿不到 / 拿得到的字段（2026-12-01 全库 41 字段逐项对账，见 tests/compare_sp_fields.py）：
  · **字段归属（用户 2026-12-01 定稿）**：SP 侧只负责 `コース` 与 `騎手`/`調教師`（默认走人物页取正式全名）；
    `通過` / `ペース` / `賞金` 归 db 成绩页 —— 本模块对这三列**一律写空**，由补全段填空。
    原因：地方（NAR）结果表没有 `コーナー通過順` 列、障害战没有 lap 表、賞金 SP 只有本賞金阶梯（缺付加賞）。
  · 更准：コース（距离后的 `左 A`/`右 外 A`）——**netkeiba 2026-10 中改版去掉了括号**，成绩页那条
    `enrich_from_sp` 的括号正则因此失效（2026-11 中央记录 73/73 该列为空），SP 这条「取距离后第一段」不受影响。
  · 需归一：開催（`4回 東京 10日目` → `4東京10`；地方只留場名，与成绩页口径一致）、
    レース名（全角数字折半角、障害前置、特別戦补类别后缀）、斤量（`55.0` → `55`）、
    調教師（`美浦宮田` 去場所前缀 + 按 id 取正式全名）。

**速览语义（2026-12-01 用户定稿）**：本模块产出的记录带 `速览: "sp"`（`來源` 仍是 `netkeiba`——
同一站点的另一张页面，对账/统计口径不变）。这类记录**只服务比赛记录列表**（展示 + 列表筛选），
**不进任何派生计算**（収得賞金 / 通算成績_逐场 / 主勝鞍 / 时间线 / 日期图 / 统计）；
db 成绩页版本到达后，merge_races 把**整条速览记录换成 db 记录**（DB 拥有全部字段），此时才进计算。
`通過`/`ペース`/`賞金` 三列本模块恒为空 —— 速览只在列表里留白，等 db 版本替换。

用法（由 fetch_day.py 的落值段调用）:
    from sp_result import parse_page, build_record
    page = parse_page(html, domain="JRA")
    cb = build_record(page, row, 出走馬名, jockey_map={}, trainer_map={})
"""
import re
import sys

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
import common  # noqa: E402
import racelib  # noqa: E402
import fetch_races  # noqa: E402  复用 本賞金阶梯 / 人物页正式名归一 / 条件解析

PROVISIONAL_KEY = common.PREVIEW_KEY          # 速览标记字段（记录末位，模板外键；单源 = core/constants.py）
PROVISIONAL_VAL = common.PREVIEW_VAL
# 上がり3F 名次色 → 末脚（与 fetch_races.AGARI_MEDALS 同义，SP 页用 Bg* class）
AGARI_CLASS = {"BgYellow": "金", "BgBlue02": "银", "BgOrange": "铜"}
STATE_MAP = {"稍": "稍重", "不": "不良"}
# 厩舎单元格的場所前缀（SP 页 `<span class="Label1">美浦</span><a>宮田</a>`）；
# 无链接的页面上会拼成 `美浦宮田` 一段文字，故保留前缀剥离兜底。
STABLE_PREFIXES = ("美浦", "栗東", "地方", "海外", "北海道", "調教")

TIME_RE = re.compile(r"^(\d+):(\d+(?:\.\d+)?)$")
HORSE_RE = re.compile(r"/horse/(\d+)")
JOCKEY_RE = re.compile(r"/jockey/result/(?:recent/)?([0-9A-Za-z]+)")
TRAINER_RE = re.compile(r"/trainer/result/(?:recent/)?([0-9A-Za-z]+)")


def sec(t):
    """`1:58.5` / `58.5` → 秒（float）；无法解析 → None。"""
    t = (t or "").strip()
    m = TIME_RE.match(t)
    if m:
        return int(m.group(1)) * 60 + float(m.group(2))
    try:
        return float(t)
    except (TypeError, ValueError):
        return None


def fmt_sec(v):
    """秒差 → 成绩页同式字符串（1 位小数，`0.0` 不写符号）。"""
    if v is None:
        return ""
    if abs(v) < 0.05:
        return "0.0"
    return f"{v:.1f}"


def num(v):
    """数字串 → int/float（整数值的 float 折成 int，如 斤量 55.0 → 55）；空/非数字 → 原值。"""
    s = (v or "").strip().replace(",", "")
    if not s:
        return ""
    try:
        f = float(s)
    except (TypeError, ValueError):
        return v
    return int(f) if abs(f - round(f)) < 1e-9 else f


def _header_key(h):
    """SP 表头（含合并列别名）→ 规范键。"""
    if h.startswith("着順"):
        return "着順"
    if h == "枠":
        return "枠番"
    if h == "馬番":
        return "馬番"
    if h == "馬名":
        return "馬名"
    if h == "性齢":
        return "性齢"
    if h == "斤量":
        return "斤量"
    if h == "騎手":
        return "騎手"
    if h == "厩舎":
        return "厩舎"
    if h.startswith("タイム"):
        return "タイム"
    if h == "着差":
        return "着差"
    if h.startswith("単勝"):
        return "単勝"
    if h.startswith("人気"):
        return "人気"
    if h.startswith("馬体重"):
        return "馬体重"
    if h.startswith("コーナー"):
        return "通過"
    if h.startswith("後3"):
        return "上り"
    return ""


def _lap(html):
    """ラップタイム 表 → (前半3F, 末3F 之和)；无表/不足 4 段 → (None, None)。
    表结构：tr.Header 是 200m/400m/...，其后 tr.HaronTime 依次为**累计**与**单段**。"""
    soup = common.BeautifulSoup(html, "lxml")
    tbl = soup.find("table", class_=re.compile("Race_HaronTime"))
    if not tbl:
        return None, None
    trs = tbl.find_all("tr")
    rows = []
    for tr in trs:
        cells = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
        if cells:
            rows.append(cells)
    if len(rows) < 2 or len(rows[1]) < 4:
        return None, None
    cum, splits = rows[0], rows[1]                 # rows[0] 累计、rows[1] 单段（横向各 200m）
    first3 = sec(cum[2]) if len(cum) > 2 else None
    last3 = [sec(splits[i]) for i in range(max(0, len(splits) - 3), len(splits))]
    if first3 is None or any(v is None for v in last3):
        return None, None
    return first3, sum(last3)


def pace(html):
    """ラップタイム 表 → `35.8-34.5`（前半3F-末3F）；无表 → 空串。"""
    a, b = _lap(html)
    return f"{a:.1f}-{b:.1f}" if a is not None else ""


def _meta(html, domain):
    """比赛级元信息（SP 页 RaceData01/02 + 标题）。"""
    soup = common.BeautifulSoup(html, "lxml")
    d01 = soup.find("div", class_="RaceData01")
    d01_text = re.sub(r"\s+", " ", d01.get_text(" ", strip=True)) if d01 else ""
    d02 = soup.find("div", class_="RaceData02")
    d02_text = re.sub(r"\s+", " ", d02.get_text(" ", strip=True)) if d02 else ""
    title = soup.title.get_text(" ", strip=True) if soup.title else ""

    m = {
        "日付": "", "発走": "", "距離": "", "芝ダ": "", "コース": "",
        "天候": "", "馬場": "", "場名": "", "開催": "", "頭数": "", "R": "",
        "レース名": "", "venue_type": "中央" if domain == "JRA" else "地方",
    }
    dm = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", title)
    if dm:
        m["日付"] = f"{dm.group(1)}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}"
    rm = re.search(r"(\d{1,2})R", title)
    if rm:
        m["R"] = int(rm.group(1))
    hk = re.search(r"(\d{1,2}:\d{2})\s*発走", d01_text)
    if hk:
        m["発走"] = hk.group(1)
    sm = re.search(r"(芝|ダ|障)(\d+)m", d01_text)
    if sm:
        m["芝ダ"] = racelib.normalize_surface({"芝": "芝", "ダ": "ダ", "障": "障"}[sm.group(1)])
        m["距離"] = int(sm.group(2))
        # コース：距离后第一段（中央 `右 外 C` → `右外C`、地方 `(右)` → `右`）
        # 解析器单源 = racelib.course_from_racedata01（repair_course 补历史空值走同一份）
        m["コース"] = racelib.course_from_racedata01(d01_text)
    # 天候：中央是带 aria-label 的天气图标；地方是 `天候:曇` 文本
    wm = re.search(r'Icon_Weather[^>]*aria-label="([^"]+)"', html)
    if wm:
        m["天候"] = wm.group(1)
    else:
        tm = re.search(r"天候[:：]\s*(\S+)", d01_text)
        if tm:
            m["天候"] = tm.group(1)
    # 馬場：中央是 `<span class="Item03">良</span>`（芝）或 `Item04`（ダート）；
    # 地方多为 `Item04` 内含 `馬場:稍`，也有整段 `天候:曇 / 馬場:稍` 的形态
    bav = ""
    for cls in ("Item03", "Item04"):
        sp = soup.find("span", class_=cls)
        if sp:
            st = sp.get_text(" ", strip=True)
            mm = re.search(r"馬場[:：]\s*(\S+)", st)
            bav = mm.group(1) if mm else st.strip().strip("/").strip()
            break
    if not bav:
        mm = re.search(r"馬場[:：]\s*(\S+)", d01_text)
        bav = mm.group(1) if mm else ""
    m["馬場"] = STATE_MAP.get(bav, bav)

    for v in racelib.JRA_VENUES | racelib.NAR_VENUES:
        if v in d02_text:
            m["場名"] = v
            break
    km = re.search(r"(\d+)回\s*(\S+?)\s*(\d+)日目", d02_text)
    if km:
        if m["venue_type"] == "地方":
            m["開催"] = m["場名"] or km.group(2)     # 成绩页地方记录只写場名（实测 107 条全如此）
        else:
            m["開催"] = f"{km.group(1)}{km.group(2)}{km.group(3)}"
    nm = re.search(r"(\d+)頭", d02_text)
    if nm:
        m["頭数"] = int(nm.group(1))
    h1 = soup.find("h1", class_=re.compile("RaceName")) or soup.find("h1")
    nm = re.sub(r"\s+", " ", h1.get_text(" ", strip=True)).strip() if h1 else ""
    if not nm:
        # 障害戦・一部地方場は h1 が空 → 标题首段（`障害３歳以上未勝利 結果・払戻 | ...`）
        nm = re.sub(r"\s+", "", re.split(r"\s*結果", title)[0]) if title else ""
    nm = racelib._fold_fullwidth(nm)
    if "障害" in nm and not nm.startswith("障害"):
        # 障害戦：标题写 `3歳以上障害未勝利`，成绩页写 `障害3歳以上未勝利` → 统一后置者
        nm = "障害" + nm.replace("障害", "")
    m["レース名"] = nm
    if m["場名"]:
        m["venue_type"] = racelib.venue_type(m["場名"])
    return m, d02_text


def parse_page(html, domain="JRA", race_id=""):
    """SP 结果页 → {meta, rows}；rows 每项含 着差(秒，已换算) / 末脚 / jockey_id / trainer_id。"""
    meta, d02_text = _meta(html, domain)
    meta["race_id"] = race_id
    icon_m = re.search(r"Icon_GradeType(\d+)", html or "")
    page = {"meta": meta, "rows": [], "_html": html or "", "_d02": d02_text,
            "_icon": icon_m.group(1) if icon_m else None}
    soup = common.BeautifulSoup(html, "lxml")
    tbl = soup.find("table", class_=re.compile("RaceTable01")) or soup.find("table", class_=re.compile("HorseList"))
    if not tbl:
        return page
    ths = [re.sub(r"\s+", "", th.get_text(" ", strip=True)) for th in tbl.find_all("th")]
    idx = {}
    for i, h in enumerate(ths):
        k = _header_key(h)
        if k and k not in idx:
            idx[k] = i
    if not {"着順", "馬名"} <= set(idx):
        return page

    rows = []
    for tr in tbl.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) <= max(idx.values()):
            continue
        name_td = tds[idx["馬名"]]
        a = name_td.find("a", href=True)
        hk = HORSE_RE.search(a["href"]) if a else None
        if not hk:
            continue

        def g(k):
            i = idx.get(k)
            return tds[i].get_text(" ", strip=True).strip() if (i is not None and i < len(tds)) else ""

        jm = tds[idx["騎手"]].find("a", href=True) if "騎手" in idx else None
        tm_ = tds[idx["厩舎"]].find("a", href=True) if "厩舎" in idx else None
        jname = tds[idx["騎手"]].find("span", class_=re.compile("JockeyName"))
        tname = tds[idx["厩舎"]].find("span", class_=re.compile("TrainerName"))
        bw = re.search(r"(\d+)\s*(?:\(([+-]?\d+)\))?", g("馬体重"))
        foot = ""
        if "上り" in idx:
            for c in tds[idx["上り"]].get("class") or ():
                if c in AGARI_CLASS:
                    foot = AGARI_CLASS[c]
                    break
        rows.append({
            "nk_id": hk.group(1),
            "馬名": name_td.get_text(" ", strip=True).strip(),
            "着順": g("着順"), "枠番": g("枠番"), "馬番": g("馬番"),
            "性齢": g("性齢"), "斤量": g("斤量"),
            "騎手": (jname.get_text(" ", strip=True).strip() if jname else g("騎手")),
            "jockey_id": (JOCKEY_RE.search(jm["href"]).group(1)
                          if jm and JOCKEY_RE.search(jm["href"]) else ""),
            "厩舎": (tname.get_text(" ", strip=True).strip() if tname else g("厩舎")),
            "trainer_id": (TRAINER_RE.search(tm_["href"]).group(1)
                           if tm_ and TRAINER_RE.search(tm_["href"]) else ""),
            "タイム": g("タイム"), "着差": racelib.margin_value(g("着差")),
            "単勝": g("単勝"), "人気": g("人気"),
            "馬体重": bw.group(1) if bw else "",
            "増減": (bw.group(2) if bw and bw.group(2) is not None else ""),
            "通過": g("通過"), "上り": g("上り"), "末脚": foot,
        })

    # 着差：SP 原文是馬身制且相对前一名 → 用同页タイム换算成成绩页的秒制（相对1着；1着取对2着的负差）
    times = {}
    for r in rows:
        res = racelib.normalize_result(r["着順"])
        t = sec(r["タイム"])
        if isinstance(res, int) and t is not None and res not in times:
            times[res] = t
    t1 = times.get(1)
    for r in rows:
        res = racelib.normalize_result(r["着順"])
        t = sec(r["タイム"])
        if t1 is None or t is None or not isinstance(res, int):
            r["着差秒"] = ""
        elif res == 1:
            t2 = times.get(2)
            r["着差秒"] = fmt_sec(t - t2) if t2 is not None else ""
        else:
            r["着差秒"] = fmt_sec(t - t1)
    meta["ペース"] = pace(html)
    # 頭数：D02 的 `N頭` 把 取消/除外 的马也算进去，成绩页是实际出走数 → 按名单重数
    ran = sum(1 for r in rows if racelib.normalize_result(r["着順"]) not in ("取消", "除外"))
    if ran:
        meta["頭数"] = ran
    page["rows"] = rows
    return page


def _strip_stable_prefix(name):
    """`美浦宮田` / `美浦 宮田` → `宮田`（无 trainer_id 时的兜底）。"""
    s = (name or "").strip()
    for p in STABLE_PREFIXES:
        if s.startswith(p):
            return s[len(p):].strip()
    return s


def build_record(page, row, horse_name, date_hint="", jockey_map=None, trainer_map=None):
    """SP 页单行 → 速览记录（字段序 = common.RACE_RECORD_ORDER；带 `速览: sp` 标记）。
    jockey_map / trainer_map 传入即按 id 抓人物页取正式全名（与成绩页路径同值）；传 None 则不抓。"""
    meta = page["meta"]
    name = horse_name or row.get("馬名", "")
    cond_name = racelib.race_meta_from_name(meta.get("レース名", ""))[1]
    vt = meta.get("venue_type", "")
    sex_m = re.match(r"^(牡|牝|セ|セン)\s*(\d{1,2})$", racelib._fold_fullwidth(re.sub(r"\s+", "", row.get("性齢", ""))))
    result = racelib.normalize_result(row.get("着順", ""))

    ladder = None
    venue_t = meta.get("場名", "")
    if vt == "地方":
        ladder = fetch_races.parse_honsho_nar(page.get("_html") or "") or None
    else:
        ladder = fetch_races.parse_honsho(page.get("_html") or "") or None
    grade = racelib.race_grade_resolve(page.get("_icon"), meta.get("レース名", ""), vt)
    cond = racelib.cond_from_racedata02(_d02_text(page)) or cond_name
    marks = racelib.marks_from_racedata02(_d02_text(page))   # 条件記号/開放/交流/限定/負磅（场次级，存日文原值）

    cb = {
        "日付": meta.get("日付") or date_hint,
        "発走": meta.get("発走", ""),
        "出走馬名": name,
        "性": ("セ" if sex_m.group(1).startswith("セ") else sex_m.group(1)) if sex_m else "",
        "年齢": sex_m.group(2) if sex_m else "",
        "開催": meta.get("開催", ""),
        "場名": venue_t,
        "R": meta.get("R", ""),
        "コース": meta.get("コース", ""),
        "レース名": full_race_name(meta.get("レース名", ""), grade, cond),
        "格": grade,
        "条件": cond,
        # 条件記号组（2026-12）：与 条件 正交 —— 条件=班次名，这组=出走资格/交流/限定/负重方式。
        # 解析器单源 = racelib.marks_from_racedata02（db 富化路径 enrich_from_sp / repair_marks 走同一份）
        "条件記号": marks["条件記号"],
        "開放": marks["開放"],
        "交流": marks["交流"],
        "限定": marks["限定"],
        "負磅": marks["負磅"],
        "距離": meta.get("距離", ""),
        "芝ダ": meta.get("芝ダ", ""),
        "馬場": meta.get("馬場", ""),
        "天候": meta.get("天候", ""),
        "斤量": num(row.get("斤量")),
        "枠番": num(row.get("枠番")),
        "馬番": num(row.get("馬番")),
        "頭数": meta.get("頭数", ""),
        "人気": num(row.get("人気")),
        "単勝": num(row.get("単勝")),
        "結果": result,
        "タイム": row.get("タイム", ""),
        "上り": row.get("上り", ""),
        "末脚": row.get("末脚", ""),
        "着差": row.get("着差秒", ""),
        # 馬身：比赛页着差列原值（相对前一名，1者空）——与 `着差`（秒）并存，展示走这一列
        "馬身": row.get("着差", ""),
        # ── 以下三列 SP 页拿不到（或口径不全）→ 速览记录留空，等 db 版本整条替换时自然带上。
        #    理由：通過 地方场无该列、ペース 障害战无 lap 表；賞金 SP 只有本賞金阶梯，
        #    缺付加賞（重赏/OP 入着差 0.6%~1.0%）。
        "通過": "",
        "ペース": "",
        "馬体重": num(row.get("馬体重")),
        "増減": row.get("増減", ""),
        "賞金": "",
        "本賞金": 0,
        "騎手": row.get("騎手", ""),
        "調教師": _strip_stable_prefix(row.get("厩舎", "")),
        "jockey_id": row.get("jockey_id", ""),
        "trainer_id": row.get("trainer_id", ""),
        "venue_type": vt,
        "race_id": meta.get("race_id", ""),
        "photo": "",
        "來源": "netkeiba",          # 同一站点另一张页面：对账/统计口径不变
        PROVISIONAL_KEY: PROVISIONAL_VAL,
    }
    # 格：图标优先（重赏/特別班赛），与成绩页路径同源（enrich_from_sp 同一函数）
    if jockey_map is not None:
        fetch_races.resolve_jockey(cb, jockey_map)
    if trainer_map is not None:
        fetch_races.resolve_trainer(cb, trainer_map)
        if not cb["調教師"]:
            cb["調教師"] = _strip_stable_prefix(row.get("厩舎", ""))

    if racelib.needs_honsho(cb) and ladder and isinstance(result, int) and 1 <= result <= len(ladder):
        cb["本賞金"] = ladder[result - 1]
    return common.order_record(cb)


def _d02_text(page):
    """条件串所需 RaceData02 文本（parse_page 时缓存，避免重复解析）。"""
    return page.get("_d02", "")


# 纯条件戦的赛名本身就带类别（`3歳以上1勝クラス` / `3歳以上C4ー2` / `障害3歳以上未勝利`）→ 不加括号
_COND_NAME_RE = re.compile(r"(^\d+歳|[1-3]勝クラス|未勝利|新馬|^C\d)")


def full_race_name(name, grade, cond):
    """SP 页 `レース名` → 成绩页同式：特別戦/重赏补回类别后缀。
    SP 的 h1 只有赛名本身（`磐梯山特別` / `菊花賞`），成绩页写 `磐梯山特別(1勝クラス)` / `菊花賞(GI)`；
    纯条件戦两边同名、不加括号（2026-12 实测 40 场对账：此规则与成绩页逐条相等）。"""
    name = (name or "").strip()
    if not name or "(" in name or "（" in name:
        return name
    cls = grade or ""
    if not cls:
        mm = re.search(r"(1勝クラス|2勝クラス|3勝クラス)$", cond or "")
        if mm:
            cls = mm.group(1)
        else:
            mm = re.match(r"一般(.+)$", cond or "")
            if mm:
                cls = mm.group(1)
    if not cls or cls in name or _COND_NAME_RE.search(name):
        return name
    return f"{name}({cls})"
