#!/usr/bin/env node
// 构建期派生：data/basic.json + data/races/*.json → dist/data/entries-lastrun.json
// 用途：宿主（本站 entries 页）经 racing-calendar embed 的 host.last 钩子注入「前走」列
//   —— 比赛名 / 着顺 / 人气 / netkeiba 结果页链接，全部来自本站自己的逐场记录
//      （RC 自带的 recent-pop.json 需要另抓 JBIS 马页，兄弟站场景下不必再依赖它）。
// 契约：{ _meta:{schema,generated,dim}, horses:{ "<jbis_id>": [ [d,v,r,n,s,p,u,t,m] ... ] } }
//   每匹最多 KEEP 走（新→旧），数组元素为定长元组以免键名撑体积：
//     d 日付 "YYYY-MM-DD" · v 場名 · r R(int) · n レース名 · s 結果(int|中止/取消/除外/失格)
//     p 人気(int|"") · u netkeiba 结果页 URL · t タイム · m 着差
// 产物只进 dist（源 data/ 不落盘，与 races-bundle 同款「构建期派生」语义）。
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "../..");
const DATA = path.join(ROOT, "data");
const OUT = path.join(ROOT, "dist", "data", "entries-lastrun.json");
const KEEP = 3;

const NK = "https://race.netkeiba.com/race/result.html?race_id=";
const NK_NAR = "https://nar.netkeiba.com/race/result.html?race_id=";

const basic = JSON.parse(fs.readFileSync(path.join(DATA, "basic.json"), "utf8"));
const horses = basic.horses || [];

const out = {};
let runs = 0;
for (const h of horses) {
  const jbis = String(h.jbis_id || "").trim();
  if (!jbis) continue;
  const p = path.join(DATA, "races", `${h.id}.json`);
  if (!fs.existsSync(p)) continue;
  let recs;
  try {
    recs = JSON.parse(fs.readFileSync(p, "utf8"));
  } catch (e) {
    continue;
  }
  if (!Array.isArray(recs) || !recs.length) continue;
  const sorted = recs
    .filter((r) => r && r["日付"])
    .sort((a, b) => String(b["日付"]).localeCompare(String(a["日付"])))
    .slice(0, KEEP);
  const arr = sorted.map((r) => {
    const rid = String(r.race_id || "");
    const base = (r.venue_type === "地方") ? NK_NAR : NK;
    return [
      r["日付"],
      r["場名"] || "",
      Number(r["R"]) || 0,
      r["レース名"] || "",
      r["結果"] === undefined ? "" : r["結果"],
      r["人気"] === "" || r["人気"] == null ? "" : Number(r["人気"]),
      rid ? base + rid : "",
      r["タイム"] || "",
      r["着差"] || "",
    ];
  });
  out[jbis] = arr;
  runs += arr.length;
}

fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify({
  _meta: {
    schema: "yj.entries-lastrun/v1",
    generated: new Date().toISOString().slice(0, 19) + "Z",
    dim: ["日付", "場名", "R", "レース名", "結果", "人気", "url", "タイム", "着差"],
    keep: KEEP,
  },
  horses: out,
}));

const kb = Math.round(fs.statSync(OUT).size / 1024);
console.log(`[entries-lastrun] ${Object.keys(out).length} 匹 · ${runs} 走 · ${kb}KB → ${path.relative(ROOT, OUT)}`);
