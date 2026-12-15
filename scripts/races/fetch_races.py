#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""成绩页增量抓取（竞赛流水线第 2 环）：netkeiba 成绩页 → _tmp/races/races.json。

目标马（满足任一即抓）：判变马（_tmp/changed.json，通算成績有变化）∪ 尚无 races 文件（首次初始化，
含上次抓取失败没建文件的）∪ 数据缺失（已有文件但实际出赛数 < 通算成績应有战数）∪ --force 全部有 nk_id 的马。
  「数据缺失」判变是核心兜底：通算成績字符串没变、但出赛数对不上（落了空文件 / 只并入了台账海外记录）
  也会自动补拉，不会出现「永远拉不到成绩」。
解析逐场记录 → 与已有 races 文件按比赛键去重 → 只把**新增记录**写缓存：
  races.json（新增，首次运行时即全部）· failures.json（错误，追加）·
  trainers.json / jockeys.json（SP 页厩舎名可能截断、成绩页骑手列是简名 → 按 id 抓人物页归一正式名；
  jockeys 运行时先读作初始映射，可跳过已抓过的骑手页）
每条新增记录再抓一次 SP 比赛结果页（同场多马共享页缓存）一次性回填 格/条件、厩舎→調教師(+trainer_id)、
本賞金、発走 + コース表记、性/年齢（成绩页无「性齢」列，故只能从 SP 页取）。
增量只增不覆盖；--force 时对已有记录回填缺失字段并另写 races_full.json（整体替换用）。
未出赛/结构异常 → 空列表缓存（标记已检查，不阻塞后续环节）；详情字段由 merge_races 统一回填 basic.json。

