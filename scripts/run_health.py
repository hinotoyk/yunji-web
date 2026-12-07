#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行健康检查：本轮抓取是否「被上游限流 / 大面积失败」。

为什么单独一个脚本：判定要读的都是**跨进程落盘信号** —— 抓取跑在子进程里，编排层
`run_update.py` 与 CI 都看不到它的内存状态，只能看文件：
  ① `data/races_report.md` 的「抓取失败 N 匹」（fetch_races / fetch_detail 记账后由 merge 写）
  ② `data/fetch_log.jsonl` 里 `status == "BREAKER"` 的风控事件（`core.net._trip` 触发时写）

判红条件（任一命中）：
  - 出现**域级熔断**（某个域连续 3 次被拒 → 本次运行整域停手，后续 URL 全部快速失败）
  - **抓取失败率 > 10%**（分母 = 详情更新 + 抓取失败，即本轮「该抓多少匹」）
  - **某域请求失败率 > 10%**（分母 = 该域窗口内 200 + ERR，样本 < 20 不参与）
    —— 这条是为 `--day` 准备的：按天更新不跑马成绩页，报告里「抓取失败」恒为 0，只能看日志口径。

定位 = **红但不拦**（2026-12-01 定稿）：数据照常提交、照常部署，只是把 run 标红让人看一眼 ——
被限流时抓到的仍是「半份但正确」的数据，丢掉比留着更亏；但静默漏抓必须留下痕迹。
副作用（2026-12-07 已解除）：`status.yml` / `video-task.yml` 原挂在 `workflow_run.conclusion == 'success'`
上，update-data 变红会连带当天不跑它们（2026-12-03~06 实测连停 4 天）。现改为 `!= 'cancelled'`
—— 红只表示「这轮是半份数据」，不再连带停掉日频任务。若今后新增挂在 workflow_run 上的下游任务，
同样别用 `== 'success'` 做门槛。

用法：
  python scripts/run_health.py                     # 只报告，退出码恒 0
  python scripts/run_health.py --fail              # 有风险 → 退出码 1（CI 用）
  python scripts/run_health.py --since "2026-12-01 11:15:00"   # 指定窗口起点（CI 传 job 起始时间）
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

FAIL_RATE_LIMIT = 0.10          # 抓取失败率红线
WINDOW_HOURS = 6                # 未指定 --since 时：以报告生成时间为终点往前推的窗口（= job 硬上限）

TS_FMT = "%Y-%m-%d %H:%M:%S"


def _read(path):
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return ""


def parse_report():
    """从 races_report.md 取 (生成时间, 详情更新匹数, 抓取失败匹数)；缺项返回 None。"""
    text = _read(DATA / "races_report.md")
    if not text:
        return None
    gen = re.search(r"生成时间[:：]\s*([\d]{4}-[\d]{2}-[\d]{2} [\d]{2}:[\d]{2}:[\d]{2})", text)
    upd = re.search(r"详情更新[:：]\s*(\d+)\s*匹", text)
    fail = re.search(r"抓取失败[:：]\s*(\d+)\s*匹", text)
    return {
        "生成时间": gen.group(1) if gen else None,
        "详情更新": int(upd.group(1)) if upd else 0,
        "抓取失败": int(fail.group(1)) if fail else 0,
    }


def scan_log(since):
    """窗口内（ts >= since）的 BREAKER 事件与按域成功/失败计数。"""
    breakers, stats = [], {}
    log = DATA / "fetch_log.jsonl"
    if not log.exists():
        return breakers, stats
    with open(log, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            ts = d.get("ts") or ""
            if since and ts < since:
                continue
            host = d.get("host") or "?"
            status = str(d.get("status") or "")
            if status == "BREAKER":
                breakers.append(d)
                continue
            slot = stats.setdefault(host, {"ok": 0, "err": 0})
            if status.startswith("2"):
                slot["ok"] += 1
            elif status == "ERR":
                slot["err"] += 1
    return breakers, stats


def main():
    ap = argparse.ArgumentParser(description="本轮抓取风控体检（限流 / 大面积失败）")
    ap.add_argument("--fail", action="store_true", help="有风险时退出码 1（CI 用）；默认只报告")
    ap.add_argument("--since", default="", help="窗口起点 YYYY-MM-DD HH:MM:SS（默认按报告生成时间倒推 6h）")
    ap.add_argument("--limit", type=float, default=FAIL_RATE_LIMIT, help="失败率红线，默认 0.10")
    args = ap.parse_args()

    rep = parse_report()
    since = args.since.strip()
    if not since:
        end = rep["生成时间"] if rep and rep.get("生成时间") else datetime.now().strftime(TS_FMT)
        try:
            end_dt = datetime.strptime(end, TS_FMT)
        except ValueError:
            end_dt = datetime.now()
        since = (end_dt - timedelta(hours=WINDOW_HOURS)).strftime(TS_FMT)

    breakers, stats = scan_log(since)
    fail_n = rep["抓取失败"] if rep else 0
    tried = (rep["详情更新"] + fail_n) if rep else 0
    rate = (fail_n / tried) if tried else 0.0

    risks = []
    if breakers:
        hosts = "、".join(sorted({b.get("host") or "?" for b in breakers}))
        risks.append(f"域级熔断：{hosts}")
    if rate > args.limit:
        risks.append(f"抓取失败率 {rate * 100:.1f}% > {args.limit * 100:.0f}%")
    # 日志口径的重灾域：按天更新（--day）不跑马成绩页，报告里「抓取失败」恒为 0 → 只能看日志成功率。
    # 样本少于 MIN_SAMPLE 的域不参与判定（1/1 失败不代表被限流）。
    MIN_SAMPLE = 20
    for host, s in sorted(stats.items()):
        total = s["ok"] + s["err"]
        if total >= MIN_SAMPLE and s["err"] / total > args.limit:
            risks.append(f"{host} 请求失败 {s['err']}/{total}（{s['err'] / total * 100:.1f}%）")

    print(f"风控体检（窗口 {since} 起）")
    if rep is None:
        print("- 未找到 data/races_report.md（本轮没跑比赛管线？）")
    else:
        print(f"- 抓取失败: {fail_n} 匹 / 本轮应抓 {tried} 匹（{rate * 100:.1f}%）")
    if breakers:
        for b in breakers:
            print(f"- 熔断事件: {b.get('ts')} {b.get('host')}｜{b.get('note')}")
    if stats:
        print("- 请求量: " + " · ".join(
            f"{h} {s['ok'] + s['err']}（失败 {s['err']}）"
            for h, s in sorted(stats.items(), key=lambda kv: -(kv[1]["ok"] + kv[1]["err"]))))
    if not risks:
        print("结论: ✅ 正常")
        return 0

    msg = "；".join(risks)
    print(f"结论: ❌ 需要人工看一眼 —— {msg}")
    print("      数据已照常提交/部署（红但不拦），但本轮是「半份数据」：漏抓的马次日判变会自动补。")
    if args.fail:
        print(f"::error::抓取被限流（{msg}）—— 本轮数据已提交，但请确认是否要手动补跑")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
