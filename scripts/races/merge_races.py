#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""合并竞赛缓存 → races 文件 + basic.json，合并后删除临时数据（竞赛流水线最后一环）。

输入缓存（key 均为 str(id)）：
  _tmp/detail.json    {id: {登録状態, 性別, ..., 通算成績, 獲得賞金 (中央), 獲得賞金 (地方), 欧字馬名, ...}}
  _tmp/changed.json   {id: {"旧", "新"}}              （报告用）
  _tmp/races.json     {id: [新增 netkeiba 成绩记录]}   （已含 格/条件/調教師/本賞金）
  _tmp/races_full.json{id: [全部记录]}                  （--force：已有记录已回填缺失字段 + 新增，整体替换）
  _tmp/ledger.json    {id: [新增台账海外记录]}
  _tmp/trainers.json  {trainer_id: 调教师正式名}       （台账记录匹配用）
  _tmp/failures.json  {id: 错误信息}

做的事：
  1. 详情字段回填 basic.json：会变化字段（登録状態/性別/馬齢/馬主/調教師/通算成績/獲得賞金 (中央)/獲得賞金 (地方)）
     无条件覆盖；稳定字段只在抓取值非空时覆盖。
  2. 新增成绩/台账记录合并进 data/races/{id}.json（按比赛键去重，已有记录不动）。
     新记录本賞金已由 fetch_races 的 SP 页解析写好，台账记录按映射附调教师 id。
  4b. 人工比赛编辑表 data/races_edits.json（§104 批量表格）：del/mod/add 套用到 races 文件
      （每轮 fetch 合并后重新套用，位置在派生之前）。
  3. 由合并后的完整履历统一计算 収得賞金（中央 compute_shutoku + 地方 Jpn
     compute_shutoku_jpn，纯规则无网络），写 basic.json 新字段（円 → 'xx万円'/'xx億xx万円'，零值保留 0）。
  3b. 派生 性別_当前：取最近一场的 性（只有台账海外记录带），与官方 性別 不同才写入。
     官方 性別 是「登录性别」且保持 netkeiba 镜像不动 —— 无 JRA 登录的海外马去势后
     netkeiba / JBIS 两边都不回写，逐场记录才是当期事实；官方一旦更新，派生字段自动消失。
  3c. 最后套用人工维护表 data/manual_overrides.json（{id:{字段:值}}）：人工值优先于派生值，
     抓取脚本永不写该表（见 common.load_overrides）。
  3d. 派生 通算成績_逐场：由逐场全量记录（含海外台账场）计算 出走/1-3着/着外/未完走/未出走，
     作为全站通算战绩的唯一展示源（口径与 netkeiba 展示值对齐，实测 276 匹仅 id 130 不同）。
     官方 通算成績 字符串保持 netkeiba 镜像、降级为对账用（check_data 拿它比 netkeiba 源行数）。
  4. 回填 races_file（"data/races/{id}.json"，站点根相对，与 pedigree_file 同口径）。
  5. 写 data/races_report.md 报告，删除 _tmp 缓存（--keep 保留调试）。

用法:
    python merge_races.py            # 合并并删除缓存
    python merge_races.py --keep     # 合并但保留缓存（调试）
