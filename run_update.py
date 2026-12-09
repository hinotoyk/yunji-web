#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一更新入口：11 种更新策略（供日常运行与 GitHub Actions 定时调用；--since 为 --races 的修饰参数）。

策略（互斥，--since 可修饰 --races）：
  --init        初始化：删空 data/ 从 0 全量（复用 run_full_test.py 的完整测试流程）
  --basic       基本数据增量：新马对账建档(--year) + 补缺(血统/nk_id/意味/详情) + merge
  --races       比赛数据增量：详情更新+判变 → 成绩增量(SP页含格/条件/調教師/本賞金) → 台账海外 → 合并
  --horse id    定向更新：只处理指定 id 的马（详情更新 + 成绩增量 + 台账海外 + 合并；
                台账环防「海外台账马 races 文件丢失后被成绩页 0 场误判为空」——见 README「维护与排障」）
  --races-force 比赛全量刷新：全部马重抓成绩页（覆盖式重建，历史数据修正用；已有记录缺失字段一并回填）
  --day YYYYMMDD[,..]|auto  按日更新（**默认唯一路径**）：SP 结果页当天落速览 → db 成绩页到了转正式。
                       ① 速览段：当天全部比赛(SP 结果页)按 nk_id 匹配库内马，同页取值直接入库
                          （不等 netkeiba 马匹成绩页，它滞后 2~3 天），记录带 速览="sp"；
                          速览记录**只进比赛记录列表**（展示 + 列表筛选），不进任何派生计算；
                       ② 转正段：先把过了等值窗口的速览记录抓一次成绩页 → merge 把**整条速览记录
                          删除、换成 db 记录**（DB 拥有全部字段），此后才进统计/时间线/日期图。
                       auto = 先做漏赛日检测（库内最新日付+1 逐日探测 netkeiba 到今天，赛日全扫）再并显式日期，
                       兜 GitHub cron 延迟跨日导致的漏抓（2026-11-25 事故：11-22/23 两天被静默跳过）。
                       支持多日期、--jra-only、--no-promote（只落速览不转正）、--no-names（跳过人物页）、
                       --from-db（应急：改走成绩页取值）。
  --promote     只跑转正段：扫出仍带 速览="sp" 的记录，按马抓成绩页 → 整条替换（--days/--min-age 调窗口）。
                       平时由 --day 自动带上，这里用于人工补一轮（例如放宽窗口、db 积压后集中转正）。
  --repair-sp    SP 结果页回填：按 race_id 回源**一次**，把这张页面独有的列一次全取 ——
                 `条件記号` 组（RaceData02）/ `馬身`（着差列原值）/ `コース`（RaceData01 方向+段位）。
                       三者同源同页，所以只请求一次。旧 --repair-course / --repair-marks /
                       --repair-margin 三个入口保留为**同义别名**（逐列拆开会把同一 URL 请求三次）。
                       不补 通過/ペース/賞金（归 db 成绩页），本賞金两侧都在同页解析阶梯、天然有值。
  --check       数据校验：引用完整性 + 通算战数 vs 文件出赛数（--fix 自动补跑）+ 日期图断言(node)
  --since N     轻量时段增量：只抓最近 N 天内出赛的马的成绩（不跑详情/判变，需配合 --races；
                含台账环防海外台账马误伤）
  --ledger      仅台账：只拉台账海外场并入（不跑 netkeiba）
  --video       视频回放：抓 B 站 UP 主视频清单 + 离线匹配 → data/video-map.json（本地跑；CI 不抓 B 站）
  --ci          CI 全自动：基本增量 + 比赛增量 + 校验 + 日期图断言(node) + git 提交（全部通过才提交）

输出约定：详细输出进 test-logs/update-<时间戳>.log，stdout 每步一行状态（便于远程监督）。

