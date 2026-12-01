#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`コース` 空值回填：按 race_id 回源 SP 结果页，只补空白（不覆盖已有值）。

为什么只能回源 SP（2026-12-01 全库核查结论）：
  `コース` = 赛道方向 + 当天使用的段位（`右外C` / `左A`），**只存在于 SP 结果页的 RaceData01**
  （`13:25発走 / 芝2400m 右 外 C / …`）。db 成绩页该列根本没有，db 比赛页也只有
  `芝・右 2400m`（没有 A/B/C/D 段位）→ 想补齐历史空值，唯一路径是回到 SP 页。
  解析器单源 = `racelib.course_from_racedata01`（生产路径 sp_result / fetch_races 同一份）。

为什么会有空值（2026-11 事故）：
  netkeiba 2026-10 中改版把 `芝1600m (左 A)` 的括号去掉 → 旧的括号正则失效，
  2026-11 经**成绩页路径**入库的中央记录该列全空（SP 速览路径不受影响）。

不填的场次（结构性缺失，不是解析漏）：
  · 障害战：RaceData01 只有 `障2770m 芝`，SP 页本身就没有方向/段位；
  · 台账海外行：无 race_id（也没有对应 SP 页），只能留空；
  · 地方（NAR）部分场次：页面只有 `(右)`，能取到方向就写方向。

用法:
    python repair_course.py                 # 全量扫：补所有空 コース
    python repair_course.py --dry-run       # 只列清单与请求数，不抓取
    python repair_course.py --limit 5       # 调试：只处理前 5 场
    python repair_course.py --days 60       # 只补最近 N 天内出赛的记录
"""
import argparse
import json
import sys
import time
from datetime import date, timedelta

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
import common      # noqa: E402
import merge_races  # noqa: E402  复用 races 文件落库（归一 + 排序 + 速览标记迁移，单一写入口径）
import racelib     # noqa: E402


def scan(days=0):
    """扫 data/races/*.json → ({race_id: {"ids": set, "venue_type": str, "sample": dict}}, 无 race_id 条数)。
    只收 `コース` 为空的**正式记录**（速览记录等 db 版本整条替换，不必单独补）。"""
    lo = (date.today() - timedelta(days=days)).isoformat() if days else ""
    found, no_rid, n_rec = {}, 0, 0
    for p in sorted(common.RACES_DATA_DIR.glob("*.json")):
        try:
            recs = json.loads(p.read_text(encoding="utf-8"))
        except Exception:            # noqa: BLE001  单个文件坏掉不该拦整轮
            continue
        for r in recs or []:
            if not common.is_blank(r.get("コース")):
                continue
            if common.is_preview(r):
                continue
            d = str(r.get("日付") or "")
            if lo and d and d < lo:
                continue
            n_rec += 1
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


def course_of(race_id, venue_type):
    """抓一场 SP 结果页 → (コース, 失败原因)。抓不到 / 页面没有 → ("", why)，不抛。"""
    is_nar = venue_type == "地方"
    url = (common.RACE_SP_URL_NAR if is_nar else common.RACE_SP_URL).format(race_id=race_id)
    try:
        html = common.fetch(url)
    except Exception as e:       # noqa: BLE001
        return "", f"抓取失败 {str(e)[:60]}"
    finally:
        time.sleep(common.sleep_for(url))     # 与 fetch_races 同口径：每次请求后按域等待
    soup = common.BeautifulSoup(html, "lxml")
    d01 = soup.find("div", class_="RaceData01")
    text = d01.get_text(" ", strip=True) if d01 else ""
    course = racelib.course_from_racedata01(text)
    return course, ("" if course else "页面无方向/段位（障害战或取消场）")


def run(days=0, limit=0, dry_run=False):
    found, no_rid, n_rec = scan(days)
    n_race = len(found)
    est = min(n_race, limit) if limit else n_race
    print(f"◈ `コース` 为空：{n_rec} 条记录 / {n_race} 场（不同 race_id）"
          + (f"，其中无 race_id {no_rid} 条（台账海外行，无源可回）" if no_rid else ""))
    if not found:
        print("✔ 无需回填")
        return 0

    by_vt = {}
    for rid, slot in found.items():
        by_vt[slot["venue_type"] or "?"] = by_vt.get(slot["venue_type"] or "?", 0) + 1
    print("   按场地：" + " · ".join(f"{k} {v} 场" for k, v in sorted(by_vt.items()))
          + f" · 预计请求 {est} 次（SP 域限速 {common.sleep_for('https://race.netkeiba.com/'):.1f}s/次"
            f"（含抖动）≈ {est * 3.0 / 60:.0f} 分钟）")

    if dry_run:
        for rid, slot in list(found.items())[:20]:
            s = slot["sample"]
            print(f"   - {rid} {s['日付']} {s['場名']}{s['R']}R {s['芝ダ']}{s['距離']} {s['レース名']}"
                  f"（{len(slot['ids'])} 匹）")
        print("[dry-run] 未抓取")
        return n_race

    # 全量读入（只回写有变化的文件，避免无意义 diff）
    files = {}
    for rid, slot in found.items():
        for id_s in slot["ids"]:
            if id_s not in files:
                p = common.RACES_DATA_DIR / f"{id_s}.json"
                files[id_s] = json.loads(p.read_text(encoding="utf-8"))

    got, n_fill, fail = 0, 0, []
    for i, (rid, slot) in enumerate(sorted(found.items()), 1):
        if limit and i > limit:
            break
        s = slot["sample"]
        course, why = course_of(rid, slot["venue_type"])
        if not course:
            fail.append((rid, s, why))
            print(f"  [{i}] {rid} {s['日付']} {s['場名']}{s['R']}R → 未取到（{why}）")
            continue
        got += 1
        for id_s in slot["ids"]:
            for r in files[id_s]:
                if (str(r.get("race_id") or "").strip() == rid
                        and common.is_blank(r.get("コース"))):
                    r["コース"] = course
                    n_fill += 1
        print(f"  [{i}] {rid} {s['日付']} {s['場名']}{s['R']}R → コース={course}")

    for id_s, recs in files.items():
        merge_races.save_races_file(id_s, recs)

    print(f"\n✔ 回填 {n_fill} 条记录（{got} 场命中）+ 未取到 {len(fail)} 场")
    if fail:
        by_why = {}
        for _, _, why in fail:
            by_why[why] = by_why.get(why, 0) + 1
        print("   未取到原因：" + " · ".join(f"{k} {v} 场" for k, v in by_why.items()))
        print("   → 结构性缺失（障害战无方向/段位、海外台账无 race_id）不追；"
              "若是 SP 风控 400/403，恢复后重跑本脚本即可（只补空，不覆盖）")
    print("   → 已直接写回 data/races/*.json（与 merge_races 同一落库口径）；"
          "随后跑 merge_races.py 重建派生即可")
    return n_fill


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="`コース` 空值回填（回源 SP 结果页，只补空）")
    ap.add_argument("--days", type=int, default=0, help="只补最近 N 天内出赛的记录（默认全量）")
    ap.add_argument("--limit", type=int, default=0, help="调试：只处理前 N 场")
    ap.add_argument("--dry-run", action="store_true", help="只列清单，不抓取")
    a = ap.parse_args()
    run(a.days, a.limit, a.dry_run)
