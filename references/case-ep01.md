# 案例：EP.01《语料不到 1 万段，别上向量库》（验证机记录，仅供参考）

这是搭建本 skill 时实际跑通的实例。**所有数字/路径都是这一集的，不要硬抄到别的集**；
换集只需按 SKILL.md 的变量表替换。保留它是为了给验收提供一组已知正确的参照值。

## 1. 参考机环境（Windows 11 + DSH，2026-12）

- 工作区：`E:\Lenovo\Documents\dsh-mediaVedio`；Node 24；`opener/` 是 Remotion 4 工程
- 实测 Python：`D:\anaconda\envs\nlpbase3\python.exe`（torch 2.12.1+cu126 / transformers 5.12.1，CUDA 可用）
- 依赖装在 `选题\实验\pydeps`（faster-whisper、ctranslate2、av、onnxruntime、opencc 等约 311MB）；`nlpbase3` 的 site-packages 不可写（WinError 5）
- 模型：`D:\whisper_models`（已有 `base`；`small` 未下载）
- 系统 ffmpeg：`D:\FFmpeg\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe`（GPL 完整版；Remotion 自带的精简版没有 subtitles/loudnorm）
- 必须环境变量：`PYTHONNOUSERSITE=1`；离线：`HF_HUB_OFFLINE=1`（首下模型走 `--mirror` ⇒ `HF_ENDPOINT=https://hf-mirror.com`）
- 剪映专业版未装（手动修片推荐剪映/必剪）
- 实测语速：钩子 101 字 = 25.06s（4.0 字/秒）；原按 280–300 字/分设计的 7:10 只有 1458 字，实需 ~2000 字 → 没补稿，改按 5:52 发

## 2. 18 段口播（素材/口播/<名>.wav）

| 文件 | 秒 | | 文件 | 秒 |
|---|---|---|---|---|
| 00-钩子 | 25.06 | | 09-坏法3 | 9.50 |
| 01-承诺 | 16.60 | | 10-混合 | 23.90 |
| 02-我是谁 | 10.94 | | 11-拆开看 | 31.82 |
| 03-约束 | 21.89 | | 12-标题拼块 | 29.72 |
| 04-诱因 | 25.68 | | 13-账单 | 24.26 |
| 05-条件 | 20.86 | | 14-判据 | 47.18 |
| 06-转折1 | 5.09 | | 15-录屏 | 14.34 |
| 07-坏法1 | 8.28 | | 16-结论 | 12.11 |
| 08-坏法2 | 7.67 | | 17-结尾 | 16.61 |

合计 351.5s；中间插 1.2s 微片头（在 41.66s，`01-承诺` 与 `02-我是谁` 之间）→ 成片 **352.7s = 5:52**。

## 3. 时间轴（19 块，`opener/out/episode-timeline.md` 实际值）

| 起点 | 块 | 时长 | | 起点 | 块 | 时长 |
|---|---|---|---|---|---|---|
| 0:00 | hook | 25.1s | | 2:32 | hybrid | 23.9s |
| 0:25 | promise | 16.6s | | 2:56 | split | 31.8s |
| 0:41 | micro | 1.2s | | 3:28 | head | 29.7s |
| 0:42 | who | 10.9s | | 3:58 | bill | 24.3s |
| 0:53 | constraint | 21.9s | | 4:22 | rule | 47.2s |
| 1:15 | beat1 | 25.7s | | 5:09 | replay | 14.3s |
| 1:41 | beat3 | 20.9s | | 5:24 | conclusion | 12.1s |
| 2:02 | turn1 | 5.1s | | 5:36 | end | 16.6s |
| 2:07 | bad1 | 8.3s | | 2:15 | bad2 | 7.7s |
| 2:23 | bad3 | 9.5s | | | | |

切点由 `timing.json` 的句首决定（不靠字数估）：钩子 5.0 / 12.26 / 22.2；拍1 10.35 / 16.35 / 21.99；
`12-标题拼块`（head）等为整段单图/单卡；`replay` 前 10.2s 终端回放 + 余下 4.1s `23-结果表` 卡。

## 4. 动效卡与图