用法:
    python run_update.py --init
    python run_update.py --basic --year 2025,2026
    python run_update.py --races                # 比赛增量（判变∪缺失∪无文件）
    python run_update.py --races --since 7      # 轻量：只抓最近 7 天出赛的马
    python run_update.py --day auto             # 按日更新：SP 当天落值 + 旧账补全（CI 每日跑这条）
    python run_update.py --day 20261129          # 补指定日（同样两段）
    python run_update.py --promote               # 只转正：速览记录换成 db 版本
    python run_update.py --promote --days 90     # 放宽回看窗口补一轮
    python run_update.py --repair-sp             # 补历史缺失的 条件記号组 / 馬身 / コース（回源 SP 结果页，一次全取）
    python run_update.py --horse 1,2,3
    python run_update.py --races-force
    python run_update.py --check --fix
    python run_update.py --ledger
    python run_update.py --video                # 视频回放（B 站抓取在本地跑）
    python run_update.py --ci [--year 2025,2026]
"""
import argparse
import datetime
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))   # 引导 scripts/core/（纯 stdlib）
from core import runtime, sire_config  # noqa: E402

runtime.install_utf8_stdout()

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
BASIC = ROOT / "scripts" / "basic"
RACES = ROOT / "scripts" / "races"
CHECK = ROOT / "scripts" / "check_data.py"
TIMELINE = ROOT / "scripts" / "timeline" / "build_timeline.py"   # 时间线事件预计算 → data/timeline.json
DATECHART = ROOT / "scripts" / "datechart" / "build_datechart.py"  # 日期图数据预计算 → data/datechart.json
VERIFY_DATECHART = ROOT / "scripts" / "datechart" / "verify_datechart.cjs"  # 日期图断言校验（node：产物契约/源对账/页面冒烟）
STATS = ROOT / "scripts" / "stats" / "build_stats.py"               # 统计总览数据预计算 → data/stats.json
VERIFY_STATS = ROOT / "scripts" / "stats" / "verify_stats.cjs"      # 统计总览断言校验（node：产物契约/源对账/页面冒烟）
VERIFY_RACES_DRILL = ROOT / "scripts" / "races" / "verify_drill.cjs"      # 比赛记录页下钻冒烟（统计矩阵行 → races.html?f= 全链路）
VERIFY_RACES_RESULT = ROOT / "scripts" / "races" / "verify_result.cjs"    # 比赛记录页着顺三态口径对账（读 data/races 全量）
VIDEO = ROOT / "scripts" / "video"                                       # 视频回放（B 站抓取 + 离线匹配 → data/video-map.json）
FULL_TEST = ROOT / "run_full_test.py"
LOG_DIR = ROOT / "test-logs"
PY = sys.executable

"""步骤看门狗：连续 IDLE_TIMEOUT 秒**没有任何输出**判为卡死（2026-11-13 取代原单步总时长超时）。

为什么砍掉总时长超时：抓取耗时是随机变量（fork 实测 JBIS 单页 0.5~330s，同站差 600 倍），
任何固定值或按马数缩放都是在赌；赌输的代价不是「慢」，而是白跑数小时后被杀、再拿不完整的缓存
去合并 —— 比不设超时更糟。而脚本每匹马都会 print 进度，天然有心跳：还在动就不该杀。
总时长兜底交给 CI 的 job timeout-minutes（= GitHub 单 job 上限 6h），那是需求不是估计，不会错。

