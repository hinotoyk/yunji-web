#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只依赖 netkeiba 的本地数据校验：核对本站父系产驹成绩有没有漏抓 / 着顺不一致 / 未建档。

为什么不用 racing-calendar（2026-12-15 用户否决）：
  外部兄弟仓出走表/结果表自己也有缺口、口径也不完全同源；校验的「应有数据」直接回到
  上游 netkeiba 取，本站构建与校验都不依赖任何其他仓库。

两种模式（都只读本站数据；唯一写入是 data/_tmp/check_nk_cache/ 下的 HTTP 解析缓存）：
  1) 日区间模式（默认，适合 2026-12-01 起的增量 / 按天补检）：
       跑 db.netkeiba.com/race/list/YYYYMMDD/ 拿当天全部 race_id（中央 + 地方都有），
       逐场抓 db.netkeiba.com/race/{race_id}/ 赛果表；runner 的 nk_id 属于
       「sire 产驹列表（config/sire.json 的 sire.progeny_years）∪ 本站 basic.nk_id」时：
         - 在本站 basic 有档 → 对账 data/races/{id}.json 的 race_id + 結果；
         - 不在 basic 但在 sire 产驹列表 → ✗ 未建档马。
       漏抓 / 不一致 / 未建档 → 退出码 1；速览未转正等只提示 ⚠。
     ⚠ 默认下限 DEFAULT_FROM = 2026-12-01（首次全历史基线已完成；边界日重叠不漏日）。
  2) 马匹成绩页模式（--full，适合从最开始的全历史基线；--horse 可抽检指定 id）：
       逐匹抓 db.netkeiba.com/horse/result/{nk_id}/（整页返回全部历史，无分页），
       按 (日付, 開催, R) 对账本站 races/{id}.json；同时检查 sire 产驹列表里还没进 basic 的马。
       全历史用马匹页而不是逐日赛程表：kzn 最早 2019-06，逐日赛程要 10 万+ 场请求，
       马匹页两站合计约 1500 页即可覆盖，且是每匹马最直接的 ground truth。
       用法：python scripts/check_nk.py --full --to 2026-12-01
             python scripts/check_nk.py --full --horse 37 --to 2026-12-01

口径：
  - 结果值归一：名次 int → str；netkeiba 异常单字 中/取/除/失 → 中止/取消/除外/失格（与本站入库全称同）。
  - 只比对 netkeiba 有结果的场次；未来/未发走场次跳过（不缓存，下次重试）。
  - 本站 速览="sp" 记录不算漏抓，记 ⚠ 速览未转正（只在列表可见，等 --promote 转正）。
  - 海外：日区间模式 race/list 只含中央/地方；马匹页模式 netkeiba 列出的海外场也按
    (日付,開催,R) 对账（本站有 netkeiba 来源海外记录；台账独有记录不参与，不会误报）。
  - 缓存：data/_tmp/check_nk_cache/（gitignore）。赛果页缓存永久有效（历史结果不变）；
    马匹页缓存当天有效（当天可能还在加新成绩）；sire 产驹列表每次现抓（13 页左右，变化不频繁但不缓存更稳）。
    --refresh 强制忽略缓存重抓；--cache-dir 可指定共享目录（两站共用赛果缓存省请求）。

依赖：requests / bs4 / lxml（与抓取管线同一解释器；系统默认 python 若缺包会直接报错退出）。

用法：
    python scripts/check_nk.py                              # 增量：2026-12-01 ~ 今天
    python scripts/check_nk.py --from 2026-12-10 --to 2026-12-12
    python scripts/check_nk.py --full --to 2026-12-01       # 全历史基线（马匹成绩页）
    python scripts/check_nk.py --full --horse 37 --to 2026-12-01
    python scripts/check_nk.py --refresh                    # 忽略缓存重抓
    python scripts/check_nk.py --report data/check_nk_report.md