- **12 张 kinetic**：`who`（12 我是谁）、`end`（13 结尾提问）、`cost`（14 钩子代价）、`roadmap`（15 路线图）、`tease`（16 悬念）、`promise`（17 承诺）、`search`（18 搜索十条）、`keyword`（19 关键词对不上）、`demo`（20 好演示）、`premature`（21 过度提前）、`turn1`（22 转折①黑屏）、`result`（23 结果表）。
- **静态数据图 01–11**：对比、临界线、坏法 1–3、演进 1–3、取舍表、判据三档、结论三句、按查询类型拆开、标题拼进块（`选题/图解/`，共 25 张 PNG 含 12/13 与 14–23 的兜底静帧）。
- 钩子：`hook-bars-5s-1920x1080.mp4`（5.0s，0.60s 落点；`"muted": false` 出音效）；3s 短版保留。微片头 `opener-micro-1920x1080.mp4`（1.2s）。终端回放 `terminal-bench-1920x1080.mp4`（10.2s，真跑日志 21 行）。
- 动效由 `timing.json` 驱动；关键时点：17 承诺标题打字机 0.30–2.04s、三行分别在 2.24 / 5.70 / 11.56s 出现；19 关键词两卡在 ~0.12/1.9s，结论约 3.2s；22 转折①两行 0–1.24 / 1.92–4.80s。

## 5. 已验证的字幕/时间数字

- `subtitle.py --model base`：稿子 53 句 / 1435 字，ASR 1422 字，命中 1120（78%）→ **147 条单行 cue**；
  `check-srt`：`multi-line 0 | overlap 0 | max 22 字 | min 0.50s | <0.5s 0`。
- `成片.srt`（wav 轴）与 `成片-影片时间.srt`（`--shift-after 41.66 --shift-by 1.2`，131 条被 +1.2s）。
- 数据口径（`bench-heading.json` = 标题拼进块）：纯向量 63% / 纯 BM25 95% / 混合 RRF 98% / 重排 100%；
  P95 11 / 1 / 10 / 828 ms；重排额外 **818 ms**（828−10，整数差）。
- 重跑（同一机）：recall 完全一致；P95 9/2/9/840 → 重排额外 831 ms（抖动 ±2%）。**画面/口播只认 818 那一组**；`latest.json` 是重跑结果，不进图。
- 烧字幕（`burn-subtitles.mjs` 默认样式）：`FontName=Microsoft YaHei, FontSize=11.5, Outline=1.4, Shadow=0.5, MarginV=8, MarginL/R=100`；成片 352.7s / 21.1MB / h264 crf18 + aac（audio copy）。

## 6. 参考机命令（实际执行过的顺序）

```powershell
$env:PYTHONNOUSERSITE='1'; $env:HF_HUB_OFFLINE='1'
cd E:\Lenovo\Documents\dsh-mediaVedio\选题\实验
& 'D:\anaconda\envs\nlpbase3\python.exe' subtitle.py `
  --audio ..\..\素材\口播 --text 口播稿.txt --out 成片.srt --json data\timing.json --model base
# 成片时间轴（只是把既有 SRT 的 ≥41.66s 后移 1.2s；日常也可直接给 --shift-after/--shift-by）
& 'D:\anaconda\envs\nlpbase3\python.exe' subtitle.py --audio ..\..\素材\口播 --text 口播稿.txt `
  --out 成片-影片时间.srt --shift-after 41.66 --shift-by 1.2 --json data\timing.json --model base
cd ..\..\opener
node scripts/render-episode.mjs --dry
node scripts/render-episode.mjs --only promise --out out/k-promise.mp4
node scripts/render-episode.mjs                 # → out/episode-rough-1920x1080.mp4 (352.7s，约 12–14 分钟)
node scripts/burn-subtitles.mjs                 # → out/episode-subbed-1920x1080.mp4（约 2–3 分钟）
```

换集要改的 EP.01 常量：配置默认路径（`render-episode.mjs` 里 `第1集_粗剪配置.json`）、`render-slides.mjs` 的 25 张图清单、
`burn-subtitles.mjs` 的默认视频/字幕/输出、`render-hook.mjs` 的数据源、`terminal-bench` 日志来源、
41.66 / 1.2（微片头位置）、口播里的 2,129 / 60 / 63 / 95 / 98 / 100 / 11 / 1 / 10 / 828 / 818。

## 7. 已知限制

- `base` 模型只用来对时间；正式字幕文字 100% 稿子原文。`small` 未下（更准，需联网/镜像）。
- 没做 BGM / 音效混音；`loudnorm` 未执行（脚本支持 `--loudnorm`）。
- 静态数据图 01–11 未做动效（内容图）；12–23 文字卡为 kinetic。
- 出镜 A-roll 可选：A1/A4 可替换 `02-我是谁.wav`/`17-结尾.wav`；本集未拍，用文字卡 + 口播。
- `opener/public/ep/` 会随素材累积；可手动清。
