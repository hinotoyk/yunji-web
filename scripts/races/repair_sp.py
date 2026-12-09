#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SP 结果页回填：按 race_id 回源**一次**，把这张页面独有的列**一次全取**。

为什么用一个脚本而不是三个（2026-12-09 用户定稿）：
  `条件記号` 组、`馬身`、`コース` 三者**同源同页**——
  条件行在 RaceData02、着差列在结果表、方向/段位在 RaceData01 的距离后第一段。
  拆成 repair_marks / repair_margin / repair_course 各跑一轮 = 对同一 URL 请求三次；
  再挂一个「要不要顺带取马身」的开关更是多余：既然页面已经拿到，取全即可。
  故三者合并为本脚本，一次 `sp_result.parse_page` 全取（与生产落库同一条解析路径，
  解析器仍单源 = racelib.marks_from_racedata02 / racelib.margin_value / racelib.course_from_racedata01）。

本脚本补的列（缺哪列补哪列，都从这一次抓取里取）：
  · `条件記号/開放/交流/限定/負磅` ← RaceData02 条件行（`(混)[指] 馬齢 12頭`）
  · `馬身` ← 结果表「着差」列原值（馬身制、相对前一名、1 着为空；`クビ`/`1.3/4`）
  · `コース` ← RaceData01 距离后第一段（`右 外 C` → `右外C`；障害战没有这段）

判据（按列分别定，都为了「不无限重扫」）：
  · `条件記号` 组 / `馬身`：**键是否存在**。解析器每场都灌键（取不到就是空串），
    所以「键存在 = 这一场处理过」。1 着 / 未完走 / 地方 / 海外场这些结构性空值若按「值为空」扫，
    每轮都要白抓一遍。
  · `コース`：**值为空**（该列没有键可依，历史上一直这么判）。为免障害战每轮被重扫，
    扫描阶段按 `芝ダ == "障"` 排除（RaceData01 只有 `障2770m 芝`，本身没有方向/段位）。

不补的列（同页也拿不到，或口径不全）：
  · `通過` / `ペース` / `賞金` 归 db 成绩页 —— 地方结果表没有コーナー通過順、障害战没有 lap 表、
    SP 只有本賞金阶梯（缺付加賞）。速览记录留白，等 db 版本整条替换。
  · `本賞金` 不单独补：速览路径 `sp_result.build_record` 与 db 富化 `fetch_races.enrich_from_sp`
    都在同一次请求里解析阶梯（`parse_honsho` / `parse_honsho_nar`），新记录天然有值。

结构性无值（不追、也不该报错）：障害战无 混/国際 与 指/特指、地方整段不写这层、海外台账行无 race_id。

用法:
    python repair_sp.py                     # 全量扫，一页全取
    python repair_sp.py --dry-run           # 只列清单与请求数，不抓取
    python repair_sp.py --limit 5           # 调试：只处理前 5 场
    python repair_sp.py --days 60           # 只补最近 N 天内出赛的记录
    python repair_sp.py --include-preview   # 连 速览(sp) 记录一起补（默认跳过）