退出码：0 通过（含仅 ⚠）/ 1 有 ✗ 问题 / 2 参数、依赖或网络错误。
"""
import argparse
import json
import random
import re
import sys
import time
from collections import OrderedDict
from datetime import date as _date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import constants, runtime, sire_config  # noqa: E402

runtime.install_utf8_stdout()

ROOT = constants.ROOT
DATA = constants.DATA_DIR
RACES_DIR = constants.RACES_DATA_DIR
NK = constants.NK
DEFAULT_FROM = "2026-12-01"          # 首次全历史基线到 12-01；之后增量默认从 12-01 起
CACHE_VERSION = 1
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ABN = {"中": "中止", "取": "取消", "除": "除外", "失": "失格"}


def die(msg, code=2):
    print(f"❌ {msg}")
    sys.exit(code)


def date_arg(s):
    try:
        _date.fromisoformat(s)
    except ValueError:
        raise argparse.ArgumentTypeError("日期格式应为 YYYY-MM-DD")
    return s


def norm_outcome(v):
    """结果值归一为可比较串：名次 int → str；异常单字 → 全称；空/None → ''。"""
    if v is None or isinstance(v, bool):
        return ""
    if isinstance(v, int):
        return str(v)
    s = str(v).strip()
    return ABN.get(s, s)


def fmt_outcome(v):
    s = str(v)
    return f"{s}着" if s.isdigit() else s


def r_key(v):
    """R 番号归一（缺省空串；int/str 混用统一）。"""
    return "" if v is None else str(v).strip()


def cache_date_key(d):
    """缓存日期键：避免每小时跨日失效；马匹页缓存只用当天。"""
    return _date.today().isoformat()


# ───────────────────────── HTTP + HTML 解析 ─────────────────────────

class Client:
    def __init__(self, sleep=7.5, cache_dir=None, refresh=False, no_cache=False):
        try:
            import requests
            from bs4 import BeautifulSoup
        except Exception as e:  # noqa: BLE001
            die(f"当前解释器 {sys.executable} 缺少抓取依赖（requests/bs4/lxml）: {e}\n"
                f"   请用与抓取管线同一个 Python 跑本脚本。")
        self.requests = requests
        self.BeautifulSoup = BeautifulSoup
        self.session = requests.Session()
        self.session.headers.update(constants.HEADERS)
        self.sleep = max(0.0, sleep)
        self.cache_dir = Path(cache_dir) if cache_dir else (DATA / "_tmp" / "check_nk_cache")
        self.refresh = refresh
        self.no_cache = no_cache
        self.req_n = 0
        self.cache_hits = 0
        self.consecutive_fail = 0

    # ---- cache ----
    def _cpath(self, kind, key):
        return self.cache_dir / kind / f"{key}.json"

    def _read_cache(self, kind, key, today_only=False):
        if self.no_cache or self.refresh:
            return None
        p = self._cpath(kind, key)
        if not p.exists():
            return None
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not isinstance(obj, dict) or obj.get("v") != CACHE_VERSION:
            return None
        if today_only and obj.get("fetched_date") != cache_date_key(None):
            return None
        return obj

    def _write_cache(self, kind, key, obj):
        if self.no_cache:
            return
        p = self._cpath(kind, key)
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            obj = dict(obj)
            obj["v"] = CACHE_VERSION
            obj["fetched_date"] = cache_date_key(None)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
            tmp.replace(p)
        except Exception:
            pass

    # ---- HTTP ----
    def _sleep(self):
        if self.sleep > 0:
            time.sleep(self.sleep * random.uniform(0.85, 1.15))

    def get_text(self, url):
        last = None
        for attempt in range(4):
            try:
                r = self.session.get(url, timeout=40)
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(3 + attempt * 4)
                continue
            self.req_n += 1
            if r.status_code == 200:
                enc = r.encoding
                if not enc or enc.lower() == "iso-8859-1":
                    enc = r.apparent_encoding or "utf-8"
                text = r.content.decode(enc, errors="replace")
                self.consecutive_fail = 0
                self._sleep()
                return text
            body = r.content or b""
            # 403 / 429 / 5xx / CloudFront 404 存根 → 退避重试
            if (r.status_code in (403, 429) or 500 <= r.status_code < 600
                    or (r.status_code == 404 and len(body) < 400)):
                last = RuntimeError(f"HTTP {r.status_code}")
                time.sleep(5 + attempt * 5)
                continue
            raise RuntimeError(f"HTTP {r.status_code} {url}")
        self.consecutive_fail += 1
        raise RuntimeError(f"请求失败 {url}: {last}")

    def soup(self, url):
        text = self.get_text(url)
        return self.BeautifulSoup(text, "lxml"), text

    # ---- netkeiba：赛程表 / 赛果页 / 马匹成绩页 / 种马产驹列表 ----
    def race_ids_on(self, date_iso):
        """db.netkeiba.com/race/list/YYYYMMDD/ → 当天全部 race_id（中央+地方）。"""
        url = f"{NK}/race/list/{date_iso.replace('-', '')}/"
        text = self.get_text(url)
        ids = re.findall(r"/race/(\d{12})/?", text)
        return sorted(set(ids))

    def race_result(self, race_id):
        """db.netkeiba.com/race/{race_id}/ 赛果表 → {rows:[{nk_id,name,outcome}], complete, race_name}。"""
        c = self._read_cache("race", race_id)
        if c is not None:
            self.cache_hits += 1
            return c
        soup, _ = self.soup(f"{NK}/race/{race_id}/")
        title = soup.title.get_text(strip=True) if soup.title else ""
        race_name = title.split("｜")[0].strip() if "｜" in title else title
        rows = []
        tbl = soup.select_one("table.race_table_01")
        if tbl:
            for tr in tbl.find_all("tr"):
                tds = tr.find_all("td")
                if len(tds) < 4:
                    continue
                token = tds[0].get_text(" ", strip=True)
                if not token:
                    continue
                a = tr.find("a", href=re.compile(r"/horse/(\d+)/"))
                if not a:
                    continue
                m = re.search(r"/horse/(\d+)/", a["href"])
                if not m:
                    continue
                outcome = norm_outcome(token)
                if not outcome:
                    continue
                rows.append({
                    "nk_id": m.group(1),
                    "name": a.get_text(" ", strip=True),
                    "outcome": outcome,
                })
        obj = {"race_name": race_name, "rows": rows, "complete": bool(rows)}
        if rows:                                    # 未出结果/出马表不缓存，下次重试
            self._write_cache("race", race_id, obj)
        return obj

    def horse_results(self, nk_id):
        """db.netkeiba.com/horse/result/{nk_id}/ → 全历史成绩行（整页，无分页）。"""
        c = self._read_cache("horse", nk_id, today_only=True)
        if c is not None:
            self.cache_hits += 1
            return c
        soup, _ = self.soup(constants.NK_RESULT_URL.format(nk_id=nk_id))
        rows = []
        tbl = soup.select_one("table.nk_tb_common")
        if tbl:
            for tr in tbl.find_all("tr"):
                tds = tr.find_all("td")
                if len(tds) < 12:
                    continue
                d_raw = tds[0].get_text(" ", strip=True)
                if not re.match(r"^\d{4}/\d{2}/\d{2}$", d_raw):
                    continue
                outcome = norm_outcome(tds[11].get_text(" ", strip=True))
                if not outcome:
                    continue
                rows.append({
                    "date": d_raw.replace("/", "-"),
                    "kai": tds[1].get_text(" ", strip=True),
                    "R": tds[3].get_text(" ", strip=True),
                    "race_name": tds[4].get_text(" ", strip=True),
                    "outcome": outcome,
                })
        obj = {"rows": rows}
        self._write_cache("horse", nk_id, obj)
        return obj

    def sire_progeny(self, years):
        """种马产驹列表（翻页，按 progeny_years 过滤）→ {nk_id: 馬名}。"""
        sid = sire_config.netkeiba_id()
        if not sid:
            die("config/sire.json 缺 sire.netkeiba_id，无法抓取种马产驹列表")
        years = set(str(y) for y in years)
        out = {}
        page = 1
        while page <= 60:
            url = constants.NK_LIST_URL.format(sid=sid, page=page)
            soup, _ = self.soup(url)
            tbl = soup.select_one("table.horse_list_table")
            got = 0
            if tbl:
                for tr in tbl.find_all("tr")[1:]:
                    tds = tr.find_all("td")
                    if len(tds) < 8:
                        continue
                    a = tds[1].select_one('a[href*="/horse/"]') or tr.select_one('a[href*="/horse/"]')
                    if not a:
                        continue
                    m = re.search(r"/horse/(\d+)/", a.get("href", ""))
                    if not m:
                        continue
                    if tds[3].get_text(" ", strip=True) not in years:
                        continue
                    out[m.group(1)] = a.get_text(" ", strip=True)
                    got += 1
            pg = soup.select_one("div.pager")
            total = 0
            if pg:
                # 千位逗号必须剥掉：kzn pager 是 "1,257件中"，否则只解析出 257 提前停在第 3 页
                pg_txt = re.sub(r"[,，]", "", pg.get_text(" ", strip=True))
                mm = re.search(r"(\d+)件中", pg_txt)
                if mm:
                    total = int(mm.group(1))
            if got == 0 or (total and len(out) >= total):
                break
            page += 1
        return out


# ───────────────────────── 本站数据读取 ─────────────────────────

def load_site():
    p = constants.BASIC_JSON
    if not p.exists():
        die(f"缺少 {p}")
    try:
        basic = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        die(f"读取 {p} 失败: {e}")
    horses = basic.get("horses") or []
    by_nk = {}
    by_name = {}
    dup_nk = []
    for h in horses:
        nm = str(h.get("馬名") or "").strip()
        if nm:
            by_name.setdefault(nm, []).append(h)
        nk = str(h.get("nk_id") or "").strip()
        if not nk:
            continue
        if nk in by_nk:
            dup_nk.append(nk)
        else:
            by_nk[nk] = h
    return horses, by_nk, by_name, dup_nk


def resolve_by_name(by_name, name):
    """nk_id 不在 basic 时按馬名兜底：唯一命中返回该马（可能 nk_id 为空），否则 None。"""
    cand = by_name.get((name or "").strip()) or []
    return cand[0] if len(cand) == 1 else None


def load_recs(hid, cache):
    if hid not in cache:
        p = RACES_DIR / f"{hid}.json"
        try:
            cache[hid] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
        except Exception:
            cache[hid] = []
    return cache[hid]


def find_race_hits(recs, race_id=None, date_s=None, kai=None, R=None, venue=None):
    hits = []
    if race_id:
        hits = [r for r in recs if str(r.get("race_id") or "") == str(race_id)]
    if not hits and date_s is not None:
        for r in recs:
            if str(r.get("日付") or "") != date_s:
                continue
            if kai is not None and str(r.get("開催") or "") == kai and r_key(r.get("R")) == r_key(R):
                hits.append(r)
                continue
            if venue is not None and str(r.get("場名") or "") == venue and r_key(r.get("R")) == r_key(R):
                hits.append(r)
    return hits


class Stats:
    def __init__(self):
        self.checked = 0            # 已判定（netkeiba 有结果且目标马）条数
        self.ok = 0
        self.missing = []           # (h, info, exp, race_id)
        self.mismatch = []          # (h, info, exp, got, race_id)
        self.unknown = []           # (info, exp, nk_id, name)
        self.unknown_horses = {}    # nk_id -> (name, rows list) for --full
        self.pending = []           # (h, info, exp)
        self.skipped_unfinished = 0
        self.other_runners = 0
        self.fetch_fail = []
        self.no_nk = []


def classify_hits(st, h, info, exp, hits, race_id):
    """一条 netkeiba 结果行 vs 本站该马全部记录 → 归档。"""
    st.checked += 1
    formal = [r for r in hits if r.get("速览") != "sp"]
    if not formal:
        if hits:
            st.pending.append((h, info, exp))
        else:
            st.missing.append((h, info, exp, race_id))
        return
    vals = [norm_outcome(r.get("結果")) for r in formal]
    if exp in vals:
        st.ok += 1
    else:
        st.mismatch.append((h, info, exp, vals[0] if len(vals) == 1 else "/".join(vals), race_id))


# ───────────────────────── 两种模式 ─────────────────────────

def run_date_range(client, st, by_nk, by_name, sire_map, date_from, date_to, rec_cache):
    d0 = _date.fromisoformat(date_from)
    d1 = _date.fromisoformat(date_to)
    day = d0
    days = 0
    races = 0
    while day <= d1:
        ds = day.isoformat()
        try:
            ids = client.race_ids_on(ds)
        except Exception as e:  # noqa: BLE001
            die(f"抓取赛程表失败 {ds}: {e}")
        if ids:
            days += 1
        for rid in ids:
            try:
                rd = client.race_result(rid)
            except Exception as e:  # noqa: BLE001
                st.fetch_fail.append((ds, rid, str(e)[:120]))
                print(f"  ⚠ 抓取赛果页失败 {ds} {rid}: {e}")
                if client.consecutive_fail >= 3:
                    die(f"连续 {client.consecutive_fail} 次抓取失败，可能被 netkeiba 限流/拒绝，已中止避免继续打。")
                continue
            if not rd.get("complete"):
                st.skipped_unfinished += 1
                continue
            races += 1
            rname = rd.get("race_name") or ""
            for row in rd["rows"]:
                nk = row["nk_id"]
                h = by_nk.get(nk)
                if h is None:
                    if nk in sire_map:
                        # 种马产驹列表有这个 nk_id，但 basic 里没有 nk_id 或在档名残缺：
                        # 若馬名能唯一对上 basic 里缺 nk_id 的马（抹消前的老马常见），按该马对账并记为缺 nk_id，不误报未建档
                        h = resolve_by_name(by_name, row["name"])
                        if h is not None and not str(h.get("nk_id") or "").strip():
                            if h not in st.no_nk:
                                st.no_nk.append(h)
                        else:
                            h = None
                            st.unknown.append(((ds, ds, rname, rid), row["outcome"], nk, row["name"]))
                            continue
                    else:
                        st.other_runners += 1
                        continue
                info = {"date": ds, "race_name": rname, "race_id": rid}
                recs = load_recs(h["id"], rec_cache)
                hits = find_race_hits(recs, race_id=rid)
                classify_hits(st, h, info, row["outcome"], hits, rid)
        print(f"  {ds}: {len(ids)} 场（累计赛日 {days} / 场 {races} / 请求 {client.req_n} / 缓存命中 {client.cache_hits}）",
              flush=True)
        day += timedelta(days=1)
    return days, races


def run_horse_full(client, st, horses, by_nk, by_name, sire_map, horse_ids, date_from, date_to, rec_cache):
    """马匹成绩页全历史对账。"""
    target = []
    if horse_ids:
        wanted = set(str(x) for x in horse_ids)
        for h in horses:
            if str(h["id"]) in wanted:
                target.append(h)
        found = {str(h["id"]) for h in target}
        miss = sorted(wanted - found, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else 0))
        if miss:
            print(f"⚠ --horse 中在本站 basic.json 找不到的 id: {','.join(miss)}")
    else:
        target = [h for h in horses if str(h.get("nk_id") or "").strip()]

    done = 0
    for h in target:
        nk = str(h.get("nk_id") or "").strip()
        if not nk:
            st.no_nk.append(h)
            continue
        try:
            hr = client.horse_results(nk)
        except Exception as e:  # noqa: BLE001
            st.fetch_fail.append((h["id"], nk, str(e)[:120]))
            print(f"  ⚠ 抓取马匹成绩页失败 #{h['id']} {h.get('馬名', '')} (nk_id {nk}): {e}")
            if client.consecutive_fail >= 3:
                die(f"连续 {client.consecutive_fail} 次抓取失败，可能被 netkeiba 限流/拒绝，已中止避免继续打。")
            continue
        recs = load_recs(h["id"], rec_cache)
        for row in hr["rows"]:
            if date_from and row["date"] < date_from:
                continue
            if date_to and row["date"] > date_to:
                continue
            info = {"date": row["date"], "kai": row["kai"], "R": row["R"], "race_name": row["race_name"]}
            hits = find_race_hits(recs, date_s=row["date"], kai=row["kai"], R=row["R"])
            classify_hits(st, h, info, row["outcome"], hits, None)
        done += 1
        if done % 25 == 0:
            print(f"  马匹成绩页 {done}/{len(target)}（请求 {client.req_n} / 缓存命中 {client.cache_hits}）", flush=True)

    # sire 产驹列表里还没进 basic 的马（未建档）
    missing_nk = [(nk, nm) for nk, nm in sire_map.items() if nk not in by_nk]
    if missing_nk and not horse_ids:
        print(f"  sire 产驹列表未进 basic 的马 {len(missing_nk)} 匹，检查是否已有出赛记录…", flush=True)
        for nk, nm in missing_nk:
            try:
                hr = client.horse_results(nk)
            except Exception as e:  # noqa: BLE001
                st.fetch_fail.append((None, nk, str(e)[:120]))
                if client.consecutive_fail >= 3:
                    die(f"连续 {client.consecutive_fail} 次抓取失败（netkeiba 限流/拒绝？），已中止。")
                continue
            rows = [r for r in hr["rows"]
                    if (not date_from or r["date"] >= date_from)
                    and (not date_to or r["date"] <= date_to)]
            if rows:
                # 可能只是 basic 缺 nk_id 的老马：按馬名唯一命中 → 用该马 raced 文件对账，不误报未建档
                cand = resolve_by_name(by_name, nm)
                if cand is not None and not str(cand.get("nk_id") or "").strip():
                    if cand not in st.no_nk:
                        st.no_nk.append(cand)
                    recs = load_recs(cand["id"], rec_cache)
                    for r in rows:
                        info = {"date": r["date"], "kai": r["kai"], "R": r["R"], "race_name": r["race_name"]}
                        hits = find_race_hits(recs, date_s=r["date"], kai=r["kai"], R=r["R"])
                        classify_hits(st, cand, info, r["outcome"], hits, None)
                    continue
                st.unknown_horses[nk] = (nm, rows)
                for r in rows:
                    st.unknown.append(((r["date"], r["date"], r["race_name"], ""), r["outcome"], nk, nm))
    return len(target)


# ───────────────────────── 输出 ─────────────────────────

def cap_items(lst, n=30):
    return lst if len(lst) <= n else lst[:n]


def print_report(site_label, mode_label, range_label, sire_n, basic_n, st, client):
    problems = len(st.missing) + len(st.mismatch) + len(st.unknown)
    warns = len(st.pending) + len(st.fetch_fail) + len(st.no_nk)

    print(f"\n=== netkeiba 对账 · {site_label} ===")
    print(f"本站: {ROOT}")
    print(f"模式: {mode_label}（{range_label}）")
    print(f"目标: 种马产驹列表 {sire_n} 匹 / 本站 basic 已建档带 nk_id {basic_n} 匹")
    print(f"请求 {client.req_n} 次（缓存命中 {client.cache_hits}）")
    print()
    print(f"  {'✗' if st.missing else '✔'} 漏抓（netkeiba 有结果、本站无记录）: {len(st.missing)}")
    print(f"  {'✗' if st.mismatch else '✔'} 结果不一致: {len(st.mismatch)}")
    print(f"  {'✗' if st.unknown else '✔'} 未建档马（种马产驹不在 basic.json）: {len(st.unknown)} 条 / {len(st.unknown_horses) or len({u[2] for u in st.unknown})} 匹")
    print(f"  ✔ 已入库且着顺一致: {st.ok} / 目标判定 {st.checked} 条")
    print(f"  ⚠ 速览未转正（不计漏抓，等 --promote）: {len(st.pending)}")
    print(f"  · 无赛果表/未出结果跳过（含ばんえい等非目标场、今天未跑，不计问题）: {st.skipped_unfinished}")
    if st.fetch_fail:
        print(f"  ⚠ 抓取失败: {len(st.fetch_fail)}")
    if st.no_nk:
        print(f"  ⚠ 本站无 nk_id 无法校验的马: {len(st.no_nk)}")

    if st.missing:
        print("\n✗ 漏抓明细（按马分组）：")
        grouped = OrderedDict()
        for h, info, exp, rid in sorted(st.missing, key=lambda x: (int(x[0]["id"]), x[1]["date"])):
            grouped.setdefault((h["id"], h.get("馬名", ""), h.get("nk_id", "")), []).append((info, exp, rid))
        for (hid, hm, nk), lst in grouped.items():
            print(f"  #{hid} {hm}（{len(lst)} 场 / nk_id {nk or '空'}）")
            for info, exp, rid in lst:
                extra = f" race_id {rid}" if rid else f" {info.get('kai', '')} {info.get('R', '')}R"
                print(f"      {info['date']} {info.get('race_name', '')} — netkeiba={fmt_outcome(exp)}{extra}")

    if st.mismatch:
        print("\n✗ 结果不一致明细：")
        for h, info, exp, got, rid in cap_items(
                sorted(st.mismatch, key=lambda x: (int(x[0]["id"]), x[1]["date"]))):
            extra = f" race_id {rid}" if rid else f" {info.get('kai', '')} {info.get('R', '')}R"
            print(f"  #{h['id']} {h.get('馬名', '')} {info['date']} {info.get('race_name', '')}："
                  f"netkeiba={fmt_outcome(exp)} / 本站={fmt_outcome(got) or '（空）'}{extra}")
        if len(st.mismatch) > 30:
            print(f"      … 仅列前 30 条，共 {len(st.mismatch)} 条")

    if st.unknown:
        print("\n✗ 未建档马明细（种马产驹不在 basic.json）：")
        grouped = OrderedDict()
        for info, exp, nk, name in sorted(st.unknown, key=lambda x: (x[2], x[0][0])):
            grouped.setdefault((nk, name), []).append((info, exp))
        for (nk, name), lst in list(grouped.items())[:30]:
            print(f"  nk_id {nk} {name}（{len(lst)} 场）："
                  + " | ".join(f"{i['date']} {i.get('race_name', '')}={fmt_outcome(e)}" for i, e in lst[:6])
                  + (" …" if len(lst) > 6 else ""))
        if len(grouped) > 30:
            print(f"      … 仅列前 30 匹，共 {len(grouped)} 匹")

    if st.pending:
        print("\n⚠ 速览未转正（速览 sp，仅列表可见、等 --promote）：")
        for h, info, exp in cap_items(sorted(st.pending, key=lambda x: (x[1]["date"], int(x[0]["id"]))), 20):
            print(f"  #{h['id']} {h.get('馬名', '')} {info['date']} {info.get('race_name', '')}："
                  f"{fmt_outcome(exp)}")

    if st.fetch_fail:
        print("\n⚠ 抓取失败明细（前 20）：")
        for a, b, c in cap_items(st.fetch_fail, 20):
            print(f"  {a} / {b}: {c}")

    if st.no_nk:
        print(f"\n⚠ 本站无 nk_id 的马（无法校验）："
              + ", ".join(f"#{h['id']} {h.get('馬名', '') or '（空）'}" for h in st.no_nk[:20]))

    if problems:
        fixable = sorted({str(h["id"]) for h, *_ in st.missing + st.mismatch if h.get("nk_id")},
                         key=lambda x: int(x) if x.isdigit() else 0)
        no_nk = sorted({str(h["id"]) for h, *_ in st.missing + st.mismatch if not h.get("nk_id")},
                       key=lambda x: int(x) if x.isdigit() else 0)
        print(f"\n结论: ❌ {problems} 个问题（漏抓 {len(st.missing)} / 不一致 {len(st.mismatch)} / "
              f"未建档 {len(st.unknown)}）" + (f"；另有 {warns} 条待观察" if warns else ""))
        if fixable:
            print(f"  · 定向补抓候选马 id: {','.join(fixable)}")
            print(f"    python run_update.py --horse {','.join(fixable)}")
        if no_nk:
            print(f"  · 缺 nk_id 需先补：id {','.join(no_nk)}")
        if st.unknown:
            print("  · 有产驹未建档：先跑 python run_update.py --basic 补建档后再复跑")
    else:
        print(f"\n结论: ✅ 通过（无漏抓 / 无结果不一致 / 无未建档马；待观察 {warns} 条）")
    return problems


def write_report(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(
        description="只依赖 netkeiba 的本地数据校验（漏抓 / 结果不一致 / 未建档马）")
    ap.add_argument("--from", dest="date_from", type=date_arg,
                    help=f"起始日期 YYYY-MM-DD（日区间模式默认 {DEFAULT_FROM}；--full 模式可选下限）")
    ap.add_argument("--to", dest="date_to", type=date_arg,
                    help="截止日期 YYYY-MM-DD（默认今天）")
    ap.add_argument("--full", action="store_true",
                    help="全历史基线：马匹成绩页模式（逐匹对账全部历史）")
    ap.add_argument("--horse", default=None,
                    help="逗号分隔本站 basic id，仅核对这些马（隐含 --full）")
    ap.add_argument("--sleep", type=float, default=7.5, help="每次请求后的间隔秒（默认 7.5；×0.85~1.15 抖动后约 6.4~8.6 秒）")
    ap.add_argument("--cache-dir", default=None,
                    help="解析缓存目录（默认 data/_tmp/check_nk_cache；两站可共用同一目录省请求）")
    ap.add_argument("--refresh", action="store_true", help="忽略已有缓存重新抓取")
    ap.add_argument("--no-cache", action="store_true", help="不读也不写磁盘缓存")
    ap.add_argument("--report", default=None, help="同时把控制台报告写入指定文件")
    args = ap.parse_args()

    horse_ids = None
    if args.horse:
        horse_ids = [x.strip() for x in args.horse.split(",") if x.strip()]
    full_mode = bool(args.full or horse_ids)

    today = _date.today().isoformat()
    date_to = args.date_to or today
    if date_to > today:
        # 未来日期赛程表多无数据；允许但别默认越过今天
        pass
    if full_mode:
        date_from = args.date_from            # None = 从最开始
    else:
        date_from = args.date_from or DEFAULT_FROM
        if date_from > date_to:
            die(f"--from {date_from} 晚于 --to {date_to}")

    horses, by_nk, by_name, dup_nk = load_site()
    if dup_nk:
        print(f"⚠ basic.json 有重复 nk_id（按首个建档校验）: {sorted(set(dup_nk))[:10]}")

    sire_map = {}
    client = Client(sleep=args.sleep, cache_dir=args.cache_dir,
                    refresh=args.refresh, no_cache=args.no_cache)
    try:
        print(f"读取 netkeiba 种马产驹列表（sire_id {sire_config.netkeiba_id()}，"
              f"生年 {sire_config.progeny_years()}）…", flush=True)
        sire_map = client.sire_progeny(sire_config.progeny_years())
        print(f"✔ 种马产驹列表 {len(sire_map)} 匹（请求累计 {client.req_n}）")
    except Exception as e:  # noqa: BLE001
        die(f"抓取种马产驹列表失败: {e}")

    st = Stats()
    rec_cache = {}
    if full_mode:
        if horse_ids:
            mode_label = f"马匹成绩页模式（指定 {len(horse_ids)} 匹）"
        else:
            mode_label = "马匹成绩页模式（全历史基线）"
        range_label = f"{date_from or '最早'} ~ {date_to}"
        run_horse_full(client, st, horses, by_nk, by_name, sire_map, horse_ids, date_from, date_to, rec_cache)
    else:
        mode_label = "按日赛程表模式"
        range_label = f"{date_from} ~ {date_to}"
        run_date_range(client, st, by_nk, by_name, sire_map, date_from, date_to, rec_cache)

    # 站点标签：优先 config/sire.json site.name + sire.name_ja
    try:
        site = (sire_config.load().get("site") or {})
        site_label = f"{site.get('name', '')} / {sire_config.sire_name_ja()}"
    except Exception:
        site_label = str(ROOT.name)

    problems = print_report(site_label, mode_label, range_label,
                            len(sire_map), len(by_nk), st, client)
    if args.report:
        # 简易复跑摘要落盘（详细明细看控制台）
        lines = [
            f"# netkeiba 数据校验报告 · {site_label}",
            f"- 模式: {mode_label}",
            f"- 范围: {range_label}",
            f"- 目标: 产驹列表 {len(sire_map)} 匹 / basic 带 nk_id {len(by_nk)} 匹",
            f"- 结果: 漏抓 {len(st.missing)} / 不一致 {len(st.mismatch)} / 未建档 {len(st.unknown)} / "
            f"一致 {st.ok} / 待观察速览 {len(st.pending)} / 抓取失败 {len(st.fetch_fail)}",
        ]
        for h, info, exp, rid in st.missing:
            lines.append(f"- 漏抓 #{h['id']} {h.get('馬名', '')} {info['date']} {info.get('race_name', '')} "
                         f"结果={fmt_outcome(exp)} race_id={rid or ''}")
        for h, info, exp, got, rid in st.mismatch:
            lines.append(f"- 不一致 #{h['id']} {h.get('馬名', '')} {info['date']} {info.get('race_name', '')} "
                         f"netkeiba={fmt_outcome(exp)} 本站={fmt_outcome(got)} race_id={rid or ''}")
        write_report(args.report, "\n".join(lines) + "\n")
        print(f"报告已写入 {args.report}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
