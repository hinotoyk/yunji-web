#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""竞赛管线共享工具：再导出 core 常量 + 本管线限速口径注入 + 比赛记录约定。

2026-xx（用户决策）：路径/站点/颜色等字面量常量全部收进 core/constants.py，本文件只做
薄再导出；本管线特有的风控口径（DOMAIN_SLEEP / STRIP_BASES）仍由这里持有并以形参注入
中立层 net（net 不含管线概念）。业务隔离：races 不 import basic 的任何业务模块，
共享逻辑统一下沉 core。

设计原则与并发架构见 README「维护与排障」，比赛记录字段契约见 docs/SCHEMA.md。
"""
import functools
import json
import sys
from pathlib import Path

# requests / bs4 惰性重导出（2026-10-01，与 basic/common.py 同口径）：抓取脚本仍以
# common.requests / common.BeautifulSoup 使用（PEP 562 __getattr__ 兜底），import common
# 本身不再触发第三方依赖，离线/CI 场景不被 runner 预装包变化连坐。
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # 直跑脚本时 scripts/ 不在 sys.path
from core import basic_io, constants, manual, net, runtime, text    # noqa: E402

import racelib  # noqa: E402  name_key 用于跨源去重键

__getattr__ = runtime.install_lazy_http()

runtime.install_utf8_stdout()

# ---- 路径 / 颜色 / 站点：单一出处 = core/constants.py（只再导出） ----
ROOT = constants.ROOT
DATA_DIR = constants.DATA_DIR                                  # 全部数据统一放根 data/
RACES_DATA_DIR = constants.RACES_DATA_DIR                      # 每匹逐场成绩文件 data/races/{id}.json
TMP_DIR = constants.tmp_dir("races")                           # 竞赛环节缓存（merge 后删除）
BASIC_JSON = constants.BASIC_JSON                              # 共享数据源
OVERRIDES_JSON = constants.OVERRIDES_JSON                      # 人工维护表（文件名带 manual，脚本永不写入）

COLORS = constants.COLORS
HEADERS = constants.HEADERS
DEFAULT_SLEEP = constants.DEFAULT_SLEEP

NK = constants.NK
NK_HORSE_URL = constants.NK_HORSE_URL                          # 马详情页（编码随响应头）
NK_RESULT_URL = constants.NK_RESULT_URL                        # 成绩页（编码随响应头）
RACE_SP_URL = constants.RACE_SP_URL                            # 中央/海外 比赛结果页（SP 域）
RACE_SP_URL_NAR = constants.RACE_SP_URL_NAR                    # 地方 比赛结果页（SP 域）

# ---- 本管线的网络口径（以形参注进中立层：net 不含管线概念） ----
# ★ 觉得抓得太慢？**改下面这几个秒数就是唯一的提速开关**（数值越大越保守越慢）。
#   这条管线是全流程最耗时的一段：fork 729 匹实测 4866 请求里 2417 个是成绩页，光 db 域等待就占 3.9h。
#   怎么安全地调小：**不要一次砍半**。先挑一个域降一档（如 db 6.0 → 4.0 / race·nar 3.0 → 2.5），
#   跑一轮后看 data/fetch_log.jsonl 里该 host 的 ERR 条数与重试比例，稳定几天再降下一档。
#   反过来的代价：撞 403 不是「慢一次」，而是当天整批数据拿不到（还会连带长退避），默认值宁可保守。
#   netkeiba 对高频抓取敏感；SP 域（race/nar result 页）相对宽松。
DOMAIN_SLEEP = {
    "db.netkeiba.com": 6.0,      # 详情 / 成绩页（风控严，保守）
    "race.netkeiba.com": 3.0,    # 中央/海外 比赛结果页（SP 域；2026-11-13 2.0→3.0：该域曾对机房出口整域回 400）
    "nar.netkeiba.com": 3.0,     # 地方 比赛结果页（SP 域）
}
STRIP_BASES = (NK, "https://race.netkeiba.com", "https://nar.netkeiba.com")

_NET = net.bind(DOMAIN_SLEEP, STRIP_BASES)
domain_of = net.domain_of
sleep_for = _NET["sleep_for"]
jitter = _NET["jitter"]
fetch = _NET["fetch"]
soup_of = _NET["soup_of"]
log_fetch = _NET["log_fetch"]

norm = text.norm

load_basic = basic_io.load_basic
save_basic = basic_io.save_basic
move_after = basic_io.move_after       # 键序归位单一出处（与 merge_basic/order_horse 同一落库序）

tmp_path = functools.partial(basic_io.tmp_path, tmp_dir=TMP_DIR)
write_cache = functools.partial(basic_io.write_cache, tmp_dir=TMP_DIR)
read_cache = functools.partial(basic_io.read_cache, tmp_dir=TMP_DIR)
clean_cache_all = functools.partial(basic_io.clean_cache_all, tmp_dir=TMP_DIR)

# ---------------- 人工维护表 data/manual_overrides.json（契约见 docs/SCHEMA.md） ----------------
load_overrides = manual.load_overrides
apply_overrides = manual.apply_overrides


# ---------------- 人工比赛编辑表 data/races_edits.json（§104 批量表格；契约 = docs/SCHEMA.md §9） ----------------
# {del:[{id,race_id,日付,馬名}], mod:[{id,race_id,日付,馬名,set:{字段:值|null}}], add:[{…全字段记录}]}
# 编辑台（GitHub API）唯一写入者；merge_races 每轮 fetch 合并后、派生前重新套用（del/mod 不落死在文件里）。
RACE_EDITS_JSON = DATA_DIR / "races_edits.json"


def load_race_edits():
    """读比赛记录人工编辑表；缺失/坏 JSON → 空表（结构容错，管线不因人工表坏而断）。"""
    if not RACE_EDITS_JSON.exists():
        return {}
    try:
        d = json.loads(RACE_EDITS_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


# ---------------- 更新停止环（2026-10 用户定稿） ----------------
DONE_RACING = {"乗馬", "繁殖", "種馬", "死亡"}   # 已确认退役去向且不再出赛 → 跳过比赛数据更新


def is_done_racing(h):
    """已确认退役去向（乗馬/繁殖/種馬/死亡）→ 不再出赛，跳过 races/detail 抓取。
    地方競馬 除外（仍会出赛）；去向为空/未确认 → 不跳过（避免漏抓）。"""
    return h.get("抹消_去向種別", "") in DONE_RACING


# ---------------- 比赛记录 ----------------
race_key = racelib.race_key   # 比赛唯一键单源（防御版），common 只再导出


def record_keys(r):
    """比赛记录 → 去重键集合（对称双键）：
    - race:{race_id}（有 race_id 时）
    - horse:{馬名}|{日付}（馬名+日付，跨源一致，一匹马同一天只能跑一场）
    任一键命中即判重；台账记录无 race_id，跨源去重靠 馬名+日付。"""
    keys = set()
    rid = str(r.get("race_id") or "").strip()
    if rid:
        keys.add("race:" + rid)
    name = racelib.name_key(r.get("出走馬名") or "")
    date = str(r.get("日付") or "").strip()
    if name and date:
        keys.add("horse:{}|{}".format(name, date))
    return keys


# ---- 比赛记录字段模板（键顺序 = 落库列序；写 races 文件时统一按此重排，保证新老记录一致） ----
RACE_RECORD_ORDER = [
    "日付", "発走", "出走馬名", "性", "年齢", "開催", "場名", "R", "コース", "レース名",
    "格", "条件", "条件記号", "開放", "交流", "限定", "負磅", "距離", "芝ダ", "馬場", "天候", "斤量", "枠番", "馬番",
    "頭数", "人気", "単勝", "結果", "タイム", "上り", "末脚", "着差", "馬身", "通過", "ペース",
    "馬体重", "増減", "賞金", "本賞金", "騎手", "調教師", "jockey_id", "trainer_id",
    "venue_type", "race_id", "photo", "來源",
]


def order_record(rec):
    """按 RACE_RECORD_ORDER 重排记录字段（模板外的未知键追加在末尾，不丢数据）。"""
    ordered = {k: rec[k] for k in RACE_RECORD_ORDER if k in rec}
    for k, v in rec.items():
        if k not in ordered:
            ordered[k] = v
    return ordered


# ---------------- 速览记录（2026-12-01 用户定稿：SP 只做速览，不做权威源） ----------------
# db 马匹成绩页对当天赛果滞后 2~3 天 → `--day` 先用 SP 结果页把**展示所需字段**落库，
# 记录带 `速览: "sp"`。这类记录：
#   · **只在比赛记录列表展示**（races.html / profile 内嵌表，可被列表筛选维度筛到）；
#   · **不参与任何派生计算**（収得賞金 / 通算成績_逐场 / 主勝鞍 / 时间线 / 日期图 / 统计）——
#     派生侧统一用 `for_calc()` 过滤（core.artifacts.records_of(calc=True) 同口径）。
# db 版本到达后：**整条删除速览记录、换成 db 记录**（DB 拥有全部字段，包括 コース），然后才进计算。
# 与旧「字段级补空」方案的区别（用户 2026-12-01 改判）：不再混合两个来源的字段，
# 也不再有「有值覆盖空值」的例外 —— 全库回到严格「只增不覆盖」，唯一例外是「速览 → 正式」的整条替换。
PREVIEW_KEY = constants.PREVIEW_KEY      # "速览"（单源 = core/constants.py）
PREVIEW_VAL = constants.PREVIEW_VAL      # "sp"
LEGACY_PREVIEW_KEY = "取得元"            # 旧标记（同日方案改名），写 races 文件时自动迁移


def is_preview(r):
    """该条是否为 SP 速览记录（等 db 成绩页版本整条替换）。"""
    r = r or {}
    return (r.get(PREVIEW_KEY) == PREVIEW_VAL
            or (r.get(LEGACY_PREVIEW_KEY) == PREVIEW_VAL and PREVIEW_KEY not in r))


def for_calc(recs):
    """记录列表 → 参与派生计算的记录（剔除速览记录）。派生口径的唯一入口，勿在调用点各写一份。"""
    return [r for r in recs if not is_preview(r)]


# 速览记录恒为空的列（SP 侧拿不到或口径不全）：通過 / ペース / 賞金。
# 结构性原因：地方（NAR）结果表无 通過 列、障害战无 lap 表；賞金 SP 只有本賞金阶梯（缺付加賞）。
# 用途：「速览完整度」日志提示 —— 这几列空着是设计内正常态（db 版本一到就整条替换）。
PREVIEW_EMPTY_FIELDS = ("通過", "ペース", "賞金")


def is_blank(v):
    """空值判定：None / 空串 / 纯空白 / 空容器。
    ⚠ 0 与 0.0 算**有值**——同着的 `着差 0.0`、未入着的 `本賞金 0` 都是真实数据。"""
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    if isinstance(v, (list, dict, tuple)):
        return not v
    return False