"""
import argparse
import json
import re
import sys
import time
from datetime import date, timedelta

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
import common      # noqa: E402
import merge_races  # noqa: E402  复用 races 文件落库（归一 + 排序 + 速览标记迁移）
import racelib     # noqa: E402
import sp_result   # noqa: E402  同一份页面解析（meta + rows 一次全拿）

MARKS_KEY = "条件記号"
MARGIN_KEY = "馬身"
COURSE_KEY = "コース"


def _no_key(v):
    """馬番 归一成数字串（记录里是 int、页面里是 str；地方偶有前导零）。取不到返回空串。"""
    s = re.sub(r"\D", "", str(v if v is not None else ""))
    return s.lstrip("0") or s


def scan(days=0, include_preview=False):
    """扫 data/races/*.json → ({race_id: {ids, venue_type, sample, need}}, 无 race_id 条数, 待补列计数)。

    `need` 记这场里有几条记录缺哪列，只用于汇报；补齐判断在 fill 阶段逐条做。"""
    lo = (date.today() - timedelta(days=days)).isoformat() if days else ""
    found, no_rid = {}, 0
    n_rec = {MARKS_KEY: 0, MARGIN_KEY: 0, COURSE_KEY: 0}
    for p in sorted(common.RACES_DATA_DIR.glob("*.json")):
        try:
            recs = json.loads(p.read_text(encoding="utf-8"))
        except Exception:            # noqa: BLE001  单个文件坏掉不该拦整轮
            continue
        for r in recs or []:
            need_marks = MARKS_KEY not in r
            need_margin = MARGIN_KEY not in r
            # コース：值为空的唯一判据；障害战结构性没有方向/段位 → 不扫（否则每轮重抓一遍）
            need_course = (common.is_blank(r.get(COURSE_KEY))
                           and str(r.get("芝ダ") or "") != "障"
                           and str(r.get("venue_type") or "") != "海外")
            if not (need_marks or need_margin or need_course):
                continue
            if common.is_preview(r) and not include_preview:
                continue
            d = str(r.get("日付") or "")
            if lo and d and d < lo:
                continue
            for k, flag in ((MARKS_KEY, need_marks), (MARGIN_KEY, need_margin), (COURSE_KEY, need_course)):
                if flag:
                    n_rec[k] += 1
            rid = str(r.get("race_id") or "").strip()
            if not rid:
                no_rid += 1
                continue
            slot = found.setdefault(rid, {"ids": set(), "venue_type": "", "sample": {}})
            slot["ids"].add(p.stem)
            slot["venue_type"] = slot["venue_type"] or str(r.get("venue_type") or "")
            slot["sample"] = slot["sample"] or {
                "日付": d, "場名": r.get("場名", ""), "R": r.get("R", ""),
                "芝ダ": r.get("芝ダ", ""), "距離": r.get("距離", ""),
                "レース名": r.get("レース名", ""),
            }
    return found, no_rid, n_rec


def fetch_race(race_id, venue_type):
    """抓一场 SP 结果页 → (page|None, 失败原因)。抓不到不抛，返回 None。

    一次 `sp_result.parse_page` 同时给出：条件記号组所需的 `_d02`、每匹马的 `着差`（=馬身原值）、
    以及 meta 里的 `コース`。索引两条路：**馬番 优先**（同场内唯一、不受名字写法影响），馬名 兜底；
    馬名另存一份去掉外国産馬后缀（`ルーチェット(GB)` → `ルーチェット`）的写法 ——
    db 页给外国产马加 `(GB)/(USA)/(IRE)` 冠记、SP 页不加，2026-12 回填实测 12 条因此漏匹配。"""
    is_nar = venue_type == "地方"
    url = (common.RACE_SP_URL_NAR if is_nar else common.RACE_SP_URL).format(race_id=race_id)
    try:
        html = common.fetch(url)
    except Exception as e:       # noqa: BLE001
        return None, f"抓取失败 {str(e)[:60]}"
    finally:
        time.sleep(common.sleep_for(url))     # 与 fetch_races 同口径：每次请求后按域等待
    page = sp_result.parse_page(html, "NAR" if is_nar else "JRA", race_id)
    page["_margin"] = {"no": {}, "name": {}}
    for row in page.get("rows") or []:
        val = row.get("着差", "")
        no = _no_key(row.get("馬番"))
        if no:
            page["_margin"]["no"][no] = val
        name = (row.get("馬名") or "").strip()
        if name:
            page["_margin"]["name"][name] = val
            base = re.sub(r"\(\s*[A-Za-z]{2,3}\s*\)\s*$", "", name).strip()
            if base and base != name:
                page["_margin"]["name"].setdefault(base, val)
    return page, ""


def run(days=0, limit=0, dry_run=False, include_preview=False):
    found, no_rid, n_rec = scan(days, include_preview)
    n_race = len(found)
    est = min(n_race, limit) if limit else n_race
    detail = " · ".join(f"{k} {v} 条" for k, v in n_rec.items() if v)
    print(f"◈ 待回填：{detail or '无'} / {n_race} 场（不同 race_id）"
          + (f"，其中无 race_id {no_rid} 条（台账海外行，无源可回）" if no_rid else ""))
    if not found:
        print("✔ 无需回填")
        return 0

    by_vt = {}
    for slot in found.values():
        by_vt[slot["venue_type"] or "?"] = by_vt.get(slot["venue_type"] or "?", 0) + 1
    pace = common.sleep_for("https://race.netkeiba.com/")
    print("   按场地：" + " · ".join(f"{k} {v} 场" for k, v in sorted(by_vt.items()))
          + f" · 预计请求 {est} 次（SP 域限速 {pace:.1f}s/次"
            f"（含抖动）≈ {est * (pace + 0.3) / 60:.0f} 分钟）")
    print(f"   一次抓取同时填 `{MARKS_KEY}` 组 / `{MARGIN_KEY}` / `{COURSE_KEY}`（同页同源，不重复请求）")

    if dry_run:
        for rid, slot in list(sorted(found.items()))[:20]:
            s = slot["sample"]
            print(f"   - {rid} {s['日付']} {s['場名']}{s['R']}R {s['芝ダ']}{s['距離']} {s['レース名']}"
                  f"（{len(slot['ids'])} 匹）")
        print("[dry-run] 未抓取")
        return n_race

    files = {}
    for slot in found.values():
        for id_s in slot["ids"]:
            if id_s not in files:
                p = common.RACES_DATA_DIR / f"{id_s}.json"
                files[id_s] = json.loads(p.read_text(encoding="utf-8"))

    got, fail, stats = 0, [], {}
    n_fill = {MARKS_KEY: 0, MARGIN_KEY: 0, COURSE_KEY: 0}
    name_miss = 0
    dirty = set()            # 已写内存但还没落盘的马 id：全量跑十几小时，中途断掉不能白跑 → 定期 flush
    FLUSH_EVERY = 400

    def flush():
        for id_s in sorted(dirty):
            merge_races.save_races_file(id_s, files[id_s])
        dirty.clear()

    for i, (rid, slot) in enumerate(sorted(found.items()), 1):
        if limit and i > limit:
            break
        s = slot["sample"]
        page, why = fetch_race(rid, slot["venue_type"])
        if page is None:
            fail.append((rid, s, why))
            print(f"  [{i}] {rid} {s['日付']} {s['場名']}{s['R']}R → 未取到（{why}）")
            continue
        got += 1
        marks = racelib.marks_from_racedata02(page.get("_d02") or "")
        course = (page.get("meta") or {}).get(COURSE_KEY) or ""
        margin = page["_margin"]
        combo = "|".join(v for v in (marks["開放"], marks["交流"], marks["限定"], marks["負磅"]) if v) or "(无记号)"
        stats[combo] = stats.get(combo, 0) + 1
        n_hit = {MARKS_KEY: 0, MARGIN_KEY: 0, COURSE_KEY: 0}
        for id_s in slot["ids"]:
            for r in files[id_s]:
                if str(r.get("race_id") or "").strip() != rid:
                    continue
                if MARKS_KEY not in r:
                    r.update(marks)
                    n_hit[MARKS_KEY] += 1
                    dirty.add(id_s)
                if MARGIN_KEY not in r:
                    if isinstance(r.get("結果"), str):
                        # 取消/除外/中止/失格：上游结果表没有这一行（实测地方 67 条取消全如此）→
                        # 写空占位（键存在 = 已处理），否则每次重跑都要为重抓这些场白耗请求
                        r[MARGIN_KEY] = ""
                        n_hit[MARGIN_KEY] += 1
                        dirty.add(id_s)
                    else:
                        val = margin["no"].get(_no_key(r.get("馬番")))
                        if val is None:
                            val = margin["name"].get((r.get("出走馬名") or "").strip())
                        if val is not None:
                            r[MARGIN_KEY] = val
                            n_hit[MARGIN_KEY] += 1
                            dirty.add(id_s)
                        else:
                            # 馬番/馬名都对不上就不写（留缺失键，下次重跑还会覆盖到）——写空值会永久错失
                            name_miss += 1
                if course and common.is_blank(r.get(COURSE_KEY)) \
                        and str(r.get("芝ダ") or "") != "障" and str(r.get("venue_type") or "") != "海外":
                    r[COURSE_KEY] = course
                    n_hit[COURSE_KEY] += 1
                    dirty.add(id_s)
        for k in n_fill:
            n_fill[k] += n_hit[k]
        print(f"  [{i}] {rid} {s['日付']} {s['場名']}{s['R']}R → {combo}"
              f" · {course or '(无方向)'}"
              f"（記号 {n_hit[MARKS_KEY]} · 馬身 {n_hit[MARGIN_KEY]} · 方向 {n_hit[COURSE_KEY]} 匹）")
        if i % FLUSH_EVERY == 0:
            flush()
            print(f"      ── 已落盘 {i} 场 / {n_race}（累计 記号 {n_fill[MARKS_KEY]} · "
                  f"馬身 {n_fill[MARGIN_KEY]} · 方向 {n_fill[COURSE_KEY]} 条）")

    flush()

    print(f"\n✔ {got} 场命中 / 未取到 {len(fail)} 场；补 条件記号 {n_fill[MARKS_KEY]} 条 · "
          f"馬身 {n_fill[MARGIN_KEY]} 条 · コース {n_fill[COURSE_KEY]} 条")
    if name_miss:
        print(f"   ⚠ {name_miss} 条记录馬番/馬名都对不上上游页面（未写键，下次重跑会再补）：请抽查")
    if stats:
        print("   记号分布：" + " · ".join(
            f"{k} {v} 场" for k, v in sorted(stats.items(), key=lambda x: -x[1])[:12]))
    if fail:
        by_why = {}
        for _, _, why in fail:
            by_why[why] = by_why.get(why, 0) + 1
        print("   未取到原因：" + " · ".join(f"{k} {v} 场" for k, v in sorted(by_why.items(), key=lambda x: -x[1])))
        print("   → SP 风控 400/403 恢复后重跑本脚本即可（只补缺失列，不覆盖）")
    print("   → 已直接写回 data/races/*.json（与 merge_races 同一落库口径）")
    return got


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="SP 结果页回填（一页全取：条件記号组 / 馬身 / コース）")
    ap.add_argument("--days", type=int, default=0, help="只补最近 N 天内出赛的记录（默认全量）")
    ap.add_argument("--limit", type=int, default=0, help="调试：只处理前 N 场")
    ap.add_argument("--include-preview", action="store_true",
                    help="连 速览(sp) 记录一起补（默认跳过：等 db 版本整条替换）")
    ap.add_argument("--dry-run", action="store_true", help="只列清单，不抓取")
    a = ap.parse_args()
    run(a.days, a.limit, a.dry_run, a.include_preview)
