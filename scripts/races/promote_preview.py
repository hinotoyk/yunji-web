#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""速览记录转正式：`--day` 先落 SP 速览 → 本脚本抓 db 成绩页，把速览整条换成正式记录。

分工（2026-12-01 用户定稿）：
  `--day` 用 SP 结果页把当天赛果**当天**落库，记录带 `速览: "sp"` —— 只服务比赛记录列表
  （展示 + 列表筛选），**不进任何派生计算**（収得賞金 / 通算成績_逐场 / 主勝鞍 / 时间线 / 日期图 / 统计）。
  db 马匹成绩页滞后 2~3 天，到位后本脚本按马抓一页成绩页，merge_races 把**整条速览记录删除、
  换成 db 记录**（DB 拥有全部字段，含 コース），此后该条才进入计算。

为什么是「整条替换」而不是「字段级补空」（同日方案改判）：
  混合两个来源的字段会让口径变成「一半 SP 一半 db」，谁也说不清某个值来自哪张页面；
  而统计/时间线/日期图都基于逐场记录重算 → 混出来的记录会污染派生结果。
  替换口径下，速览记录的生命周期很短（≤3 天），且从始至终不进计算，边界干净。

默认只处理「日付 ≤ 今天−2 天」且回看 30 天内的速览记录：更新的 db 大概率还没收录，
试了也是白花请求；更旧的超过窗口说明 db 长期没有（取消/除外场），不再反复试。

用法:
    python promote_preview.py                 # 默认窗口（≥2 天、回看 30 天）
    python promote_preview.py --min-age 3     # 更保守：等 db 更久再试
    python promote_preview.py --days 90       # 放宽回看（历史遗漏补一轮）
    python promote_preview.py --dry-run       # 只列待替换清单，不抓取
"""
import argparse
import json
import sys
from datetime import date, timedelta

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
import common        # noqa: E402
import fetch_races   # noqa: E402  复用成绩页取值管线（parse + SP 富化 + 人物页归一）

DEFAULT_DAYS = 30        # 回看窗口（天）
DEFAULT_MIN_AGE = 2      # 最少等几天再试（db 实测滞后 2~3 天）


def scan(window_days=DEFAULT_DAYS, min_age_days=DEFAULT_MIN_AGE):
    """扫 data/races/*.json → {id_s: [{日付, 場名, R, 空字段}]}；只收速览记录（速览=sp）。"""
    lo = (date.today() - timedelta(days=window_days)).isoformat()
    hi = (date.today() - timedelta(days=min_age_days)).isoformat()
    pending = {}
    for p in sorted(common.RACES_DATA_DIR.glob("*.json")):
        try:
            recs = json.loads(p.read_text(encoding="utf-8"))
        except Exception:          # noqa: BLE001  单个文件坏掉不该拦整轮
            continue
        for r in recs or []:
            if not common.is_preview(r):
                continue
            d = str(r.get("日付") or "").strip()
            if not d or d < lo or d > hi:
                continue
            pending.setdefault(p.stem, []).append({
                "日付": d,
                "場名": r.get("場名", ""),
                "R": r.get("R", ""),
                "空字段": [k for k in common.PREVIEW_EMPTY_FIELDS if common.is_blank(r.get(k))],
            })
    return pending


def run(window_days=DEFAULT_DAYS, min_age_days=DEFAULT_MIN_AGE, dry_run=False):
    """抓取阶段：只写缓存，落库交给 merge_races（唯一写 races 文件的地方 → 整条替换速览记录）。"""
    pending = scan(window_days, min_age_days)
    if not pending:
        print(f"✔ 无待替换的速览记录（日付 ≤ 今天−{min_age_days} 天 · 回看 {window_days} 天）")
        return {}

    n_rec = sum(len(v) for v in pending.values())
    print(f"◈ 待转正式的速览记录：{len(pending)} 匹 / {n_rec} 条"
          f"（日付 ≤ 今天−{min_age_days} 天 · 回看 {window_days} 天）")
    by_date = {}
    for items in pending.values():
        for it in items:
            by_date.setdefault(it["日付"], []).append(f"{it['場名']}{it['R']}R")
    for d in sorted(by_date):
        print(f"   · {d}: {len(by_date[d])} 场")

    if dry_run:
        for id_s, items in list(pending.items())[:20]:
            for it in items:
                gap = "/".join(it["空字段"]) or "无缺列"
                print(f"   - id={id_s} {it['日付']} {it['場名']}{it['R']}R 速览缺: {gap}")
        print("[dry-run] 未抓取")
        return pending

    horses = {str(h.get("id")): h for h in common.load_basic()["horses"]}
    targets = {id_s: horses[id_s] for id_s in pending
               if id_s in horses and str(horses[id_s].get("nk_id") or "").strip()}
    miss = [id_s for id_s in pending if id_s not in targets]
    if miss:
        print(f"⚠ {len(miss)} 匹不在 basic.json / 无 nk_id → 跳过（速览记录与标记保留）："
              f"{','.join(miss[:10])}")
    if not targets:
        return pending

    print(f"\n◈ 抓成绩页 {len(targets)} 匹（每匹 1 次 db 请求，按域限速）…")
    fetch_races._fetch(targets, force=False)
    print("   → 缓存已写；随后 merge_races.py 会把同双键的速览记录整条换成 db 记录")
    return pending


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="速览记录转正式：按马抓成绩页，merge 整条替换")
    ap.add_argument("--days", type=int, default=DEFAULT_DAYS, help=f"回看天数（默认 {DEFAULT_DAYS}）")
    ap.add_argument("--min-age", type=int, default=DEFAULT_MIN_AGE,
                    help=f"最少等几天再试（默认 {DEFAULT_MIN_AGE}：db 滞后 2~3 天）")
    ap.add_argument("--dry-run", action="store_true", help="只列待替换清单，不抓取")
    a = ap.parse_args()
    run(a.days, a.min_age, a.dry_run)
