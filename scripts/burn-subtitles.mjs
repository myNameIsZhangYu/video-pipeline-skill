#!/usr/bin/env node
/**
 * 烧字幕：用带 libass(`subtitles`) 的 ffmpeg 把 SRT 烧进视频，视频重编码、音频默认原样拷贝。
 * 只依赖 Node.js 内置模块 + 一个系统 ffmpeg。可在任意项目里用。
 *
 * 用法：
 *   node burn-subtitles.mjs --video rough.mp4 --srt 成片-影片时间.srt --out final.mp4
 *   node burn-subtitles.mjs --video a.mp4 --srt a.srt            # 默认输出 a-subbed.mp4
 *   node burn-subtitles.mjs ... --dry                            # 只打印 ffmpeg 命令
 *   node burn-subtitles.mjs --help
 *
 * 常用选项：
 *   --ffmpeg <path>   ffmpeg 路径（默认取环境变量 FFMPEG，再退回 PATH 里的 ffmpeg）
 *   --crf 18 --preset medium            视频 x264 质量
 *   --font "Microsoft YaHei" --font-size 11.5 --outline 1.4 --shadow 0.5
 *   --margin-v 8 --margin-lr 100        字幕边距（libass 对 SRT 的缩放见下）
 *   --loudnorm                           音频 -14 LUFS（会改为重编码 aac；默认 -c:a copy）
 *
 * 字体/边距为什么是 11.5 / 8 / 100：
 *   ffmpeg 的 subtitles 滤镜里 libass 对 SRT 默认 PlayResY=288，1080 高缩放 3.75 倍：
 *   FontSize 11.5≈43px、MarginV 8≈30px、MarginL/R 100≈375px → 一行最多约 22 字（≈950px）。
 *   1080p 画面底部约 985–1065px 是字幕区；画面底角文字请短于 ~12 字或放进内容流。
 */
import path from "node:path";
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";

const HELP = `烧字幕（系统 ffmpeg + libass subtitles 滤镜）

  node burn-subtitles.mjs --video <file.mp4> --srt <file.srt> [--out <file.mp4>]
       [--ffmpeg <bin>] [--crf 18] [--preset medium]
       [--font "Microsoft YaHei"] [--font-size 11.5] [--outline 1.4] [--shadow 0.5]
       [--margin-v 8] [--margin-lr 100] [--loudnorm] [--dry]

要求：ffmpeg 需带 libass（检查：ffmpeg -filters | grep subtitles）。
默认：视频 h264/crf18/yuv420p/faststart；音频 -c:a copy；输出 <video>-subbed.mp4。`;

function parseArgs(argv) {
  const out = {};
  const flags = new Set(["--dry", "--help", "--loudnorm"]);
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith("--")) continue;
    const key = a.replace(/^--/, "");
    if (flags.has(a)) {
      out[key] = true;
    } else {
      const v = argv[i + 1];
      if (v === undefined || v.startsWith("--")) throw new Error(`参数 ${a} 缺少值`);
      out[key] = v;
      i++;
    }
  }
  return out;
}

let args;
try {
  args = parseArgs(process.argv.slice(2));
} catch (e) {
  console.error(e.message);
  process.exit(2);
}
if (args.help) {
  console.log(HELP);
  process.exit(0);
}
if (!args.video || !args.srt) {
  console.error(HELP);
  process.exit(2);
}

const cwd = process.cwd();
const video = path.resolve(cwd, args.video);
const srt = path.resolve(cwd, args.srt);
const out = args.out
  ? path.resolve(cwd, args.out)
  : video.replace(/\.([^.\\/]+)$/, "-subbed.$1");
if (!existsSync(video)) {
  console.error(`找不到视频：${video}`);
  process.exit(1);
}
if (!existsSync(srt)) {
  console.error(`找不到字幕：${srt}`);
  process.exit(1);
}

const ffmpeg = args.ffmpeg || process.env.FFMPEG || "ffmpeg";
const font = args.font || "Microsoft YaHei";
const fontSize = args["font-size"] || "11.5";
const outline = args.outline || "1.4";
const shadow = args.shadow || "0.5";
const marginV = args["margin-v"] || "8";
const marginLR = args["margin-lr"] || "100";
const crf = args.crf || "18";
const preset = args.preset || "medium";

const style = [
  `FontName=${font}`,
  `FontSize=${fontSize}`,
  "PrimaryColour=&H00FFFFFF",
  "OutlineColour=&H00101010",
  `Outline=${outline}`,
  `Shadow=${shadow}`,
  `MarginV=${marginV}`,
  `MarginL=${marginLR}`,
  `MarginR=${marginLR}`,
].join(",");

// 在 SRT 所在目录执行 ffmpeg，滤镜里只用文件名（避开 Windows 盘符冒号转义）
const subDir = path.dirname(srt);
const ffmpegArgs = [
  "-y",
  "-hide_banner",
  "-loglevel",
  "error",
  "-i",
  video,
  "-vf",
  `subtitles=${path.basename(srt)}:force_style='${style}'`,
  ...(args.loudnorm
    ? ["-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k"]
    : ["-c:a", "copy"]),
  "-c:v",
  "libx264",
  "-preset",
  preset,
  "-crf",
  crf,
  "-pix_fmt",
  "yuv420p",
  "-movflags",
  "+faststart",
  out,
];

console.log(`ffmpeg : ${ffmpeg}`);
console.log(`video  : ${video}`);
console.log(`srt    : ${srt}`);
console.log(`out    : ${out}`);
console.log(`style  : ${style}`);
console.log(`cmd    : ${ffmpeg} ${ffmpegArgs.map((a) => (/[\s:]/.test(a) ? `"${a}"` : a)).join(" ")}`);
if (args.dry) {
  console.log("（--dry：未执行）");
  process.exit(0);
}

const r = spawnSync(ffmpeg, ffmpegArgs, { cwd: subDir, stdio: ["ignore", "inherit", "inherit"] });
if (r.error) {
  if (r.error.code === "ENOENT") {
    console.error(`找不到 ffmpeg：${ffmpeg}。请安装（含 libass 的构建）并放进 PATH，或传 --ffmpeg <path>。`);
  } else {
    console.error(r.error.message);
  }
  process.exit(1);
}
if (r.status !== 0) process.exit(r.status ?? 1);
console.log(`✓ ${out}`);