字段口径见 docs/SCHEMA.md §2，流程与限速见 README「维护与排障」。
用法: python fetch_races.py [--limit N] [--force] [--id 1,2] [--since N]
"""
import argparse
import json
import re
import sys
import time
from datetime import date, timedelta

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
import common  # noqa: E402
from core import text  # noqa: E402
import racelib  # noqa: E402

# netkeiba 状态简写 → 全称（馬場列）
STATE_MAP = {"稍": "稍重", "不": "不良"}

# 通算成績 如 '5戦1勝 [ 1-0-0-4 ]'，战数 = 主口径(中央+地方)出赛数
START_RE = re.compile(r"(\d+)戦")

# 本賞金阶梯 / 賞金列都是「万円」记法 → 统一换算成円（1万円 = 10000 円）
MAN_TO_YEN = 10000
# 上がり3F 名次色（netkeiba 成绩页 td.rank_1/2/3）→ 末脚状态。
# 口径 = 全场「上り」按不同用时密集排名：并列共用同一名次（1 着 34.5 与 4 着 34.5 同为 rank_3）；
# 与 SP 结果页 BgYellow/BgBlue02/BgOrange 同义。只读取已抓页面上的 class，不新增任何请求。
AGARI_MEDALS = {"rank_1": "金", "rank_2": "银", "rank_3": "铜"}
# 中央/海外 SP 页：`本賞金:4100,1600,1000,620,410万円`（1着~5着）
HONSHO_RE = re.compile(r"本賞金:([\d,]+(?:,[\d,]+)*)万円")
# 地方 NAR SP 页：`本賞金:10000.0、3500.0、2000.0万円`（十进制浮点、顿号分隔）
NAR_HONSHO_RE = re.compile(r"本賞金:([\d.,]+(?:[、,][\d.,]+)*)万円")


def parse_honsho(html):
    """中央/海外 SP 页 → 本賞金阶梯 [1着,2着,3着,4着,5着]（円）；找不到返回 None。"""
    m = HONSHO_RE.search(html or "")
    if not m:
        return None
    try:
        return [int(x.replace(",", "")) * MAN_TO_YEN for x in m.group(1).split(",")]
    except (ValueError, TypeError):
        return None


def parse_honsho_nar(html):
    """地方 NAR SP 页 → 本賞金阶梯 [1着,2着,3着,4着,5着]（円）；找不到返回 None。"""
    m = NAR_HONSHO_RE.search(html or "")
    if not m:
        return None
    try:
        vals = []
        for x in re.split(r"[、,]", m.group(1)):
            x = x.strip()
            if x:
                vals.append(int(float(x) * MAN_TO_YEN))
        return vals or None
    except (ValueError, TypeError):
        return None


def expected_starts(h):
    """通算成績 → 应有出赛数（netkeiba 通算 = 成绩页全部场次，含海外）。"""
    m = START_RE.search(h.get("通算成績") or "")
    return int(m.group(1)) if m else 0


def actual_starts(recs):
    """races 文件里的实际出赛数（**不含速览记录**）：結果为名次(int)/中止/失格 都算出赛，
    取消/除外 不出走；全部场地都算（与 netkeiba 通算口径一致）。
    速览记录是 SP 当天先落的展示用副本（通算成績 来自 db 详情页，不含未来场次），
    把它算进来会让「数据缺失」判定失真 → 统一用 common.for_calc 剔除。
    兼容历史单字 DNF（中/失），新数据已归一为全称（中止/失格）。"""
    n = 0
    for r in common.for_calc(recs):
        res = r.get("結果")
        if isinstance(res, int) or res in ("中止", "失格", "中", "失"):
            n += 1
    return n


def agari_medal(td):
    """上り单元格 → 末脚状态（金/银/铜）；无 rank_1/2/3 class → ""。
    该 class 由 netkeiba 场次级计算，页面已抓即得，不额外发请求。"""
    for cls in (td.get("class") or ()):
        if cls in AGARI_MEDALS:
            return AGARI_MEDALS[cls]
    return ""


def parse_races(html):
    """netkeiba 成绩页（/horse/result/{id}/）→ 逐场原始记录（含稳定 race_id/jockey_id）。
    列：日付/開催/天気/R/レース名/映像/頭数/枠番/馬番/オッズ/人気/着順/騎手/斤量/距離/
    馬場(芝ダ)/状態/タイム/着差/通過/ペース/上り/馬体重/賞金。
    末脚 = 上り td.rank_1/2/3 → 金/银/铜（全场密集排名、并列同名次），无 class → ""。"""
    soup = common.BeautifulSoup(html, "lxml")
    tbl = soup.find("table", class_=re.compile("db_h_race_results"))
    if not tbl:
        return []
    ths = [th.get_text(" ", strip=True).replace(" ", "") for th in tbl.find_all("th")]
    idx = {n: i for i, n in enumerate(ths)}
    # 必填列最小集（2026-10 決定）：仅缺这些才整页放弃（返回 []）；其余列一律可选，
    # 缺失只让对应字段为空。注意本页没有「馬名」列（马名来自 basic.json；台账必填列见 fetch_ledger.py REQUIRED）。
    required_cols = ("日付", "レース名")
    if any(n not in idx for n in required_cols):
        return []  # 页面结构变化 → 视为无记录，交由调用方告警
    venues = racelib.JRA_VENUES | racelib.NAR_VENUES

    def num(v):
        try:
            return int(v)
        except (ValueError, TypeError):
            try:
                return float(v)
            except (ValueError, TypeError):
                return v or ""

    def link_id(td, pattern):
        a = td.find("a", href=True)
        if not a:
            return ""
        m = re.search(pattern, a["href"])
        return m.group(1) if m else ""

    out = []
    last_col = max(idx.values())        # 表头最后一列下标：td 数不够的行取不到值 → 跳过
    for tr in tbl.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) <= last_col:
            continue
        c = lambda n: tds[idx[n]].get_text(" ", strip=True) if n in idx else ""  # noqa: E731
        m = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})$", c("日付"))
        if not m:
            continue
        date_n = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        kai = c("開催")
        venue = next((v for v in venues if v in kai), "")
        if not venue and kai:      # 海外/未收录開催 → 去 R 号等噪音后原值作场名（海外不设白名单）
            venue = re.sub(r"[(（][^)）]*[)）]|[0-9０-９]|\s", "", kai)
        m2 = re.match(r"^(芝|ダ|障)(\d+)$", c("距離"))
        if m2:
            surf = {"芝": "芝", "ダ": "ダート", "障": "障害"}[m2.group(1)]
            dist = int(m2.group(2))
        else:
            surf, dist = "", c("距離")
        r_raw = c("着順")
        try:
            result = int(r_raw)
        except ValueError:
            result = r_raw  # 中止/取消/除外/失格
        bw_m = re.search(r"(\d+)(\(([+-]?\d+)\))?", c("馬体重"))
        bw_v, bw_d = "", ""
        if bw_m:
            bw_v = int(bw_m.group(1))
            bw_d = bw_m.group(3) or ""
        out.append({
            "日付": date_n, "開催": kai, "場名": venue, "天気": c("天気"), "R": num(c("R")),
            "レース名": c("レース名"), "頭数": num(c("頭数")), "枠番": num(c("枠番")),
            "馬番": num(c("馬番")), "オッズ": num(c("オッズ")), "人気": num(c("人気")),
            "着順": result, "騎手": c("騎手"), "斤量": num(c("斤量")),
            "距離": dist, "馬場": surf, "状態": c("馬場"),
            "タイム": c("タイム"), "着差": c("着差"), "通過": c("通過"),
            "ペース": c("ペース"), "上り": c("上り"),
            "末脚": agari_medal(tds[idx["上り"]]) if "上り" in idx else "",
            "馬体重": bw_v, "増減": bw_d, "賞金": num(c("賞金")),
            "race_id": link_id(tds[idx["レース名"]], r"/race/([0-9A-Za-z]+)/") if "レース名" in idx else "",
            "jockey_id": link_id(tds[idx["騎手"]], r"/jockey/result/(?:recent/)?([0-9A-Za-z]+)/") if "騎手" in idx else "",
        })
    out.sort(key=lambda r: r["日付"], reverse=True)
    return out


def to_contract_b(rec, horse_name):
    """成绩页原始记录 → 规范记录（赏金 万円→円；着順 文本→int/DNF；附 格/条件/venue_type/race_id）。"""
    grade, cond = racelib.race_meta_from_name(rec.get("レース名", ""))
    state_raw = (rec.get("状態") or "").strip()
    state = STATE_MAP.get(state_raw, state_raw)
    result = racelib.normalize_result(rec.get("着順", ""))
    try:
        prize_yen = int(float(str(rec.get("賞金")).replace(",", "")) * MAN_TO_YEN)
    except (ValueError, TypeError):      # 空串 / None / 非数字 → 无赏金
        prize_yen = ""
    return {
        "日付": rec.get("日付", ""), "発走": "", "出走馬名": horse_name,
        "性": "", "年齢": "",        # 由 enrich_from_sp 拆 SP 结果页「性齢」列回填（成绩页无此列）
        "開催": rec.get("開催", ""), "場名": rec.get("場名", ""),
        "R": rec.get("R", ""), "コース": "", "レース名": rec.get("レース名", ""),
        "格": grade, "条件": cond,
        "距離": rec.get("距離", ""), "芝ダ": racelib._normalize_surface(rec.get("馬場", "")),
        "馬場": state, "天候": rec.get("天気", ""),
        "斤量": rec.get("斤量", ""), "枠番": rec.get("枠番", ""), "馬番": rec.get("馬番", ""),
        "頭数": rec.get("頭数", ""),
        "人気": rec.get("人気", ""), "単勝": rec.get("オッズ", ""), "結果": result,
        "タイム": rec.get("タイム", ""), "上り": rec.get("上り", ""), "末脚": rec.get("末脚", ""),
        "着差": rec.get("着差", ""),
        "馬身": "",          # db 成绩页无馬身列（只有秒制着差）→ 由 enrich_from_sp 回填
        "通過": rec.get("通過", ""), "ペース": rec.get("ペース", ""),
        "馬体重": rec.get("馬体重", ""), "増減": rec.get("増減", ""), "賞金": prize_yen,
        "本賞金": 0,
        "騎手": rec.get("騎手", ""), "調教師": "",
        "jockey_id": rec.get("jockey_id", ""), "trainer_id": "",
        "venue_type": racelib.venue_type(rec.get("場名", "")),
        "race_id": rec.get("race_id", ""), "photo": "", "來源": "netkeiba",
    }


def enrich_from_sp(cb, sp_html):
    """从 SP 比赛结果页补全一条新增记录：格/条件 + 厩舎→(調教師,trainer_id) + 本賞金（重赏 1/2着）
    + 発走 + コース表记（RaceData01：`12:40発走 / 芝2000m (右 A)` → 発走=12:40、コース=右A）
    + 性/年齢（该行「性齢」列 `セ3` → 性=セ、年齢=3；成绩页没这一列）。
    sp_html 由调用方提供（同场多马共享页缓存）；无页面/抓取失败 → 名字解析兜底，不阻塞入库。"""
    name = cb.get("レース名", "")
    venue = cb.get("venue_type", "")

    if not sp_html:       # 无页面/抓取失败 → 名字解析兜底，発走/コース 留空，不阻塞入库
        cb["格"] = racelib.race_grade_resolve(None, name, venue)
        cb["条件"] = racelib.race_meta_from_name(name)[1]
        cb["発走"] = ""
        cb["コース"] = ""
        cb.update(racelib.marks_from_racedata02(""))   # 条件記号组置空：键集与 SP 路径一致（缺页面不丢结构）
        return
    soup = common.BeautifulSoup(sp_html, "lxml")
    icon_m = re.search(r"Icon_GradeType(\d+)", sp_html)
    icon = icon_m.group(1) if icon_m else None
    d02 = soup.find("div", class_="RaceData02")
    d02_text = d02.get_text(" ", strip=True) if d02 else ""
    cb["格"] = racelib.race_grade_resolve(icon, name, venue)
    cb["条件"] = racelib.cond_from_racedata02(d02_text) or racelib.race_meta_from_name(name)[1]
    # 条件記号组（条件記号/開放/交流/限定/負磅）：与 `条件` 同一段 RaceData02 文本，零额外请求；
    # 解析器单源 = racelib.marks_from_racedata02（速览路径 sp_result.parse_page 与 repair_marks 同款）
    cb.update(racelib.marks_from_racedata02(d02_text))

    d01 = soup.find("div", class_="RaceData01")
    d01_text = d01.get_text(" ", strip=True) if d01 else ""
    hak = re.search(r"(\d{1,2}:\d{2})\s*発走", d01_text)
    if hak:
        cb["発走"] = hak.group(1)
    # コース：解析器单源 = racelib.course_from_racedata01（2026-10 改版去掉括号后，旧括号正则
    # 失效导致 2026-11 中央记录该列全空；repair_course.py 补历史空值走同一份）
    cb["コース"] = racelib.course_from_racedata01(d01_text)

    tname, tid = find_stable_cell(soup, cb)
    sex, age = sexage_from_sp(soup, cb)      # 同一行的「性齢」列 → 性 / 年齢
    if not tname or not tid or not sex:      # SP 马表无数据行（整场取消等）→ db 比赛页兜底
        db_t, db_tid, db_sex, db_age = trainer_sexage_from_db_race(cb)
        tname = tname or db_t
        tid = tid or db_tid
        sex = sex or db_sex
        age = age or db_age
    if tname:
        cb["調教師"] = tname
    if tid:
        cb["trainer_id"] = tid
    if sex and not (cb.get("性") or "").strip():
        cb["性"] = sex
    if age and not str(cb.get("年齢") or "").strip():
        cb["年齢"] = age

    # 馬身：db 成绩页没有这列（只有秒制着差）→ 同页「着差」列补。1着为空是 netkeiba 口径，不填 0
    if not str(cb.get("馬身") or "").strip():
        cb["馬身"] = margin_from_sp(soup, cb)

    if racelib.needs_honsho(cb):
        ladder = parse_honsho_nar(sp_html) if (venue or "").strip() == "地方" else parse_honsho(sp_html)
        if ladder and isinstance(cb.get("結果"), int) and 1 <= cb["結果"] <= len(ladder):
            cb["本賞金"] = ladder[cb["結果"] - 1]


def trainer_id_from_db_race(rid, hname):
    """db 域比赛页兜底：部分地方场 SP 页厩舎只有文字没有链接，
    改抓 db.netkeiba.com/race/{rid}/，按马名在该页定位行 → 取该行 trainer id。失败返回空串。"""
    if not rid or not hname:
        return ""
    try:
        html = common.fetch(f"https://db.netkeiba.com/race/{rid}/")
    except Exception:
        return ""
    m = re.search(r'<a[^>]+href="[^"]*/horse/[0-9A-Za-z]+/"[^>]*title="{}"'.format(re.escape(hname)), html or "")
    if not m:
        return ""
    row_start = html.rfind("<tr", 0, m.start())
    row_end = html.find("</tr>", m.start())
    if row_start < 0 or row_end < 0:
        return ""
    tm = re.search(r"/trainer/result/(?:recent/)?([0-9A-Za-z]+)", html[row_start:row_end])
    return tm.group(1) if tm else ""


def trainer_sexage_from_db_race(cb):
    """db 域比赛页兜底（SP 结果页马表无数据行时，如整场取消的 NAR 赛事）：
    按馬名定位行 → (調教師, trainer_id, 性, 年齢)；調教師单元格的「[地]」所属标剥掉，
    trainer_id 取调教师链接（/trainer/result/...）。失败返回四空串。"""
    rid = cb.get("race_id") or ""
    hname = cb.get("出走馬名") or ""
    if not rid or not hname:
        return "", "", "", ""
    try:
        html = common.fetch(f"https://db.netkeiba.com/race/{rid}/")
    except Exception:
        return "", "", "", ""
    soup = common.BeautifulSoup(html or "", "lxml")
    tbl = soup.find("table", class_=re.compile("race_table_01"))
    if not tbl:
        return "", "", "", ""
    ths = [re.sub(r"\s+", "", th.get_text(" ", strip=True)) for th in tbl.find_all("th")]
    idx = {n: i for i, n in enumerate(ths) if n}
    if not {"馬名", "調教師"} <= set(idx):
        return "", "", "", ""
    for tr in tbl.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) <= max(idx["馬名"], idx["調教師"]):
            continue
        if tds[idx["馬名"]].get_text(" ", strip=True) != hname:
            continue
        cell = tds[idx["調教師"]]
        tname = re.sub(r"^\[[^\]]+\]", "", re.sub(r"\s+", "", cell.get_text(" ", strip=True)))
        a = cell.find("a", href=True)
        tm = re.search(r"/trainer/result/(?:recent/)?([0-9A-Za-z]+)", a["href"] or "") if a else None
        tid = tm.group(1) if tm else ""
        sex, age = "", ""
        if "性齢" in idx and idx["性齢"] < len(tds):
            v = racelib._fold_fullwidth(re.sub(r"\s+", "", tds[idx["性齢"]].get_text("", strip=True)))
            sm = SEXAGE_RE.match(v)
            if sm:
                sex = "セ" if sm.group(1).startswith("セ") else sm.group(1)
                age = sm.group(2)
        return tname, tid, sex, age
    return "", "", "", ""


def find_race_row(soup, cb):
    """SP 页马表（RaceTable01，兜底 HorseList）→ 该马所在行 (tds, 表头索引)；找不到 → (None, {})。
    优先按 馬番 匹配，兜底按 馬名（取消/除外 行常缺馬番）。厩舎与 性齢 都从这一行取。"""
    tbl = soup.find("table", class_=re.compile("RaceTable01")) or soup.find("table", class_=re.compile("HorseList"))
    if not tbl:
        return None, {}
    ths = [re.sub(r"\s+", "", th.get_text(" ", strip=True)) for th in tbl.find_all("th")]
    idx = {n: i for i, n in enumerate(ths) if n}
    if not ({"馬番", "馬名"} <= set(idx)):
        return None, {}
    want = str(cb.get("馬番") or "").strip()
    hname = cb.get("出走馬名") or ""
    for tr in tbl.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) <= max(idx.values()):
            continue
        num = tds[idx["馬番"]].get_text(" ", strip=True).strip()
        if not ((want and num == want) or (not want and tds[idx["馬名"]].get_text(" ", strip=True) == hname)):
            continue
        return tds, idx
    return None, {}


SEXAGE_RE = re.compile(r"^(牡|牝|セ|セン)\s*(\d{1,2})$")


def sexage_from_sp(soup, cb):
    """SP 结果页「性齢」列 → (性, 年齢)；缺列/找不到行 → ("", "")。
    实测 中央(GI/GII/未勝利) / 地方(金沢・園田) / 海外(デルマー) 与 取消・除外 行的结果表
    第 5 列恒为 性齢（`牡3`/`牝5`/`セ3`），セン 归一为 セ 与台账记录同口径。"""
    tds, idx = find_race_row(soup, cb)
    i = idx.get("性齢")
    if not tds or i is None or i >= len(tds):
        return "", ""
    v = racelib._fold_fullwidth(re.sub(r"\s+", "", tds[i].get_text("", strip=True)))
    m = SEXAGE_RE.match(v)
    if not m:
        return "", ""
    return ("セ" if m.group(1).startswith("セ") else m.group(1)), m.group(2)


def margin_from_sp(soup, cb):
    """SP 结果页「着差」列 → 馬身原值（`1.1/4`/`クビ`/`大差`；1着为空）。
    db 马匹成绩页只有秒制着差，馬身只能从比赛页取 —— 故本条与 性齢/厩舎 同源于同一张页。
    非入着（中止/取消/除外/失格）该列恒空，不另行判断。"""
    tds, idx = find_race_row(soup, cb)
    i = idx.get("着差")
    if not tds or i is None or i >= len(tds):
        return ""
    return racelib.margin_value(tds[i].get_text("", strip=True))


def find_stable_cell(soup, cb):
    """SP 页马表 → 该马所在行的厩舎单元格 → (调教师名, trainer_id)。
    厩舎名去掉場所前缀（美浦/栗東/北海道…），可能被截断。
    厩舎只有文字无链接（部分地方场）→ 按马名去 db 域比赛页兜底取 trainer_id。"""
    tds, idx = find_race_row(soup, cb)
    if not tds or "厩舎" not in idx:
        return "", ""
    cell = tds[idx["厩舎"]]
    a = cell.find("a", href=True)
    # 注意：netkeiba 新式 id 为字母数字混合（如 a027e），不能用纯数字正则
    m = re.search(r"/trainer/result/(?:recent/)?([0-9A-Za-z]+)", a["href"] or "") if a else None
    raw = cell.get_text(" ", strip=True)
    parts = raw.split(None, 1)
    tname = parts[1].strip() if len(parts) > 1 else raw
    tid = m.group(1) if m else ""
    if not tid and tname:
        tid = trainer_id_from_db_race(cb.get("race_id") or "", cb.get("出走馬名") or "")
    return tname, tid


def fetch_trainer_name(tid):
    """调教师页（db.netkeiba.com/trainer/result/recent/{id}/）→ 正式全名。
    <title>手塚貴久の調教師成績｜競馬データベース - netkeiba.com</title>；失败返回空串。"""
    try:
        html = common.fetch(f"https://db.netkeiba.com/trainer/result/recent/{tid}/")
        return text.person_from_title(html, "調教師")
    except Exception:
        return ""
    finally:
        time.sleep(common.sleep_for("https://db.netkeiba.com/"))


def resolve_trainer(cb, trainer_map):
    """调教师正式名归一：SP 页厩舎名可能截断（手塚久 vs 手塚貴久），
    按 trainer_id 查/抓调教师页建映射（按 id 缓存，不重复抓）。

    **没有 trainer_id 就什么都不写**（2026-11-13 决定）：原实现在此时回退 basic.json 的马级
    调教师，而马级 = 「本马当前调教师」——历史场次会被写成另一个人的名字，是**错值**不是空值
    （全流程重放实测：6 场阪神赛事被写成现任地方调教师）。宁缺勿错：抓不到就留空，
    或保留 SP 页给的当日厩舎原文。"""
    tid = (cb.get("trainer_id") or "").strip()
    if not tid:
        return                        # 没有 id = 这场的调教师无从确认，不猜
    if tid not in trainer_map:
        trainer_map[tid] = fetch_trainer_name(tid)
    canonical = trainer_map.get(tid) or ""
    if canonical:
        cb["調教師"] = canonical


def fetch_jockey_name(jid):
    """骑手页（db.netkeiba.com/jockey/result/recent/{id}/）→ 正式全名。
    <title>佐々木大輔の騎手成績｜競馬データベース - netkeiba.com</title>；失败返回空串。"""
    try:
        html = common.fetch(f"https://db.netkeiba.com/jockey/result/recent/{jid}/")
        return text.person_from_title(html, "騎手")
    except Exception:
        return ""
    finally:
        time.sleep(common.sleep_for("https://db.netkeiba.com/"))


def resolve_jockey(cb, jockey_map):
    """骑手正式名归一：成绩页「骑手」列可能是简名（佐々木大 vs 佐々木大輔，
    外国骑手缺首字母前缀 ルメール vs Ｃ．ルメール），按 jockey_id 查/抓骑手页建映射
    （按 id 缓存，不重复抓）。抓不到/无 jockey_id → 保留成绩页原始名。"""
    jid = cb.get("jockey_id") or ""
    if jid and jid not in jockey_map:
        jockey_map[jid] = fetch_jockey_name(jid)
    canonical = jockey_map.get(jid) or ""
    if canonical:
        cb["騎手"] = canonical


# SP 富化失败记账（2026-11-13）：SP 页只提供 格/条件/発走/コース/調教師正式名/本賞金，缺了不影响
# 着顺等主数据入库 —— 所以**绝不阻塞抓取**；但也绝不允许静默：同一场只记一次，跑完末尾统一报。
# 由来：race.netkeiba.com 对机房出口整域回 400 那次，记录照常入库、日志却说一切正常。
SP_FAILED = {}          # race_id -> 失败原因（截断）


def sp_page(is_local, rid, cache):
    """取 SP 结果页 HTML：内存缓存 → 网络。失败返回 None 并记账（不抛、不中断）。

    这一页提供的字段（缺了就退化）：格(重赏/OP 标记)、条件(完整名)、発走、コース、本賞金，
    以及 **trainer_id** —— trainer_id 一旦缺失，調教師 会退回「本马当前调教师」，历史场次写的是
    错值而不是空值（2026-11-13 全流程重放实测：6 场阪神赛事被写成现任地方调教师名）。
    同场多马共享（cache 在单次运行内有效），所以请求数取决于「不同场次数」而不是马数。"""
    key = (is_local, rid)
    if key in cache:
        return cache[key]
    html = None
    if rid:
        sp_url = (common.RACE_SP_URL_NAR if is_local else common.RACE_SP_URL).format(race_id=rid)
        try:
            html = common.fetch(sp_url)
        except Exception as e:
            SP_FAILED.setdefault(rid, str(e)[:70])
        time.sleep(common.sleep_for(sp_url))
    cache[key] = html
    return html


def backfill_existing(ex, cb, h, sp_cache, trainer_map, jockey_map):
    """--force：已有记录缺失 調教師/trainer_id/馬番/発走/コース/性/年齢 → 用 SP 页回填（同场共享缓存）；
    骑手名 → 按 jockey_id 归一正式名（仅对 netkeiba 源记录，台账记录保持台账值）。
    无 SP 页时由 resolve_trainer 兜底到 basic.json 马级调教师。返回回填字段数。"""
    changed = 0
    need_sp = (not (ex.get("調教師") or "").strip() or not (ex.get("trainer_id") or "").strip()
               or not (ex.get("発走") or "").strip() or not (ex.get("コース") or "").strip()
               or not (ex.get("性") or "").strip() or not str(ex.get("年齢") or "").strip())
    if need_sp:
        rid = str(cb.get("race_id") or "").strip()
        is_local = (cb.get("venue_type") or "").strip() == "地方"
        enrich_from_sp(cb, sp_page(is_local, rid, sp_cache))   # 格/条件 + 発走/コース + 厩舎→調教師 + 本賞金
        resolve_trainer(cb, trainer_map)     # 调教师页正式名（db 域，按 id 缓存）
        for f in ("調教師", "trainer_id", "発走", "コース", "性", "年齢"):
            if not str(ex.get(f) or "").strip() and cb.get(f):
                ex[f] = cb[f]
                changed += 1
    # 骑手名归一：只动 netkeiba 源记录（有 jockey_id）；台账记录无 jockey_id 保持台账值
    if (ex.get("jockey_id") or "").strip() and (cb.get("jockey_id") or "").strip():
        resolve_jockey(cb, jockey_map)          # 骑手页正式名（db 域，按 id 缓存）
        if cb.get("騎手") and cb["騎手"] != ex.get("騎手", ""):
            ex["騎手"] = cb["騎手"]
            changed += 1
    for f in ("枠番", "馬番"):
        if ex.get(f) in (None, "") and cb.get(f) not in (None, ""):
            ex[f] = cb[f]
            changed += 1
    # 末脚：已有记录没有该键 → 用本次成绩页上り class 回填（含「无 medal」的空串，补齐键）
    if "末脚" not in ex:
        ex["末脚"] = cb.get("末脚", "")
        changed += 1
    return changed


def load_existing(id_s):
    """已有 races 文件 → 记录列表；无文件 → None（区分「空文件 = 已检查无成绩」与「从未抓过」）。"""
    p = common.RACES_DATA_DIR / f"{id_s}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def main():
    ap = argparse.ArgumentParser(description="成绩页增量抓取")
    ap.add_argument("--limit", type=int, default=0, help="调试：只处理前 n 匹")
    ap.add_argument("--force", action="store_true", help="重抓全部有 nk_id 的马（全量回填）")
    ap.add_argument("--id", help="定向：逗号分隔的指定 id（与判变/缺失/无文件取并集）")
    ap.add_argument("--since", type=int, default=0,
                    help="时段：只处理 races 文件最新日付在最近 N 天内的马 + 无文件马（轻量模式，不依赖判变）")
    args = ap.parse_args()

    horses = common.load_basic()["horses"]
    done_racing = sum(1 for h in horses if common.is_done_racing(h))

    want_ids = {str(x) for x in args.id.split(",") if x.strip()} if args.id else None

    if args.since:
        cutoff = date.today() - timedelta(days=args.since)
        # 轻量模式：不依赖判变缓存，直接按「最近 N 天出赛 + 无文件」驱动
        recent, no_file = [], []
        for h in horses:
            if not h.get("nk_id"):
                continue
            if want_ids is not None and str(h["id"]) not in want_ids:
                continue
            if want_ids is None and common.is_done_racing(h):
                continue          # 更新停止环：已确认退役去向 → 不再出赛，跳过（--id 定向可强制）
            recs = load_existing(h["id"])
            if recs is None:
                no_file.append(h)
                continue
            if recs and (recs[0].get("日付") or "") >= str(cutoff):   # 文件按日付倒序，首条即最新
                recent.append(h)
        targets = {str(h["id"]): h for h in no_file + recent}
        note = f"时段 {args.since} 天内出赛 {len(recent)} · 无文件 {len(no_file)}"
    else:
        changed = common.read_cache("changed") or {}      # {id: {"旧","新"}}
        targets = {}
        n_no_file = n_incomplete = 0
        for h in horses:                                  # 单趟：是否缺数据 + 是否入目标 一起判
            if not h.get("nk_id"):
                continue
            id_s = str(h["id"])
            if want_ids is not None and id_s not in want_ids:
                continue
            if want_ids is None and common.is_done_racing(h):
                continue          # 更新停止环：已确认退役去向 → 不再出赛，跳过（--id 定向可强制）
            recs = load_existing(id_s)
            missing = recs is None or actual_starts(recs) < expected_starts(h)
            if recs is None:
                n_no_file += 1                             # 首次初始化（含上次抓取失败没建文件的）
            elif missing:
                n_incomplete += 1                          # 已有文件但出赛记录不足 → 数据缺失补拉
            if args.force or missing or id_s in changed:
                targets[id_s] = h
        note = f"判变 {len(changed)} · 无文件 {n_no_file} · 数据缺失 {n_incomplete} · force={args.force}"

    if args.limit:
        targets = dict(list(targets.items())[:args.limit])
    print(f"✔ 成绩页目标 {len(targets)} 匹（{note}）")
    if done_racing:
        print(f"✔ 更新停止环：已确认退役去向跳过 {done_racing} 匹（乗馬/繁殖/種馬/死亡）")
    return _fetch(targets, args.force)


def _fetch(targets, force=False):
    races = {}
    races_full = {}      # force：id -> 全部记录（已有记录回填后 + 新增），merge 整体替换
    failures = common.read_cache("failures") or {}
    sp_cache = {}        # (is_local, race_id) -> html   同场多马共享，一页只抓一次
    trainer_map = {}     # trainer_id -> 正式名（调教师页缓存，按 id 去重）
    jockey_map = common.read_cache("jockeys") or {}   # jockey_id -> 正式名（骑手页缓存，可预置跳过重抓）
    for i, (id_s, h) in enumerate(targets.items(), 1):
        nk = h["nk_id"]
        url = common.NK_RESULT_URL.format(nk_id=nk)
        try:
            raw = parse_races(common.fetch(url))   # 编码跟随响应头（勿写死 euc-jp/utf-8）
            recs = load_existing(id_s) or []
            # 双键去重（race_id OR 馬名+日付）：netkeiba 同源按 race_id，跨源（台账先入库的海外场）按馬名+日付。
            # 速览记录（SP 当天先落，`速览: "sp"`）**不进 exist_keys**：它们要被 db 版本整条替换，
            # 若参与判重，db 版本永远进不来（速览记录会一直挂着标记、永远不进统计）。
            exist_keys = set()
            n_preview = 0
            for r in recs:
                if common.is_preview(r):
                    n_preview += 1
                    continue
                exist_keys |= common.record_keys(r)
            new = []
            n_backfill = 0
            for r in raw:
                cb = to_contract_b(r, h.get("馬名", ""))
                keys = common.record_keys(cb)
                if keys & exist_keys:
                    # 已有正式记录：增量不动（只增不覆盖）；--force 时回填缺失字段
                    if force:
                        ex = next((x for x in recs if not common.is_preview(x) and common.record_keys(x) & keys), None)
                        if ex is not None:
                            n_backfill += backfill_existing(ex, cb, h, sp_cache, trainer_map, jockey_map)
                    continue
                rid = str(cb.get("race_id") or "").strip()
                is_local = (cb.get("venue_type") or "").strip() == "地方"
                enrich_from_sp(cb, sp_page(is_local, rid, sp_cache))   # 格/条件 + 厩舎→調教師 + 本賞金
                resolve_trainer(cb, trainer_map)     # 调教师页正式名（db 域，按 id 缓存）
                resolve_jockey(cb, jockey_map)          # 骑手页正式名（db 域，按 id 缓存）
                new.append(cb)
            if raw:
                n_replaced = 0
                if force:
                    # force 整体替换：先丢掉「db 已有版本」的速览记录（同一个双键），再拼 db 记录。
                    # 速览记录与 db 记录**不做字段级混合**：db 拥有全部字段（用户 2026-12-01 定稿）。
                    new_keys = set()
                    for cb in new:
                        new_keys |= common.record_keys(cb)
                    kept = []
                    for x in recs:
                        if common.is_preview(x) and (common.record_keys(x) & new_keys):
                            n_replaced += 1
                            continue
                        kept.append(x)
                    races_full[id_s] = kept + new
                races[id_s] = new
                print(f"  [{i}/{len(targets)}] {h['id']} {h.get('馬名','')} "
                      f"页 {len(raw)} 场 · 新增 {len(new)} 场"
                      + (f" · 回填 {n_backfill} 场" if force else "")
                      + (f" · 速览→正式 {n_replaced} 场" if n_replaced else "")
                      + (f" · 待替换速览 {n_preview} 条" if n_preview else ""))
            else:
                races[id_s] = []   # 未出赛 / 结构异常 → 空，标记已检查（下轮按完整性再校验）
                exp = expected_starts(h)
                print(f"  [{i}/{len(targets)}] {h['id']} {h.get('馬名','')} ⚠ 页面 0 场"
                      f"（通算应 {exp} 战 → {'下次仍会补拉' if exp > 0 else '未出赛'}）")
        except Exception as e:
            failures[id_s] = f"races: {e}"
            print(f"  [{i}/{len(targets)}] ❌ {h['id']} {h.get('馬名','')}: {e}")
        time.sleep(common.sleep_for(url))

    common.write_cache("races", races)
    if races_full:
        common.write_cache("races_full", races_full)
    common.write_cache("failures", failures)
    common.write_cache("trainers", trainer_map)
    common.write_cache("jockeys", jockey_map)
    total_new = sum(len(v) for v in races.values())
    print(f"✔ 成绩缓存 {len(races)} 匹 · 新增记录 {total_new} 条 · "
          f"调教师映射 {len(trainer_map)} 个 · 骑手映射 {len(jockey_map)} 个 · "
          f"全量回填 {len(races_full)} 匹"
          + (f" · ⚠ SP 富化失败 {len(SP_FAILED)} 场" if SP_FAILED else ""))
    if SP_FAILED:
        # 非阻塞：数据照常入库，但必须让人看见「这批是带伤的」，否则就是静默降级。
        print(f"⚠ SP 结果页取不到 {len(SP_FAILED)} 场 → 这些场次的 発走/コース/本賞金 为空，"
              f"格(重赏/OP)/条件 可能不全，調教師 留空（不再用马级调教师兜底：宁可缺，也不写错人）")
        for rid, why in list(SP_FAILED.items())[:5]:
            print(f"    · {rid}: {why}")
        if len(SP_FAILED) > 5:
            print(f"    · …另有 {len(SP_FAILED) - 5} 场同类失败")
        print("    → 多为 race.netkeiba.com 拒绝（400/403）；该域恢复后跑 "
              "`python run_update.py --races-force`（已有记录只补不清）或 `--day` 补回")


if __name__ == "__main__":
    main()
