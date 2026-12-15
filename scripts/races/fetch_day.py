#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按「指定日期」快速更新（竞赛流水线新环）：SP 结果页**当天落速览** → db 成绩页到了再转正式。

动机：原流水线（fetch_detail 判变 → fetch_races 逐匹马成绩页）依赖 netkeiba **马匹成绩页**更新，
而该页对当天赛果滞后 2~3 天，导致产驹新赛成绩迟迟不落库。本脚本反其道：
按天从 **SP 比赛结果页**（当天出结果）先落一条**速览记录**，db 到了再整条换成正式记录。

一条线、两段（2026-12-01 用户定稿）：
  第一段 本脚本  : SP 页发现当天出赛马 → sp_result.build_record 同页取值 → 落库，记录带 `速览: "sp"`。
  第二段 promote_preview（本脚本末尾自动跑）: 速览记录过了 2 天仍没转正时，抓一次马匹成绩页，
  merge_races 把**整条速览记录删除、换成 db 记录**（DB 拥有全部字段），此后才进入计算。
  边界：速览记录**只服务比赛记录列表**（展示 + 列表筛选），不参与任何派生计算
  （収得賞金 / 通算成績_逐场 / 主勝鞍 / 时间线 / 日期图 / 统计）——派生侧统一过滤（common.for_calc）。

数据源：
  JRA 中央 : race.netkeiba.com/top/payback_list.html?kaisai_date=YYYYMMDD  （含各会场 kaisai_id）
  NAR 地方 : nar.netkeiba.com/top/payback_list.html?kaisai_date=YYYYMMDD
  每场 SP 结果页 : race.netkeiba.com/race/result.html?race_id=...（nar.netkeiba.com 同款）
  payback 结果表只含前 3 名（其余 JS 折叠）→ 只用来拿当天全部 race_id（按会场迭代）；
  完整出赛名单须逐场抓 SP 页，按 nk_id 找命中马。

与既有策略的关系（见 README「维护与排障」）：
  - 独立闭环：fetch_day → merge_races（删缓存）→ 派生重建。绝不与 --races/--horse 同时写缓存。
  - 落库幂等：merge_races 按 race:{race_id} / horse:{馬名}|{日付} 双键去重。
  - 只写 races.json 一种缓存，不碰 detail/changed/ledger（不跑判变/台账），不污染原链路。

字段归属（2026-12-01 定稿）：SP 速览记录落 `コース` / `騎手` / `調教師`（人物页正式全名）等列表可见字段；
`通過` / `ペース` / `賞金` 在速览记录里恒空（common.PREVIEW_EMPTY_FIELDS），db 版本一到整条替换时自然带上。

字段契约见 docs/SCHEMA.md §2。
用法:
    python fetch_day.py 20261017
    python fetch_day.py 20261017,20261018
    python fetch_day.py auto                    # 漏赛日检测：库内最新日付+1 探测到今天，赛日全扫
    python fetch_day.py auto,20261017           # auto 与显式日期可混用
    python fetch_day.py 20261017 --jra-only     # 跳过 NAR 地方
    python fetch_day.py 20261017 --dry-run      # 只打印命中，不写缓存
    python fetch_day.py 20261017 --no-promote   # 不跑转正段（只落速览）
    python fetch_day.py 20261017 --from-db      # 应急：改走 db 马匹成绩页取值（会等 db 滞后）
    python fetch_day.py auto --no-names         # 跳过骑手/调教师人物页（快，名字为 SP 简名）