"""
import argparse
import json
import re
import sys
from datetime import datetime

sys.path.insert(0, __file__.rsplit("\\", 1)[0])
import common  # noqa: E402
import racelib  # noqa: E402
from core import text  # noqa: E402（調教師 格式守卫：防 状态环 NAR ↔ netkeiba 乒乓）

# 会变化字段：无条件覆盖；稳定字段：抓取值非空才覆盖（与 fetch_detail 定义一致）
VOLATILE_FIELDS = ["登録状態", "性別", "馬齢", "馬主", "調教師", "通算成績", "獲得賞金 (中央)", "獲得賞金 (地方)"]
STABLE_FIELDS = ["毛色", "生年月日", "産地", "生産牧場", "欧字馬名", "セリ取引価格"]

RACES_FILE_PREFIX = "data/races/{id}.json"   # basic.json 里 races_file 的引用口径（站点根相对）

# 速览记录（`--day` 先用 SP 结果页当天落值，见 scripts/races/sp_result.py）。
# db 马匹成绩页滞后 2~3 天，SP 页当天就有结果 → 先用 SP 落一条**速览记录**（`速览: "sp"`），
# 它只服务比赛记录列表（展示 + 列表筛选），**不进任何派生计算**（本文件里的 収得賞金 / 通算成績_逐场 /
# 主勝鞍 / 性別_当前 全部用 common.for_calc 过滤；时间线/日期图/统计各自用 artifacts.records_of(calc=True)）。
# db 版本到达后：**整条删除速览记录、换成 db 记录**（DB 拥有全部字段），此后该条回到严格「只增不覆盖」。
# 标记定义单源 = core/constants.py（races/common.py 再导出）。
PREVIEW_KEY = common.PREVIEW_KEY
PREVIEW_VAL = common.PREVIEW_VAL


def drop_preview(recs, keys):
    """删除 recs 里与 keys 同双键的速览记录（db 版本到了 → 让位）。
    返回 (新列表, 删除条数)。速览与正式**不做字段级混合**：db 拥有全部字段，混合只会两套口径打架。"""
    out, n = [], 0
    for x in recs:
        if common.is_preview(x) and (common.record_keys(x) & keys):
            n += 1
            continue
        out.append(x)
    return out, n


def fmt_man(man):
    """万円金额 → 展示串：'400万円'；≥1億(10000万) → '1億1615.8万円'；0/空 → 0（数字）。"""
    if man in (None, ""):
        return 0
    try:
        v = float(str(man).replace(",", ""))
    except (ValueError, TypeError):
        return man
    if v == 0:
        return 0
    if v >= 10000:
        yi = int(v // 10000)
        rest = v - yi * 10000
        if abs(rest) < 1e-9:
            return f"{yi}億円"
        rest = int(rest) if abs(rest - round(rest)) < 1e-9 else round(rest, 1)
        return f"{yi}億{rest}万円"
    iv = int(v) if abs(v - round(v)) < 1e-9 else v
    return f"{iv}万円"


def fmt_yen(yen):
    """円金额 → 万円格式串：4000000円 → '400万円'；0 → 0（数字）。"""
    if not yen:
        return 0
    return fmt_man(yen / 10000)


def current_sex(recs):
    """逐场记录里「最近一场的 性」→ 牡/牝/セ；无则 ""。
    性 字段只有台账海外记录带（netkeiba 成绩页无此列），セン 归一为 セ。"""
    dated = [r for r in recs if r.get("性") and r.get("日付")]
    if not dated:
        return ""
    v = str(max(dated, key=lambda r: str(r.get("日付")))["性"]).strip()
    return "セ" if v.startswith("セ") else v


DNF_RES = ("中止", "失格")        # 未完走：计出走、不算完赛
EXC_RES = ("取消", "除外")        # 未出走：不计出走


def career_from_recs(recs):
    """逐场全量记录（含海外台账行）→ 通算成绩。

    口径与 netkeiba 详情页展示值对齐（实测全库 276 匹逐场推导 == 官方字符串）：
      出走 = 全部记录 − 未出走(取消/除外)；中止/失格 计入出走并单列未完走；
      着外 = 出走 − 1着 − 2着 − 3着（含未完走，故 1+2+3+着外 == 出走）。
    取代「前端正则解析 netkeiba 通算成績 字符串」——那份只覆盖 netkeiba 收录的比赛，
    海外台账补录的场次不进该口径，会导致有战绩的马显示「未出赛」（案例 id 130）。"""
    starts = exc = dnf = w = p2 = p3 = 0
    for r in recs:
        res = r.get("結果")
        if res in ("", None):
            continue              # 结果未出/未填：记录保留并展示，但不进通算计数（2026-10 決定）
        if res in EXC_RES:
            exc += 1
            continue
        starts += 1
        if res in DNF_RES:
            dnf += 1
        elif res == 1:
            w += 1
        elif res == 2:
            p2 += 1
        elif res == 3:
            p3 += 1
    return {"出走": starts, "1着": w, "2着": p2, "3着": p3,
            "着外": starts - w - p2 - p3, "未完走": dnf, "未出走": exc}


# ---- 主勝鞍（2026-10-21 用户定稿的展示精选规则）----
# 层级数字越小越优先：重赏 GI > JpnI > GII > JpnII > GIII > JpnIII ＞ OP/L ＞ 班赛 3勝 > 2勝 > 1勝 ＞ 新馬/未勝利。
# 只在「命中的最高一级」里取：有任一级别重赏 → 只取重赏（最多 4 条，同级按日期近者优先）；无重赏有 OP/L → 只取 OP/L
# （同样最多 4 条）；无 OP/L → 只取最高班赛 1 条；只剩新馬/未勝利 → 取最近 1 条。格 为空（地方竞马/海外台账行）
# 不带级别信息 → 不进榜（SCHEMA §1「主勝鞍」有注明；将来要给地方/海外胜场兜底需先补 格）。
MAJOR_TIER = {
    "GI": 1, "JGI": 1,          # JGI = 障害 G1，与 GI 同层
    "JpnI": 2,
    "GII": 3, "JGII": 3,
    "JpnII": 4,
    "GIII": 5, "JGIII": 5,
    "JpnIII": 6,
    "L": 7, "OP": 8,            # 非重赏特别赛：L（リステッド）高于 OP
    "3勝クラス": 9, "2勝クラス": 10, "1勝クラス": 11,
    "新馬": 12, "未勝利": 13,
}
MAJOR_MAX = 4                   # 重赏 / OP·L 最多展示条数（同级按日期近者优先）


def _major_item(r):
    """逐场记录 → 主勝鞍条目（只留展示必需键，落库体积可控）。"""
    return {"日付": r.get("日付", ""), "レース名": r.get("レース名", ""),
            "格": r.get("格", ""), "場名": r.get("場名", "")}


def major_wins(recs):
    """逐场记录 → 主勝鞍（展示精选）。规则见上方注释与 SCHEMA §1。"""
    wins = []
    for r in recs:
        if r.get("結果") != 1 or not r.get("日付"):
            continue                          # 只认已出结果且带日期的胜场
        tier = MAJOR_TIER.get(str(r.get("格") or ""))
        if tier is not None:
            wins.append((tier, str(r["日付"]), r))
    if not wins:
        return []
    graded = [w for w in wins if w[0] <= 6]
    if graded:
        pool, limit = graded, MAJOR_MAX
    elif any(w[0] in (7, 8) for w in wins):
        pool, limit = [w for w in wins if w[0] in (7, 8)], MAJOR_MAX
    else:
        cls = [w for w in wins if w[0] <= 11]  # 班赛（此分支必无重赏 / OP·L）
        if cls:
            top = min(w[0] for w in cls)
            pool, limit = [w for w in cls if w[0] == top], 1
        else:
            pool, limit = wins, 1              # 只剩新馬 / 未勝利
    pool.sort(key=lambda w: w[1], reverse=True)   # 先日期近者优先
    pool.sort(key=lambda w: w[0])                 # 再按层级升序（稳定排序保留层内日期序）
    return [_major_item(r) for _, _, r in pool[:limit]]



def move_after(h, field, anchor):
    """键序归位：单一出处 = core/basic_io.move_after（此处仅为文件内既有调用点的薄别名）。"""
    return common.move_after(h, field, anchor)


def load_races_file(id_s):
    p = common.RACES_DATA_DIR / f"{id_s}.json"
    if not p.exists():
        return []
    return json.loads(p.read_text(encoding="utf-8"))


def save_races_file(id_s, recs):
    common.RACES_DATA_DIR.mkdir(parents=True, exist_ok=True)
    # 结果字段统一归一（历史单字 DNF 中/取/除/失 → 全称 中止/取消/除外/失格）
    for i, r in enumerate(recs):
        # 速览标记迁移（2026-12-01 方案改名 取得元 → 速览）：这里唯一写 races 文件 → 顺手一次过
        if common.LEGACY_PREVIEW_KEY in r:
            legacy = r.pop(common.LEGACY_PREVIEW_KEY)
            if legacy == PREVIEW_VAL and PREVIEW_KEY not in r:
                r[PREVIEW_KEY] = legacy
        r["結果"] = racelib.normalize_result(r.get("結果", ""))
        r["格"] = racelib.normalize_grade(r.get("格", ""))            # 格 落库归一（台账手填 JG2 / 历史记录自愈）
        r["芝ダ"] = racelib.normalize_surface(r.get("芝ダ", ""))      # 芝ダ 落库归一（障害→障，与前端/统计同口径）
        recs[i] = common.order_record(r)      # 固定字段模板顺序（模板外未知键兜底追加，不丢数据）
    recs.sort(key=lambda r: r.get("日付", ""), reverse=True)
    (common.RACES_DATA_DIR / f"{id_s}.json").write_text(
        json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")


# ---- 4b) 比赛记录人工编辑表（data/races_edits.json，§104 批量表格；契约 = docs/SCHEMA.md §9）----
# del/mod 匹配键 = record_keys 对称双键（race:{race_id} / horse:{馬名}|{日付}）；del/mod 命中组内全部
# 记录（台账同日多场同组）；mod set 值 null = 删键；add 按双键去重（与已有/本表 add 重复即跳过）。
# 每轮 fetch 合并后重新套用（编辑表是持久事实源，重抓回来的被删/被改行会被再删/再改）。


def entry_match_keys(t):
    """del/mod 条目 → 匹配键（键名归一，2026-10-26 双仓同改）：条目形状 {id,race_id,日付,馬名}
    的 馬名 是人读标识，记录字段名是 出走馬名——台账行（race_id 空）没有 race 键，必须靠
    马级键 出走馬名+日付 命中（SCHEMA §9），故归一后再算 record_keys；条目自带 出走馬名 优先。
    纯函数：复制后再改，不污染调用方条目。"""
    t = dict(t)
    if not t.get("出走馬名") and t.get("馬名"):
        t["出走馬名"] = t["馬名"]
    return common.record_keys(t)


def apply_race_edits(recs, ed):
    """单马编辑表套用（纯函数不落盘）：ed = {"del": [...], "mod": [...], "add": [...]}（该马条目）。
    返回 (新 recs, 统计 {"del": n, "mod": n, "add": n})。"""
    del_sets, mod_pairs = [], []
    for t in ed.get("del") or []:
        if isinstance(t, dict):
            ks = entry_match_keys(t)
            if ks:
                del_sets.append(ks)
    for t in ed.get("mod") or []:
        if isinstance(t, dict) and isinstance(t.get("set"), dict):
            ks = entry_match_keys(t)
            if ks:
                mod_pairs.append((ks, t["set"]))
    out, del_n, mod_n = [], 0, 0
    for r in recs:
        rk = common.record_keys(r)
        if any(ks & rk for ks in del_sets):
            del_n += 1
            continue
        hit = False
        for ks, setmap in mod_pairs:
            if ks & rk:
                for k, v in setmap.items():
                    if v is None:
                        r.pop(k, None)
                    else:
                        r[k] = v
                hit = True
        if hit:
            mod_n += 1
        out.append(r)
    exist = set()
    for r in out:
        exist |= common.record_keys(r)
    add_n = 0
    for r in ed.get("add") or []:
        if not isinstance(r, dict):
            continue
        r = dict(r)
        r.pop("id", None)                      # id 只是路由键，不进记录
        if common.record_keys(r) & exist:
            continue
        r.setdefault("來源", "人工")
        r.setdefault("本賞金", 0)
        out.append(r)
        exist |= common.record_keys(r)
        add_n += 1
    return out, {"del": del_n, "mod": mod_n, "add": add_n}


def main():
    ap = argparse.ArgumentParser(description="合并竞赛缓存 → races 文件 + basic.json")
    ap.add_argument("--keep", action="store_true", help="合并后保留缓存（默认删除）")
    args = ap.parse_args()

    data = common.load_basic()
    horses = data["horses"]
    by_id = {str(h["id"]): h for h in horses}

    detail = common.read_cache("detail") or {}
    changed = common.read_cache("changed") or {}
    races = common.read_cache("races") or {}
    races_full = common.read_cache("races_full") or {}   # force：id -> 全部记录（已有回填后+新增）
    ledger = common.read_cache("ledger") or {}
    failures = common.read_cache("failures") or {}
    trainers = common.read_cache("trainers") or {}   # {trainer_id: 正式名}（fetch_races 建）

    n_detail = n_changed = n_new = n_led = n_prize = n_full = n_replaced = n_preview = 0
    shutoku_missing = []          # (id, 日付, レース名, 結果) 収得缺本賞金

    # 1) 详情回填 basic.json
    for id_s, d in detail.items():
        h = by_id.get(id_s)
        if not h:
            continue
        for k in VOLATILE_FIELDS:
            v = d.get(k, "")
            if k == "登録状態":
                cur = h.get(k, "")
                # netkeiba 对已移籍地方的马不写状态词（空）、对移籍事实长期残留「現役」——
                # 两者都不覆盖已有非空值：抹消状态由 scripts/status 任务 / 人工表维护（2026-10）
                if not v or (v == "現役" and cur and cur != "現役"):
                    v = cur
            if k == "調教師":
                # 防格式乒乓（2026-10 用户定稿）：同训马师（仅 全半角括号/所属/空格 差异）不写，
                # 保留现值；现值空或真换人 → 规范化写入。三写者统一走 text.trainer_guard。
                g = text.trainer_guard(h.get(k, ""), v)
                if g is None:
                    continue        # 同一人 → 不写（保留现值）
                v = g
            h[k] = v
        for k in STABLE_FIELDS:
            if d.get(k):
                h[k] = d[k]
        n_detail += 1
    n_changed = len(changed)

    # 2)+3) 新增成绩记录 → races 文件（按比赛键去重，已有不动）
    #        force 全量回填（races_full）：已有记录缺失字段已回填并合并新记录 → 整体替换
    # 2a) force 整体替换先做，后续 台账/新增 追加逻辑仍按文件内容去重，幂等
    for id_s, full_recs in races_full.items():
        save_races_file(id_s, full_recs)
        n_full += 1

    # 2b) 新增成绩记录 → races 文件（追加去重；force 时记录已含在整体替换里，只计数）
    #        本賞金已由 fetch_races 的 SP 页解析写好（重赏 1/2着）；无则保持 0
    for id_s, new_recs in races.items():
        if id_s in races_full:
            n_new += len(new_recs)      # 已整体替换（新记录已在文件中），只计数
            continue
        recs = load_races_file(id_s)
        # 判重只看**正式记录**：速览记录（`速览: "sp"`）本来就要被 db 版本替换，
        # 若让它参与「键已存在 → 跳过」，db 版本永远进不来（记录会一直挂着速览标记、永不进统计）。
        exist_keys = set()
        for r in recs:
            if not common.is_preview(r):
                exist_keys |= common.record_keys(r)
        added = 0
        for r in new_recs:
            keys = common.record_keys(r)
            if keys & exist_keys:
                continue                      # 正式记录已存在 → 只增不覆盖（唯一例外见下）
            # 同双键的速览记录 → **整条删除**，让位给 db 记录（DB 拥有全部字段，含 コース）
            if any(common.is_preview(x) and (common.record_keys(x) & keys) for x in recs):
                recs, n_drop = drop_preview(recs, keys)
                n_replaced += n_drop
            r.setdefault("本賞金", 0)
            recs.append(r)
            exist_keys |= keys
            added += 1
        n_new += added
        # 目标马总是保存：触发 结果字段归一（历史单字 DNF → 全称）与日付排序（幂等）
        save_races_file(id_s, recs)

    # 4) 台账海外记录 → races 文件（同样去重，双键）
    #    调教师：台账 管理調教師 值 与 调教师映射 比对，一致则附 trainer_id（不一致直接用台账值）
    name_to_tid = {n: tid for tid, n in trainers.items() if n}
    for id_s, new_led in ledger.items():
        recs = load_races_file(id_s)
        exist_keys = set()
        for r in recs:
            exist_keys |= common.record_keys(r)
        added = 0
        for r in new_led:
            if common.record_keys(r) & exist_keys:
                continue
            tid = name_to_tid.get((r.get("調教師") or "").strip())
            if tid:
                r["trainer_id"] = tid
            recs.append(r)
            exist_keys |= common.record_keys(r)
            added += 1
        n_led += added
        if added:
            save_races_file(id_s, recs)

    # 4b) 比赛记录人工编辑表（data/races_edits.json，§104）：del/mod/add 套用后重写文件。
    #     位置在派生之前 → 収得/通算成績_逐场/主勝鞍/性別_当前 全部按编辑后履历计算。
    edits = common.load_race_edits()
    edit_hits = []                     # (馬名, {"del":n,"mod":n,"add":n})
    if edits:
        by_edit = {}
        for op in ("del", "mod", "add"):
            for t in edits.get(op) or []:
                if not isinstance(t, dict):
                    continue
                id_s = str(t.get("id", ""))
                if id_s in by_id:
                    by_edit.setdefault(id_s, {"del": [], "mod": [], "add": []})[op].append(t)
        for id_s, ed in by_edit.items():
            recs = load_races_file(id_s)
            recs, st = apply_race_edits(recs, ed)
            if st["del"] or st["mod"] or st["add"]:
                save_races_file(id_s, recs)
                edit_hits.append((by_id[id_s].get("馬名", id_s), st))

    # 4c) 速览标记迁移（旧键 取得元 → 速览，2026-12-01 方案改名）：只重写「确实含旧键」的文件，
    #     常态零写入。放这里是为了让老库/老缓存自愈，不依赖某次抓取刚好命中这些马。
    n_migrated = 0
    for p in sorted(common.RACES_DATA_DIR.glob("*.json")):
        try:
            recs = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(recs, list) and any(common.LEGACY_PREVIEW_KEY in r for r in recs if isinstance(r, dict)):
            save_races_file(p.stem, recs)
            n_migrated += 1

    # 5) 収得賞金：由合并后的完整履历统一计算（纯规则）
    # 5b) 性別_当前（派生）：官方 性別 是「登录性别」——无 JRA 登录的海外马去势后
    #     netkeiba / JBIS 两边都长期停在去势前的值，逐场记录的 性 才是当期事实。
    #     只在「最近一场的 性 ≠ 官方 性別」时另存派生字段；官方 性別 保持 netkeiba 镜像不动，
    #     哪天官方自己更新了，派生值与之相等即自动消失，不会留脏字段。
    overrides = common.load_overrides()
    sex_diff = []               # (馬名, 官方 性別, 逐场 性)
    career_diff = []            # (馬名, 官方 通算成績, 逐场推导) —— 两口径不一致即 netkeiba 未收录的场次
    manual_hits = []            # (馬名, [被套字段])
    n_major = 0                 # 主勝鞍 非空匹数（报告用）
    for h in horses:
        id_s = str(h["id"])
        h.setdefault("主勝鞍", [])           # 无 races 文件的马也保持契约键（空数组 = 无胜鞍）
        p = common.RACES_DATA_DIR / f"{id_s}.json"
        if not p.exists():
            continue
        recs = json.loads(p.read_text(encoding="utf-8"))
        # 派生口径：**剔除速览记录**（SP 当天先落的展示副本）。速览记录只在比赛记录列表里出现，
        # 一旦进了 収得/通算/主勝鞍 就是「同一场比赛算两次」，而且 db 版本一到还会再算一次
        # → 派生量与派生顺序都会抖。用户 2026-12-01 定稿：速览不触发任何计算。
        calc_recs = common.for_calc(recs)
        n_preview += len(recs) - len(calc_recs)
        flat = racelib.compute_shutoku(calc_recs, birth_year=h.get("生年"))
        jpn = racelib.compute_shutoku_jpn(calc_recs)
        h["収得賞金"] = {"平地": fmt_yen(flat["平地"]),
                        "障害": fmt_yen(flat["障害"]),
                        "Jpn": fmt_yen(jpn["Jpn"])}
        for it in flat["缺失"]:
            shutoku_missing.append((h.get("馬名"), *it))
        for it in jpn["缺失"]:
            shutoku_missing.append((h.get("馬名"), *it))
        h["races_file"] = RACES_FILE_PREFIX.format(id=id_s)
        cur = current_sex(calc_recs)
        if cur and cur != h.get("性別"):
            h["性別_当前"] = cur
            sex_diff.append((h.get("馬名"), h.get("性別") or "—", cur))
        else:
            h.pop("性別_当前", None)
        # 5d) 通算成績_逐场：全站通算战绩的唯一展示源（含海外台账场）。
        #     官方 通算成績 字符串保持 netkeiba 镜像、降级为对账用（check_data 拿它比 netkeiba 源行数）。
        car = career_from_recs(calc_recs)
        h["通算成績_逐场"] = car
        # 5e) 主勝鞍：展示精选（重赏 > OP/L > 最高班赛 > 新馬/未勝利，规则见函数注释）
        h["主勝鞍"] = major_wins(calc_recs)
        if h["主勝鞍"]:
            n_major += 1
        m = re.search(r"(\d+)戦", h.get("通算成績") or "")
        if m and int(m.group(1)) != car["出走"]:
            career_diff.append((h.get("馬名"), h.get("通算成績"), car))
        n_prize += 1

    # 5c) 人工维护表（data/manual_overrides.json）：在全部派生之后套用，人工值优先
    for h in horses:
        hit = common.apply_overrides(h, overrides)
        if hit:
            manual_hits.append((h.get("馬名"), hit))
        move_after(h, "性別_当前", "性別")   # 派生/人工两条写入路径都归位到 性別 下面
        move_after(h, "通算成績_逐场", "通算成績")
        move_after(h, "主勝鞍", "通算成績_逐场")

    common.save_basic(data)

    # 6) 报告
    lines = [
        "# 竞赛更新报告",
        "",
        f"- 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 详情更新: {n_detail} 匹 · 通算成績变化: {n_changed} 匹",
        f"- 新增成绩记录: {n_new} 条 · 台账海外新增: {n_led} 条 · force 全量回填: {n_full} 匹",
        f"- 速览记录（速览=sp）：db 版本已替换 {n_replaced} 条 · 仍在库 {n_preview} 条（只展示、不进统计）"
        + (f" · 旧标记迁移 {n_migrated} 个文件" if n_migrated else ""),
        f"- 収得賞金计算: {n_prize} 匹 · 収得缺本賞金: {len(shutoku_missing)} 场",
        f"- 性別_当前 派生（官方登录 ≠ 逐场）: {len(sex_diff)} 匹 · 人工维护覆盖: {len(manual_hits)} 匹",
        f"- 比赛人工编辑表: {len(edit_hits)} 匹（增 {sum(s['add'] for _, s in edit_hits)} · 改 {sum(s['mod'] for _, s in edit_hits)} · 删 {sum(s['del'] for _, s in edit_hits)}）",
        f"- 通算成績 逐场推导 ≠ netkeiba 展示值: {len(career_diff)} 匹",
        f"- 主勝鞍 非空: {n_major} 匹（派生精选，规则见 SCHEMA §1）",
        f"- 抓取失败: {len(failures)} 匹",
    ]
    if career_diff:
        lines += ["", "## 通算成績 逐场推导 ≠ netkeiba 展示值（差值 = netkeiba 未收录的场次，多为海外台账）", "",
                  "| 馬名 | netkeiba 展示 | 逐场推导 |", "|---|---|---|"]
        for name, official, car in career_diff:
            lines.append(f"| {name} | {official or '—'} | {car['出走']}戦{car['1着']}勝 "
                         f"[ {car['1着']}-{car['2着']}-{car['3着']}-{car['着外']} ] |")
    if sex_diff:
        lines += ["", "## 性別_当前 派生（官方为登录性别，逐场记录为当期性别）", "",
                  "| 馬名 | 官方登录 | 逐场当前 |", "|---|---|---|"]
        for name, official, cur in sex_diff:
            lines.append(f"| {name} | {official} | {cur} |")
    if manual_hits:
        lines += ["", "## 人工维护覆盖（data/manual_overrides.json，优先级最高）", ""]
        for name, hit in manual_hits:
            lines.append(f"- {name}: {', '.join(hit)}")
    if edit_hits:
        lines += ["", "## 比赛人工编辑（data/races_edits.json，§104 批量表格）", ""]
        for name, st in edit_hits:
            parts = [f"{k} {st[k]}" for k in ("add", "mod", "del") if st.get(k)]
            lines.append(f"- {name}: {' · '.join(parts)}")
    if shutoku_missing:
        lines += ["", "## 収得缺本賞金（重赏 1/2着，按 0 暂计）", "", "| 馬名 | 日付 | レース名 | 結果 |", "|---|---|---|---|"]
        for name, d, rn, res in shutoku_missing:
            lines.append(f"| {name} | {d} | {rn} | {res} |")
    if failures:
        lines += ["", "## 抓取失败", ""]
        for id_s, err in failures.items():
            h = by_id.get(id_s, {})
            lines.append(f"- {h.get('馬名', id_s)}: {err}")
    lines += ["", f"- 缓存: {'保留(--keep)' if args.keep else '已删除'}", ""]
    report = common.DATA_DIR / "races_report.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print(f"✔ 已合并写回 basic.json：")
    print(f"   - 详情更新 {n_detail} 匹 · 通算成績变化 {n_changed} 匹")
    print(f"   - 新增成绩 {n_new} 条 · 台账海外 {n_led} 条 · force 全量回填 {n_full} 匹 · 収得计算 {n_prize} 匹")
    print(f"   - 速览记录：db 版本替换 {n_replaced} 条 · 仍在库 {n_preview} 条（只展示，不进统计/时间线/日期图）")
    print(f"   - 収得缺本賞金 {len(shutoku_missing)} 场 · 抓取失败 {len(failures)} 匹")
    print(f"   - 性別_当前 派生 {len(sex_diff)} 匹 · 人工维护覆盖 {len(manual_hits)} 匹")
    print(f"   - 通算成績 逐场推导 ≠ netkeiba 展示值 {len(career_diff)} 匹")
    print(f"   - 主勝鞍 非空 {n_major} 匹")
    print(f"✔ 已写 {report.name}")

    if not args.keep:
        common.clean_cache_all()
        print("✔ 已删除 _tmp 缓存")


if __name__ == "__main__":
    main()
