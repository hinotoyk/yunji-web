#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""日期图数据预计算：读 data/basic.json + data/races/*.json → data/datechart.json

产物字段契约见 docs/SCHEMA.md（6a 搬家）；页面只做渲染，聚合口径全在前端。
"""
import datetime
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # scripts/ 入 sys.path（直跑脚本）
from core import artifacts, constants, grade, runtime    # noqa: E402

runtime.install_utf8_stdout()

ROOT = constants.ROOT
DATA = constants.DATA_DIR

# 重赏判定（同 races.html「重赏」筛选 / timeline.py GRADED 口径；单一出处 = config/grade-table.json，
# GRADED 由徽章类 ∈ {g1,g2,g3} 派生；L/OP 在页面有级别徽章但不计入重赏 → 🏆 计数用本集合）
TROPHY_GRADES = grade.load_grade()["GRADED"]


def norm_place(v):
    """結果 → p：数字（int/数字串）→ int；未完走（中止/取消/除外/失格）→ 原样字符串。"""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return v
    s = str(v if v is not None else "").strip()
    if not s:
        return ""
    try:
        return int(s)
    except ValueError:
        return s


def _raw(v):
    """原样透传：None/缺失 → 空串，其余（int/str）不动。斤量/人气/马体重等海外值可能为 str。"""
    return "" if v is None else v


def build_runs(horses):
    """全库出走记录 → 渲染就绪 runs[]（字段同构，纯抽取+归一，不聚合）。"""
    runs = []
    for h in horses:
        rf = h.get("races_file")
        if not rf:                       # 与 build_timeline.py 一致：无成绩文件（未出道等）跳过
            continue
        f = ROOT / rf                    # races_file 已含 data/ 前缀（如 data/races/1.json）
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        arr = artifacts.records_of(data, calc=True)   # 速览记录（SP 当天先落）不进统计，见 SCHEMA §2
        for r in arr:
            d = str(r.get("日付") or "")
            if not d:
                continue
            dist = r.get("距離")
            runs.append({
                "d": d,
                "id": h.get("id"),
                "h": h.get("馬名") or r.get("出走馬名") or h.get("欧字馬名") or "",
                "hc": h.get("香港馬名") or h.get("自译馬名") or "",
                "sx": str(r.get("性") or ""),        # 当场比赛 性（牡/牝/セ）—— 明细 性齢 列（§78.1）
                "ya": _raw(r.get("年齢")),           # 当场比赛 年齢（int/str 原样，同 ki/nk/bw 口径）
                "rid": _raw(r.get("race_id")),       # netkeiba 赛事 id（''=台账等无 id；明细赛事名跳结果页用，§80）
                "r": str(r.get("レース名") or ""),
                "g": str(r.get("格") or ""),
                "v": str(r.get("場名") or ""),
                "R": r.get("R") if r.get("R") not in (None, "") else "",
                "hs": str(r.get("発走") or ""),
                "dist": dist if isinstance(dist, (int, float)) and not isinstance(dist, bool) else "",
                "s": str(r.get("芝ダ") or ""),
                "p": norm_place(r.get("結果")),
                "pr": artifacts.norm_prize(r.get("賞金")),
                "vt": str(r.get("venue_type") or ""),
                "bk": str(r.get("馬場") or ""),
                "tn": str(r.get("天候") or ""),      # 天候（曇/晴/…；mb 卡片赛事行，§165 mb 全字段）
                "wk": _raw(r.get("枠番")),           # 枠番（int/str 原样，'' 缺失；明细列 §159 全站统一 18 列）
                "ub": _raw(r.get("馬番")),           # 馬番（同上）
                "ki": _raw(r.get("斤量")),
                "nk": _raw(r.get("人気")),
                "tm": str(r.get("タイム") or ""),
                "ts": _raw(r.get("頭数")),           # 頭数（int/''；mb 番号行 出赛数，§165）
                "cs": str(r.get("着差") or ""),      # 着差（"0.0"/クビ 等/''；mb 时间行，§165）
                "od": _raw(r.get("単勝")),           # 単勝オッズ（num/str/''；mb 体重行 赔率，§165）
                "ag": str(r.get("上り") or ""),      # 後3F（明细列 §101；''=未完走等）
                "ms": str(r.get("末脚") or ""),      # 末脚 金/银/铜（后3F 徽章配色判断用，§100/§101）
                "bw": _raw(r.get("馬体重")),
                "dz": str(r.get("増減") or ""),
                "jk": str(r.get("騎手") or ""),
                "tr": str(r.get("調教師") or ""),
            })
    runs.sort(key=lambda x: (x["d"], str(x["id"]), str(x["R"])))
    return runs


def main():
    horses = artifacts.load_basic_horses()
    runs = build_runs(horses)

    wins = [x for x in runs if x["p"] == 1]
    stats = {
        "runs": len(runs),
        "horses": len({x["id"] for x in runs}),
        "wins": len(wins),
        "trophy_wins": sum(1 for x in wins if x["g"] in TROPHY_GRADES),
        "prize_total": sum(x["pr"] for x in runs),
        "first_date": min((x["d"] for x in runs), default=""),
        "last_date": max((x["d"] for x in runs), default=""),
    }
    payload = {
        "meta": {
            "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "source": "basic.json + races/*.json",
            "stats": stats,
        },
        "runs": runs,
    }
    out = DATA / "datechart.json"

    # 内容无变化时跳过写入：generated_at 每次运行都不同，若照写会使 --ci 每轮都产生空 diff 提交
    if not artifacts.write_if_changed(out, payload, ("meta", "runs"), "日期图数据预计算"):
        return
    print(f"日期图数据预计算完成: {stats['runs']} 条出走 / {stats['horses']} 匹产驹 / "
          f"一着 {stats['wins']} 场（🏆 {stats['trophy_wins']}）/ 赏金合计 {stats['prize_total']:,} 円 "
          f"（{stats['first_date']} ~ {stats['last_date']}）→ {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