漏赛日检测（auto，2026-11-25 事故催生；2026-12-15 加尾部重扫）：
  cron 定时 UTC 13:00（北京 21:00）取「当天」，但 GitHub 调度延迟跨过北京午夜后
  `date +%Y%m%d` 取到次日 → 该抓的日子被静默跳过（11-22/23 两天全漏）。auto 模式在
  跑之前先检测：从库内 races/*.json 最大日付的**次日**逐日探测 payback 日期页（每域名
  每天 1 个请求），能解析到会场/场次 = 赛日，纳入扫描；探测异常的日子保守纳入
  （宁可多扫不可漏，merge_races 幂等去重兜底）。多跑无害，漏跑致命。

  ⚠ 尾部重扫（AUTO_RESCAN_TAIL_DAYS，2026-12-15 阪神JF 缺席事故催生）：窗口起点还会
  回溯到「今天 − AUTO_RESCAN_TAIL_DAYS」，即**每天至少重扫昨天+今天**——哪怕库里最大
  日付已经等于昨天/今天。12-13 的 --day 在日本时间 14:09 跑（当天下午场次中途），
  payback 只枚举到已跑完的 R1~R8，阪神 11R（阪神JF）没进扫描列表；旧 auto 从「最大
  日付+1」起步，12-13 已算抓过、永不回头补，整场缺席。重扫幂等（merge_races 双键去重、
  build_from_sp 跳过同键），多跑无害。
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
import common  # noqa: E402
import racelib  # noqa: E402
import fetch_races  # noqa: E402  复用 to_contract_b / enrich_from_sp / find_race_row 等
import sp_result  # noqa: E402  SP 结果页 → 规范记录
import promote_preview  # noqa: E402  第二段：速览记录转正式（db 版本整条替换）

JRA_PB = "https://race.netkeiba.com/top/payback_list.html?kaisai_date={d}"
NAR_PB = "https://nar.netkeiba.com/top/payback_list.html?kaisai_date={d}"
JRA_PB_BASE = "https://race.netkeiba.com/top/payback_list.html"
NAR_PB_BASE = "https://nar.netkeiba.com/top/payback_list.html"
RACEID_RE = re.compile(r"race_id=([0-9A-Za-z]+)")
AUTO_RESCAN_TAIL_DAYS = 1        # auto 窗口固定回溯重扫的天数（1 = 至少重扫昨天+今天）
HORSE_RE = re.compile(r"/horse/(\d+)")
KAISAI_RE = re.compile(r"kaisai_id=(\d+)&kaisai_date=(\d{8})")


# ---------- payback：当天全部 race_id（按会场迭代） ----------
def venue_ids_from_payback(html):
    """日期级 payback 页 → 当天各会场的 kaisai_id（RaceKaisaiWrap 链接）。
    多会场日（10-18 东京+京都+新潟）body 只显示默认会场，故须按会场逐个抓子页收齐。"""
    soup = common.BeautifulSoup(html, "lxml")
    kw = soup.select_one("div.RaceKaisaiWrap")
    ids = []
    if kw is None:
        return ids
    for a in kw.find_all("a", href=True):
        m = KAISAI_RE.search(a.get("href", ""))
        if m:
            ids.append(m.group(1))
    return ids


def race_ids_from_venue(html):
    """会场级 payback 页 → 该会场全部 race_id（div#tab_PaybackRaceNum_{N}_con 块）。"""
    soup = common.BeautifulSoup(html, "lxml")
    body = soup.select_one("div.RacePaybackListBody")
    ids = []
    if body is None:
        return ids
    for div in body.find_all("div", id=True):
        if div.get("id", "").startswith("tab_PaybackRaceNum_"):
            m = RACEID_RE.search(str(div))
            if m:
                ids.append(m.group(1))
    return ids


def collect_race_ids(date, include_nar=True):
    """当天全部 (domain, race_id)。JRA 非赛日 payback 返回 400 → 跳过不报错。"""
    out = []
    for domain, date_url, base in (
        ("JRA", JRA_PB.format(d=date), JRA_PB_BASE),
        ("NAR", NAR_PB.format(d=date), NAR_PB_BASE),
    ):
        if domain == "NAR" and not include_nar:
            continue
        try:
            html = common.fetch(date_url)
        except Exception as e:
            msg = str(e)
            if "400" in msg or "403" in msg:
                # 被拒 ≠ 非赛日：页面还在（换出口能取到），只是这个域在风控。必须说出来，
                # 否则「JRA 当天赛果枚举不可用」会被伪装成「今天没比赛」静默通过。
                print(f"  [{domain}] ⚠ payback 被拒（400/403）→ 当天 {domain} 赛果枚举不可用"
                      f"（该域疑似风控中）；后续环节继续，已有数据不受影响")
            else:
                print(f"  [{domain}] payback 抓取失败（可能非赛日）: {e}")
            continue
        venues = venue_ids_from_payback(html)
        if venues:
            for kid in venues:
                vurl = f"{base}?kaisai_id={kid}&kaisai_date={date}"
                try:
                    vhtml = common.fetch(vurl)
                except Exception as e:
                    print(f"  [{domain} 会场{kid}] 抓取失败: {e}")
                    continue
                vids = race_ids_from_venue(vhtml)
                print(f"  [{domain} 会场{kid}] {len(vids)} 场")
                for rid in vids:
                    out.append((domain, rid))
        else:   # 单会场日：直接读日期页 body
            vids = race_ids_from_venue(html)
            print(f"  [{domain}] 日期页 body 直接读 {len(vids)} 场")
            for rid in vids:
                out.append((domain, rid))
    return out


# ---------- 漏赛日检测（auto 模式） ----------
def max_race_date():
    """库内 races/*.json 的最大「日付」（YYYY-MM-DD）= 数据覆盖锚点；目录空 → ""。
    只读 日付 一个字段（不做全量解析），文件解析失败跳过（合并/校验环节会另报）。"""
    latest = ""
    for f in common.RACES_DATA_DIR.glob("*.json"):
        try:
            for r in json.loads(f.read_text(encoding="utf-8")):
                d = str(r.get("日付") or "").strip()
                if d > latest:
                    latest = d
        except (OSError, ValueError):
            continue
    return latest


def probe_race_day(date8, include_nar=True):
    """探测某日是否为赛日 → (is_race_day | None, detail)。
    判据：日期级 payback 页解析到会场（venue_ids_from_payback），或 body 兜底读到场次
    （与 collect_race_ids 同一套解析，不新增口径）。HTTP 400 = 非赛日（netkeiba 明确语义）；
    其他异常 → None（未知，调用方保守纳入）。"""
    out = []
    for domain, url in (("JRA", JRA_PB.format(d=date8)),
                        ("NAR", NAR_PB.format(d=date8))):
        if domain == "NAR" and not include_nar:
            out.append((domain, None, "跳过(--jra-only)"))
            continue
        try:
            html = common.fetch(url)
        except Exception as e:
            if "400" in str(e):
                out.append((domain, False, "非赛日(400)"))
                continue
            out.append((domain, None, f"探测异常: {e}"))
            continue
        venues = venue_ids_from_payback(html)
        has = bool(venues) or bool(race_ids_from_venue(html))   # 多会场日 / 单会场日兜底
        out.append((domain, has, f"{len(venues)}会场" if venues else ("body兜底" if has else "无会场")))
    detail = " / ".join(f"{d}:{msg}" for d, _, msg in out)
    vals = [v for _, v, _ in out if v is not None]
    # 任一域「确为赛日」→ 赛日；全部明确非赛日 → 非赛日；有未知域 → None（保守纳入）
    if True in vals:
        return True, detail
    if vals and all(v is False for v in vals):
        return False, detail
    return None, detail


def detect_missing_days(lookback_days=7, include_nar=True):
    """漏赛日检测：从库内最大日付的**次日**逐日探测到今天（北京时区，含），
    返回其中赛日/未知日的 YYYYMMDD 列表。库内无数据时回退最近 lookback_days 天
    （防止极端空库把扫描窗口无限拉长）。
    起点再与「今天 − AUTO_RESCAN_TAIL_DAYS」取更早者：强制重扫尾部，兜住「跑早了只抓到
    前几场」的残缺日（见文件头 2026-12-15 阪神JF 事故）。"""
    today = datetime.now(timezone(timedelta(hours=8)))          # 北京时区（与 workflow 口径一致）
    latest = max_race_date()
    if latest:
        start = datetime.strptime(latest, "%Y-%m-%d").replace(tzinfo=timezone(timedelta(hours=8))) + timedelta(days=1)
        rescan = today.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=AUTO_RESCAN_TAIL_DAYS)
        if rescan < start:
            print(f"◈ 漏赛日检测：库内最新日付={latest}，探测起点 {start:%Y-%m-%d} → 尾部重扫回溯到 {rescan:%Y-%m-%d} …")
            start = rescan
        else:
            print(f"◈ 漏赛日检测：库内最新日付={latest}，探测 {start:%Y-%m-%d} ~ {today:%Y-%m-%d} …")
    else:
        start = (today - timedelta(days=lookback_days)).replace(hour=0, minute=0, second=0, microsecond=0)
        print(f"◈ 漏赛日检测：库内无日付，回退探测最近 {lookback_days} 天 …")
    days = []
    d = start
    while d <= today:
        date8 = d.strftime("%Y%m%d")
        verdict, detail = probe_race_day(date8, include_nar=include_nar)
        if verdict is False:
            print(f"   {date8} 非赛日（{detail}）→ 跳过")
        else:
            tag = "赛日 → 纳入" if verdict is True else "探测未知 → 保守纳入（宁可多扫不可漏）"
            print(f"   {date8} {tag}（{detail}）")
            days.append(date8)
        d += timedelta(days=1)
    return days


# ---------- SP 结果页：完整出赛名单 ----------
def parse_sp_roster(sp_html):
    """SP 结果页 → 完整出赛马 [{nk_id, 馬名, 着順, 枠番, 馬番, 性齢, 斤量, 騎手, 厩舎, 単勝, 人気, タイム, 着差, 馬体重, 増減, 通過, 上り}]。
    RaceTable01 每行 td.Horse_Info 定位马名 + 马名 a 里的 nk_id。SP 表头是「合并列」
    （単勝オッズ / 馬体重(増減) / 枠 / コーナー通過順 / 後3F），用别名前缀映射到规范键。"""
    soup = common.BeautifulSoup(sp_html, "lxml")
    tbl = soup.find("table", class_=re.compile("RaceTable01")) or soup.find("table", class_=re.compile("HorseList"))
    if not tbl:
        return []
    ths = [re.sub(r"\s+", "", th.get_text(" ", strip=True)) for th in tbl.find_all("th")]

    def header_key(h):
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

    idx = {header_key(h): i for i, h in enumerate(ths) if header_key(h)}
    rows = []
    for tr in tbl.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) <= max(idx.values()):
            continue
        if "馬名" not in idx:
            continue
        name_td = tds[idx["馬名"]]
        a = name_td.find("a", href=True)
        m = HORSE_RE.search(a.get("href", "")) if a else None
        if not m:
            continue

        def g(k):
            i = idx.get(k)
            return tds[i].get_text(" ", strip=True) if (i is not None and i < len(tds)) else ""
        bw_txt = g("馬体重")                          # "434(+4)" → 馬体重=434, 増減=+4
        bw_m = re.search(r"(\d+)\s*(?:\(([+-]?\d+)\))?", bw_txt)
        rows.append({
            "nk_id": m.group(1),
            "馬名": name_td.get_text(" ", strip=True),
            "着順": g("着順"), "枠番": g("枠番"), "馬番": g("馬番"),
            "性齢": g("性齢"), "斤量": g("斤量"),
            "騎手": g("騎手"), "厩舎": g("厩舎"),
            "タイム": g("タイム"), "着差": g("着差"),
            "単勝": g("単勝"), "人気": g("人気"),
            "馬体重": bw_m.group(1) if bw_m else "",
            "増減": (bw_m.group(2) if bw_m and bw_m.group(2) is not None else ""),
            "通過": g("通過"), "上り": g("上り"),
        })
    return rows


# ---------- 比赛级元信息（SP 页 RaceData01/02） ----------
def race_meta_from_sp(sp_html, domain):
    """SP 结果页 → 比赛级元信息：日付(需外部)、場名/開催、R、レース名、距離/芝ダ、コース、
    天候、馬場、発走、頭数、venue_type。缺失字段留空串（enrich_from_sp 会再补 格/条件等）。

    ⚠ 仅供 tests/ 的 SP↔db 字段探针使用：生产路径的元信息解析单源 = sp_result._meta。"""
    soup = common.BeautifulSoup(sp_html, "lxml")
    d01 = soup.find("div", class_="RaceData01")
    d01_text = d01.get_text(" ", strip=True) if d01 else ""
    d02 = soup.find("div", class_="RaceData02")
    d02_text = d02.get_text(" ", strip=True) if d02 else ""
    meta = {
        "発走": "", "距離": "", "芝ダ": "", "コース": "", "天候": "", "馬場": "",
        "場名": "", "開催": "", "頭数": "", "venue_type": "中央" if domain == "JRA" else "地方",
    }
    hak = re.search(r"(\d{1,2}:\d{2})\s*発走", d01_text)
    if hak:
        meta["発走"] = hak.group(1)
    dm = re.search(r"(芝|ダ|障)(\d+)m", d01_text)
    if dm:
        meta["芝ダ"] = {"芝": "芝", "ダ": "ダート", "障": "障害"}[dm.group(1)]
        meta["距離"] = int(dm.group(2))
    meta["コース"] = racelib.course_from_racedata01(d01_text)   # 解析器单源
    tm = re.search(r"天候[:：]?([^\s/]+)", d01_text)
    if tm:
        meta["天候"] = tm.group(1)
    bm = re.search(r"馬場[:：]?([^\s/]+)", d01_text)
    if bm:
        meta["馬場"] = bm.group(1)
    # 場名/開催：RaceData02 形如 "4回 東京 6日目 サラ系..." → 取白名单场名 + "N回場N日目"
    for v in racelib.JRA_VENUES | racelib.NAR_VENUES:
        if v in d02_text:
            meta["場名"] = v
            break
    km = re.search(r"(\d+)回\s*(\S+?)\s*(\d+)日目", d02_text)
    if km:
        meta["開催"] = f"{km.group(1)}回{km.group(2)}{km.group(3)}日目"
    nm = re.search(r"(\d+)頭", d02_text)
    if nm:
        meta["頭数"] = int(nm.group(1))
    return meta


def build_from_sp(hit_races, no_names=False):
    """第一段：用发现阶段已抓到的 SP 页**直接构建记录**（不请求 db 马匹成绩页）。
    返回 {id_s: [记录]}（已按双键去重）；记录带 `速览: sp` 标记，等 db 版本整条替换。"""
    jockey_map = None if no_names else (common.read_cache("jockeys") or {})
    trainer_map = None if no_names else {}
    races, seen = {}, {}          # seen: id_s -> 已写入键集（同场多马共 race_id，必须按马去重）
    n_hit = n_dup = n_missing = n_unfinished = 0
    for domain, rid, sp_html, hits in hit_races:
        page = sp_result.parse_page(sp_html, domain, rid)
        by_nk = {r["nk_id"]: r for r in page["rows"]}
        for h, run in hits:
            n_hit += 1
            row = by_nk.get(run["nk_id"])
            if row is None:
                n_missing += 1
                continue
            if not str(row.get("着順") or "").strip():
                # 该场还没跑完（页面上没有着順）→ 不落库：落下去就是一条永远补不上的脏记录
                # （速览记录不会被「补空」，只等 db 版本整条替换 —— 落一条没跑完的会永远挂着速览标记）
                n_unfinished += 1
                continue
            cb = sp_result.build_record(page, row, h.get("馬名", ""),
                                        jockey_map=jockey_map, trainer_map=trainer_map)
            keys = common.record_keys(cb)
            id_s = str(h["id"])
            if keys & seen.get(id_s, set()):
                n_dup += 1
                continue
            seen.setdefault(id_s, set()).update(keys)
            races.setdefault(id_s, []).append(cb)
    # 转正段（promote_preview）可能已先写入成绩页版本 → 追加而非覆盖；同键以成绩页版本为准
    cache = common.read_cache("races") or {}
    n_shadow = 0
    for id_s, recs in races.items():
        have = set()
        for r in cache.get(id_s, []):
            have |= common.record_keys(r)
        keep = []
        for r in recs:
            if common.record_keys(r) & have:
                n_shadow += 1        # 成绩页已有这场 → 不重复落 SP 版
                continue
            keep.append(r)
        cache.setdefault(id_s, []).extend(keep)
    common.write_cache("races", cache)
    if jockey_map is not None:
        common.write_cache("jockeys", jockey_map)
    if trainer_map is not None:
        common.write_cache("trainers", trainer_map)
    n_rec = sum(len(v) for v in races.values())
    print(f"✔ SP 落值：命中 {n_hit} 条 · 写入 {len(races)} 匹 / {n_rec} 条记录"
          f"（未请求 db 马匹成绩页）"
          + (f" · 跳过 重复键 {n_dup} / 名单无对应行 {n_missing}"
             f" / 未完赛 {n_unfinished} / 已被成绩页覆盖 {n_shadow}"
             if (n_dup or n_missing or n_unfinished or n_shadow) else ""))
    print(f"   人物页归一：骑手映射 {len(jockey_map or {})} 个 · 调教师映射 {len(trainer_map or {})} 个"
          + ("（--no-names 跳过）" if no_names else ""))
    print(f"   {'/'.join(common.PREVIEW_EMPTY_FIELDS)} 速览期留空（db 版本替换时带上）；"
          f"速览记录只进比赛记录列表，不进统计/时间线/日期图")
    print("   → 请随后运行 merge_races.py 落库（run_update.py --day 会自动执行）")
    return races


def main():
    ap = argparse.ArgumentParser(description="按指定日期快速更新：SP 页发现产驹 + 原流程取值")
    ap.add_argument("dates", help="YYYYMMDD 或逗号分隔多个；含 auto = 先做漏赛日检测（库内最新日付+1 探测到今天），再并上显式日期")
    ap.add_argument("--jra-only", action="store_true", help="跳过 NAR 地方")
    ap.add_argument("--dry-run", action="store_true", help="只打印命中，不写缓存")
    ap.add_argument("--from-db", action="store_true",
                    help="应急：改走 db 马匹成绩页取值（默认走 SP 页落值；SP 解析异常时才用）")
    ap.add_argument("--no-promote", action="store_true",
                    help="不跑转正段（默认会先把过了等值窗口的速览记录换成 db 记录）")
    ap.add_argument("--promote-min-age", type=int, default=promote_preview.DEFAULT_MIN_AGE,
                    help=f"转正段：最少等几天再试（默认 {promote_preview.DEFAULT_MIN_AGE}，db 滞后 2~3 天）")
    ap.add_argument("--no-names", action="store_true",
                    help="跳过骑手/调教师人物页（快，但名字是 SP 简名）")
    args = ap.parse_args()

    raw = [x.strip() for x in re.split(r"[,，]", args.dates) if x.strip()]
    explicit = [d for d in raw if re.match(r"^\d{8}$", d)]
    use_auto = any(x.lower() == "auto" for x in raw)
    unknown = [x for x in raw if not re.match(r"^\d{8}$", x) and x.lower() != "auto"]
    if unknown:
        sys.exit(f"日期须为 YYYYMMDD 或 auto：不认识 {unknown}")

    dates = list(dict.fromkeys(explicit))            # 去重保序
    if use_auto:
        dates = list(dict.fromkeys(detect_missing_days(include_nar=not args.jra_only) + dates))
    if not dates:
        print("\n检测窗口内无赛日，无新记录。")
        return
    print(f"\n◈ 本次扫描日期（{len(dates)} 天）：{', '.join(dates)}")

    basic = common.load_basic()
    horses = basic["horses"]
    idx = {}          # nk_id -> [horse]
    for h in horses:
        nk = str(h.get("nk_id") or "").strip()
        if nk:
            idx.setdefault(nk, []).append(h)
    print(f"库内马 {len(horses)} 匹 · 有 nk_id {len(idx)} 匹")

    # ── 0) 转正段（第二段）：先把「已过等值窗口」的速览记录换成 db 版本。
    #      放在发现之前：成绩页版本比 SP 版全，同键冲突时以它为准（build_from_sp 会跳过已覆盖的键）。 ──
    if not (args.dry_run or args.no_promote or args.from_db):
        print()
        promote_preview.run(min_age_days=args.promote_min_age)
        print()

    # ── 1) 发现：SP 页 → 命中马 id 集合（快、完整名单、按 nk_id 精确匹配） ──
    matched_ids = {}     # id_s -> (馬名, 日期列表)
    hit_races = []       # [(domain, rid, sp_html, [(horse, run)])] —— 第一段复用这些页面
    n_scan = 0
    for date8 in dates:
        date = f"{date8[:4]}-{date8[4:6]}-{date8[6:]}"
        print(f"\n══ {date8} {date} ══")
        race_ids = collect_race_ids(date8, include_nar=not args.jra_only)
        print(f"  当天共 {len(race_ids)} 场，逐场扫描 SP 结果页（发现产驹）…")
        for i, (domain, rid) in enumerate(race_ids, 1):
            sp_url = (common.RACE_SP_URL_NAR if domain == "NAR" else common.RACE_SP_URL).format(race_id=rid)
            try:
                sp_html = common.fetch(sp_url)
            except Exception as e:
                print(f"  [{i}/{len(race_ids)}] {domain} {rid} 抓取失败: {e}")
                continue
            roster = parse_sp_roster(sp_html)
            n_scan += 1
            hits = []
            for run in roster:
                matched = idx.get(run["nk_id"])
                if matched:
                    for h in matched:
                        hits.append((h, run))
            if hits:
                print(f"  ▶ [{domain}] {rid} 命中 {len(hits)} 匹")
                hit_races.append((domain, rid, sp_html, hits))
                for h, run in hits:
                    id_s = str(h["id"])
                    if id_s not in matched_ids:
                        matched_ids[id_s] = {"馬名": h.get("馬名", ""), "dates": []}
                    matched_ids[id_s]["dates"].append(date8)
                    print(f"     id={id_s} {h.get('馬名')} → {run['着順']}着 馬番{run['馬番']} {run['性齢']}")
            time.sleep(common.sleep_for(sp_url))

    print(f"\n◈ 扫描 SP 结果页 {n_scan} 场 · 命中 {len(hit_races)} 场 / {len(matched_ids)} 匹")
    if not matched_ids:
        print("本次扫描日期内无库内马出赛，无新记录。")
        return
    if args.dry_run:
        print("[dry-run] 未写缓存")
        return

    if not args.from_db:
        print(f"\n◈ 落值段：{len(matched_ids)} 匹 / {len(hit_races)} 场 → SP 结果页同页取值（不等 db）…")
        build_from_sp(hit_races, no_names=args.no_names)
        return

    # ── 应急：SP 页解析异常时改走 db 马匹成绩页取值（会等 db 滞后 2~3 天）──
    print(f"\n◈ 发现产驹 {len(matched_ids)} 匹 → db 成绩页取值（应急模式，不等 SP 页）…")
    targets = {id_s: next(h for h in horses if str(h["id"]) == id_s) for id_s in matched_ids}
    fetch_races._fetch(targets, force=False)
    print(f"✔ 已由 fetch_races._fetch 写 races.json 缓存（{len(targets)} 匹）")
    print("   → 请随后运行 merge_races.py 落库（run_update.py --day 会自动执行）")


if __name__ == "__main__":
    main()
