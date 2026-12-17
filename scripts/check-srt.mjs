/**
 * 字幕 SRT 体检（一行一条、不重叠、时长合理、可读宽度）
 *
 * 用法：
 *   node scripts/check-srt.mjs <file.srt> [--max-chars 22] [--min-dur 0.5]
 *
 * 退出码：0 = 全部通过（允许提示），1 = 有阻断项（多行 / 重叠 / 超宽 / 过短）
 * 指标与 EP.01 验收一致：multi-line cues 必须 0；max chars ≤ 22；overlap 0；min dur ≥ 0.5s
 */
import { readFileSync } from "node:fs";

const file = process.argv[2];
if (!file) {
  console.error("用法: node check-srt.mjs <file.srt> [--max-chars 22] [--min-dur 0.5]");
  process.exit(2);
}
const arg = (name, def) => {
  const i = process.argv.indexOf(name);
  return i > -1 && process.argv[i + 1] ? Number(process.argv[i + 1]) : def;
};
const MAX_CHARS = arg("--max-chars", 22);
const MIN_DUR = arg("--min-dur", 0.5);

const raw = readFileSync(file, "utf8").replace(/^\ufeff/, "").replace(/\r/g, "");
const blocks = raw.trim().split(/\n\n+/);
const toSec = (s) => {
  const m = s.match(/(\d+):(\d+):(\d+),(\d+)/);
  return +m[1] * 3600 + +m[2] * 60 + +m[3] + +m[4] / 1000;
};

let prevEnd = -1;
let prevIdx = "";
const multi = [];
const tooLong = [];
const short = [];
const overlaps = [];
let maxLen = 0;
let minDur = Infinity;
let minDurCue = "";

for (const b of blocks) {
  const ls = b.split("\n");
  if (ls.length < 3) {
    console.error(`! 解析失败的块：${b.slice(0, 40)}`);
    process.exit(1);
  }
  const idx = ls[0].trim();
  const m = ls[1].match(/^(\S+) --> (\S+)\s*$/);
  if (!m) {
    console.error(`! 时间轴行格式不对（cue ${idx}）：${ls[1]}`);
    process.exit(1);
  }
  const s = toSec(m[1]);
  const e = toSec(m[2]);
  const text = ls.slice(2).join("\n");
  const d = e - s;
  const len = [...text.replace(/\n/g, "")].length;
  if (text.includes("\n")) multi.push(`cue ${idx}: ${text.replace(/\n/g, " / ").slice(0, 40)}`);
  if (len > maxLen) maxLen = len;
  if (len > MAX_CHARS) tooLong.push(`cue ${idx}: ${len} 字  ${text.slice(0, 44)}`);
  if (d < minDur) {
    minDur = d;
    minDurCue = `cue ${idx}: ${d.toFixed(2)}s  ${text.slice(0, 40)}`;
  }
  if (d < MIN_DUR) short.push(`cue ${idx}: ${d.toFixed(2)}s  ${text.slice(0, 40)}`);
  if (s < prevEnd - 0.011) overlaps.push(`cue ${idx} starts ${s.toFixed(2)} < prev(${prevIdx}) end ${prevEnd.toFixed(2)}`);
  prevEnd = e;
  prevIdx = idx;
}

const pass = multi.length === 0 && overlaps.length === 0 && tooLong.length === 0 && short.length === 0;
console.log(`file: ${file}`);
console.log(`cues: ${blocks.length} | max chars: ${maxLen} | min dur: ${Number.isFinite(minDur) ? minDur.toFixed(2) : "-"}s（${minDurCue}）`);
console.log(`multi-line: ${multi.length} | overlap: ${overlaps.length} | >${MAX_CHARS} chars: ${tooLong.length} | <${MIN_DUR}s: ${short.length}`);
for (const [name, arr] of [["multi", multi], ["overlap", overlaps], ["toolong", tooLong], ["short", short]]) {
  for (const x of arr.slice(0, 12)) console.log(`  [${name}] ${x}`);
  if (arr.length > 12) console.log(`  [${name}] … 还有 ${arr.length - 12} 条`);
}
console.log(pass ? "✓ PASS" : "✗ FAIL（按上面 [multi]/[overlap]/[toolong]/[short] 修 subtitle.py 的分行/插值参数）");
process.exit(pass ? 0 : 1);