20 分钟的依据：单请求超时 90s（net.TIMEOUT）× 最多 4 次重试 + 退避 ≈ 7 分钟，留 3 倍余量。"""
IDLE_TIMEOUT = 1200
TOTAL_TIMEOUT = 0        # 总时长兜底（秒），0 = 不设；仅调试/本地应急时可临时给值

TS = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
LOG_FILE = LOG_DIR / f"update-{TS}.log"
results = []


def log(msg="", echo=True):
    line = f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}"
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    if echo:
        print(line, flush=True)


def startup_notice():
    """启动自检：打印卡死判据 + 库内马数（马数只作现场参考，不再据此推算超时）。

    为什么不再按马数算超时：耗时 ≈ 固定成本 + 每匹请求数 × 单请求成本，而单请求成本本身受
    风控/网络抖动支配（同站可差数百倍），算出来的值给的是虚假安全感。判据改成「有没有在动」。"""
    n = None
    try:
        with open(DATA / "basic.json", "r", encoding="utf-8") as f:
            n = len((json.load(f) or {}).get("horses") or [])
    except Exception:
        pass                                   # 首次运行还没有 basic.json：正常，不必报错
    log(f"卡死判据：连续 {IDLE_TIMEOUT // 60} 分钟无输出即中止（不设总时长上限，兜底 = CI job timeout）"
        f" · 库内马数 {n if n is not None else '未知（尚无 data/basic.json）'}")


def finish(code=0):
    """收尾：打印本轮步骤汇总后退出。正常结束与「卡死中止」共用，保证中止路径也留下汇总。"""
    log("\n══ 更新结束 ══")
    total = sum(dt for _, _, dt in results)
    log(f"总耗时 {total/60:.1f} 分钟 · 步骤: " + " · ".join(
        f"{n}{'OK' if rc == 0 else f'FAIL({rc})'}" for n, rc, _ in results))
    sys.exit(code)


def run_step(name, script, *args, exe=None):
    """跑一步子进程（默认 python，exe="node" 跑断言脚本）。

    输出**流式**落日志（原 capture_output 要等子进程退出才拿得到输出，卡死时日志一个字都没有、
    也无法判断「还在动没在动」）：边跑边写 + 记最后一次输出时间 → 连续 IDLE_TIMEOUT 秒无输出
    即判卡死、杀进程、**整轮中止**（继续 merge 会拿不完整缓存合成一份看着正常的库）。
    返回 (returncode, 耗时秒)；卡死时直接 finish(2) 退出，不返回。"""
    log(f"\n───── [{name}] {Path(script).name} {' '.join(args)} ─────", echo=False)
    t0 = time.time()
    try:
        p = subprocess.Popen([exe or PY, str(script), *args],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace", bufsize=1,
                             env={**os.environ, "PYTHONUNBUFFERED": "1"})
    except OSError as e:
        log(f"✗ [{name}] 启动失败: {e}")
        results.append((name, -1, time.time() - t0))
        return -1, time.time() - t0

    q = queue.Queue()

    def _pump():
        try:
            for line in p.stdout:
                q.put(line)
        finally:
            q.put(None)                        # 哨兵：子进程退出（含被 kill）

    threading.Thread(target=_pump, daemon=True).start()

    last_out = time.time()
    killed = ""
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        while True:
            try:
                line = q.get(timeout=5)
            except queue.Empty:
                now = time.time()
                if now - last_out > IDLE_TIMEOUT:
                    killed = f"连续 {IDLE_TIMEOUT}s 无输出"
                elif TOTAL_TIMEOUT and now - t0 > TOTAL_TIMEOUT:
                    killed = f"总时长超过 {TOTAL_TIMEOUT}s"
                if killed:
                    p.kill()                   # 杀掉后直接跳出，不再等队列（_pump 在 daemon 线程里自行收尾）
                    break
                continue
            if line is None:
                break
            last_out = time.time()
            f.write(line if line.endswith("\n") else line + "\n")
            f.flush()

    rc = p.wait()
    dt = time.time() - t0
    if killed:
        log(f"✗ [{name}] 判为卡死（{killed}）· 已耗时 {dt/60:.1f} 分钟")
        log("→ 整轮中止：不再执行后续步骤，也不提交（避免用不完整缓存合并出少数据的库）")
        results.append((name, -1, dt))
        finish(2)
    results.append((name, rc, dt))
    status = "完成" if rc == 0 else f"失败(exit={rc})"
    log(f"✔ [{name}] {status} · 耗时 {dt/60:.1f} 分钟")
    return rc, dt


def git_commit_if_changed():
    """data/ 有变化才 git 提交；无 git 仓库时跳过并提示。"""
    log("── git 提交（仅 data/ 有变化时） ──")
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "data/"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            log("⚠ 非 git 仓库（尚未 git init / 未配置 remote）→ 跳过提交，数据已保存在 data/")
            return
        if not (r.stdout or "").strip():
            log("✔ data/ 无变化，跳过提交")
            return
        changed = [ln.split()[1] for ln in r.stdout.splitlines() if ln.strip()]
        log(f"  变更 {len(changed)} 项，提交中…")
        for cmd in (["git", "-C", str(ROOT), "add", "data/"],
                    ["git", "-C", str(ROOT), "commit", "-m", f"data: auto update {TS}"]):
            c = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if c.returncode != 0:
                log(f"⚠ git {cmd[2]} 失败: {(c.stderr or c.stdout or '').strip()[:200]}")
                return
        push = subprocess.run(["git", "-C", str(ROOT), "push"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if push.returncode == 0:
            log("✔ 已提交并推送")
        else:
            log(f"⚠ 已提交但推送失败: {(push.stderr or '').strip()[:200]}（可手动 git push）")
    except Exception as e:  # noqa: BLE001
        log(f"⚠ git 操作异常: {e}")


def run_ledger():
    """台账环（--ledger / --horse / --races --since 三处同款收口）：
    台账启用则拉取海外场；未启用则跳过并清理残留缓存（防 merge 误消费存量）。"""
    if not sire_config.ledger_url():
        # D5：台账关闭态只跳 fetch_ledger 一步，merge/派生照跑（空缓存下均为 no-op）
        log("台账未启用（config/sire.json 的 ledger.url 为空）→ 跳过台账拉取，merge/派生照跑")
        # D6 编排层清理：fetch_ledger 未启用时不会被调用，残留缓存由这里显式清（防 merge 误消费存量）
        # 缓存真实路径 = data/_tmp/races/ledger.json（races/common.py TMP_DIR = constants.tmp_dir("races")）
        _stale = DATA / "_tmp" / "races" / "ledger.json"
        if _stale.exists():
            _stale.unlink()
            log(f"✔ 已清理残留台账缓存: {_stale}")
    else:
        run_step("台账·海外拉取", RACES / "fetch_ledger.py")


def main():
    ap = argparse.ArgumentParser(description="统一更新入口（11 种策略）")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--init", action="store_true", help="初始化：删空 data/ 从 0 全量")
    g.add_argument("--basic", action="store_true", help="基本数据增量")
    g.add_argument("--races", action="store_true", help="比赛数据增量")
    g.add_argument("--horse", help="定向：逗号分隔的指定 id")
    g.add_argument("--races-force", action="store_true", help="比赛全量刷新")
    g.add_argument("--day", help="按日更新（SP 落值 + 旧账补空）：YYYYMMDD / 逗号分隔 / auto")
    g.add_argument("--promote", "--fill", dest="promote", action="store_true",
                   help="只转正：速览记录抓成绩页 → 整条换成 db 记录（--fill 为旧名，仍可用）")
    g.add_argument("--repair-sp", "--repair-course", "--repair-marks", "--repair-margin",
                   dest="repair_sp", action="store_true",
                   help="SP 结果页回填：一次抓取补 条件記号组 / 馬身 / コース（三个旧入口为同义别名）")
    g.add_argument("--check", action="store_true", help="数据校验")
    g.add_argument("--ledger", action="store_true", help="仅台账海外并入")
    g.add_argument("--video", action="store_true", help="视频回放：抓 B 站 UP 主清单 + 匹配落盘（本地跑，CI 不抓 B 站）")
    g.add_argument("--ci", action="store_true", help="CI 全自动：基本+比赛+校验+日期图/统计/下钻断言+git 提交")
    ap.add_argument("--year", default="", help="建档年份（--basic/--ci 用，如 2025,2026；默认现有年份）")
    ap.add_argument("--since", type=int, default=0, help="时段增量天数（配 --races，轻量模式）")
    ap.add_argument("--fix", action="store_true", help="配 --check：校验后自动补跑修复")
    ap.add_argument("--limit", type=int, default=0, help="调试：每环只处理前 n")
    ap.add_argument("--jra-only", action="store_true", help="配 --day：跳过 NAR 地方")
    ap.add_argument("--no-names", action="store_true", help="配 --day：跳过骑手/调教师人物页（快，名字为 SP 简名）")
    ap.add_argument("--no-promote", "--no-fill", dest="no_promote", action="store_true",
                    help="配 --day：只落速览，不跑转正段")
    ap.add_argument("--from-db", action="store_true", help="配 --day：应急，改走 db 成绩页取值（会等 db 滞后）")
    ap.add_argument("--days", type=int, default=0, help="配 --promote：回看天数（默认 30）")
    ap.add_argument("--include-preview", action="store_true",
                    help="配 --repair-marks / --repair-margin：连 速览(sp) 记录一起补（默认跳过，等 db 转正整条替换）")
    ap.add_argument("--min-age", dest="min_age", type=int, default=-1,
                    help="配 --promote/--day：最少等几天再转正（默认 2）")
    args = ap.parse_args()
    preview_args = ["--include-preview"] if args.include_preview else []

    log(f"══ 更新开始 {TS} · 策略: {next(k for k in ('init','basic','races','horse','races_force','day','promote','repair_sp','check','ledger','video','ci') if getattr(args, k))} ══ 日志: {LOG_FILE}")
    startup_notice()

    def lim():
        return ["--limit", str(args.limit)] if args.limit else []

    if args.init:
        run_step("初始化·从0全量", FULL_TEST)
    elif args.basic:
        y = ["--year", args.year] if args.year else []
        run_step("建档·新马对账", BASIC / "build_registry.py", *y)
        run_step("基础·补缺+合并", BASIC / "run_all.py")
        run_step("时间线·事件预计算", TIMELINE)
        run_step("日期图·数据预计算", DATECHART)
        run_step("统计·数据预计算", STATS)
    elif args.races:
        if args.since:
            run_step("比赛·轻量时段增量", RACES / "fetch_races.py", "--since", str(args.since), *lim())
            run_ledger()
            run_step("比赛·合并", RACES / "merge_races.py")
        else:
            run_step("比赛·增量流水线", RACES / "run_all.py", *lim())
        run_step("时间线·事件预计算", TIMELINE)
        run_step("日期图·数据预计算", DATECHART)
        run_step("统计·数据预计算", STATS)
    elif args.horse:
        ids = [x.strip() for x in args.horse.split(",") if x.strip()]
        if not ids:
            sys.exit("--horse 需要至少一个 id")
        run_step("比赛·详情更新(定向)", RACES / "fetch_detail.py", "--id", ",".join(ids))
        run_step("比赛·成绩增量(定向)", RACES / "fetch_races.py", "--id", ",".join(ids))
        run_ledger()
        run_step("比赛·合并", RACES / "merge_races.py")
        run_step("时间线·事件预计算", TIMELINE)
        run_step("日期图·数据预计算", DATECHART)
        run_step("统计·数据预计算", STATS)
    elif args.races_force:
        run_step("比赛·全量刷新", RACES / "run_all.py", "--force")
        run_step("时间线·事件预计算", TIMELINE)
        run_step("日期图·数据预计算", DATECHART)
        run_step("统计·数据预计算", STATS)
    elif args.day:
        parts = [x.strip().lower() for x in re.split(r"[,，]", args.day) if x.strip()]
        has_auto = "auto" in parts
        dates = [d for d in parts if re.match(r"^\d{8}$", d)]
        if not has_auto and not dates:
            sys.exit("--day 需要 YYYYMMDD、逗号分隔多个或 auto（漏赛日检测）")
        day_args = []
        if args.jra_only:
            day_args.append("--jra-only")
        if args.no_names:
            day_args.append("--no-names")
        if args.no_promote:
            day_args.append("--no-promote")
        if args.from_db:
            day_args.append("--from-db")
        if args.min_age >= 0:
            day_args += ["--promote-min-age", str(args.min_age)]
        # auto 原样透传（fetch_day.py 负责解析检测），显式日期保留原样以便混用
        run_step("比赛·按日落值+补全", RACES / "fetch_day.py", args.day.replace("，", ","), *day_args)
        run_step("比赛·合并", RACES / "merge_races.py")
        run_step("时间线·事件预计算", TIMELINE)
        run_step("日期图·数据预计算", DATECHART)
        run_step("统计·数据预计算", STATS)
    elif args.promote:
        promote_args = []
        if args.days:
            promote_args += ["--days", str(args.days)]
        if args.min_age >= 0:
            promote_args += ["--min-age", str(args.min_age)]
        run_step("比赛·速览记录转正", RACES / "promote_preview.py", *promote_args)
        run_step("比赛·合并", RACES / "merge_races.py")
        run_step("时间线·事件预计算", TIMELINE)
        run_step("日期图·数据预计算", DATECHART)
        run_step("统计·数据预计算", STATS)
    elif args.repair_sp:
        run_step("比赛·SP 字段回填", RACES / "repair_sp.py", *preview_args)
        run_step("比赛·合并", RACES / "merge_races.py")
        run_step("时间线·事件预计算", TIMELINE)
        run_step("日期图·数据预计算", DATECHART)
        run_step("统计·数据预计算", STATS)
    elif args.check:
        run_step("数据校验", CHECK, *(["--fix"] if args.fix else []))
        run_step("日期图·断言校验", VERIFY_DATECHART, exe="node")
        run_step("统计·断言校验", VERIFY_STATS, exe="node")
        run_step("比赛记录·下钻冒烟", VERIFY_RACES_DRILL, exe="node")
        run_step("比赛记录·结果对账", VERIFY_RACES_RESULT, exe="node")
    elif args.ledger:
        run_ledger()
        run_step("比赛·合并", RACES / "merge_races.py")
        run_step("时间线·事件预计算", TIMELINE)
        run_step("日期图·数据预计算", DATECHART)
        run_step("统计·数据预计算", STATS)
    elif args.video:
        run_step("视频·抓取清单", VIDEO / "fetch_video.py")
        run_step("视频·匹配落盘", VIDEO / "build_video_map.py")
    elif args.ci:
        y = ["--year", args.year] if args.year else []
        run_step("CI·建档新马对账", BASIC / "build_registry.py", *y)
        run_step("CI·基础补缺+合并", BASIC / "run_all.py")
        run_step("CI·比赛增量流水线", RACES / "run_all.py", *lim())
        run_step("CI·时间线事件预计算", TIMELINE)
        run_step("CI·日期图数据预计算", DATECHART)
        run_step("CI·统计数据预计算", STATS)
        run_step("CI·数据校验", CHECK)
        rc_verify = run_step("CI·日期图断言校验", VERIFY_DATECHART, exe="node")[0]
        rc_stats = run_step("CI·统计断言校验", VERIFY_STATS, exe="node")[0]
        rc_drill = run_step("CI·比赛记录下钻冒烟", VERIFY_RACES_DRILL, exe="node")[0]
        rc_result = run_step("CI·比赛记录结果对账", VERIFY_RACES_RESULT, exe="node")[0]
        if rc_verify != 0 or rc_stats != 0 or rc_drill != 0 or rc_result != 0:
            log("✗ 断言校验失败 → 跳过数据提交（先修复，再重跑 --ci）")
        else:
            git_commit_if_changed()

    finish(0)


if __name__ == "__main__":
    main()
