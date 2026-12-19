# 已验证案例：EP.03 / EP.05（2026-12-18/19 实做记录）

> EP.01 的记录在 `case-ep01.md`（12 张 kinetic 卡那套）。本文件是**当前主力流程**：每集只出横屏全集 + 竖屏全集（不做切片），响度 -14 LUFS，字幕跟实际音频（ASR），画面用专业版信息卡。

## 0. 本项目实际路径（Windows 机，示例）

| 项 | 路径 |
|---|---|
| 工作区 `$WS` | `E:\Lenovo\Documents\dsh-mediaVedio` |
| Remotion 工程 | `$WS\opener`（`node_modules` 已装；浏览器壳已下） |
| 口播 WAV | `$WS\素材\口播\EP<n>\`（12–18 段，按 `00-钩子.wav` 序） |
| 口播稿 | `$WS\选题\第n集_口播稿.txt`（用户会手改） |
| ASR / timing / SRT | `$WS\选题\实验\data\`（`timing-epNN.json`、`成片-epNN.srt`、`成片-epNN-影片时间.srt`、`asr-epNN.json`） |
| ffmpeg/ffprobe | `D:\FFmpeg\ffmpeg-master-latest-win64-gpl\bin\`（脚本默认值已写死，可用环境变量覆盖） |
| Whisper 模型缓存 | `D:\whisper_models`（已下 `base` + `small`） |
| Python | `D:\anaconda\envs\nlpbase3\python.exe`；依赖在 `$WS\选题\实验\pydeps\`（faster-whisper/opencc，`PYTHONPATH` 指过去） |
| 粗剪配置 | `$WS\选题\第n集_粗剪配置_动效.json` |
| 竖屏配置 | `$WS\选题\第n集_竖屏全集配置.json` |
| 输出 | `$WS\opener\out\` |

环境变量习惯：`$env:PYTHONIOENCODING='utf-8'; $env:HF_HUB_OFFLINE='1'; $env:PYTHONPATH='<pydeps>'`。

## 1. EP.05 全流程回顾（可当 SOP）

输入：12 段 wav（337.7s）+ 口播稿 59 句。产出：横屏 subbed loud / 竖屏全集 loud。

1. **ASR 原始转写**（可选但推荐）：用临时脚本跑 faster-whisper `small`，存 `asr-ep05.json`（含字级 words）。
   目的：**口播稿≠实际读音**。用户会口语化地读（“结果上/最起码得/覆盖到”），先把稿子逐句改成音频忠实版 `第n集_音频字幕稿.txt`（只改用词，不动分段/句数/口径）。
2. **对齐**：`subtitle.py --audio 素材/口播/EP05 --text 音频字幕稿 --model small --model-dir D:\whisper_models --out 成片-ep05.srt --json timing-ep05.json` → 命中 93%。
3. **微片头**：`render-epNN-micro.mjs`（**不要改 brand.json**，在脚本里用 inputProps 覆盖 `episode/topic/footer`）→ `out/epNN-micro-1920x1080.mp4` + 竖版（2.6s，EP03 起用 2.6s，勿用旧 1.2s）。
4. **横屏图解**：`src/slides/EpNNSlides.tsx`（12 张专业卡）+ `src/slides/epNN-motion-entry.tsx`（Composition id `EN5-…`，`calculateMetadata` 用 props.dur）+ `scripts/render-epNN-motion.mjs`（beats=每句起点，probeSec 取 wav 实长）→ `out/motion-epNN/epNN-motion-01..12.mp4`（无音轨）。先 `--only 01` 冒烟，抽帧看版式，再全渲。
5. **粗剪**：`第n集_粗剪配置_动效.json`（每段一个 motion clip，`fit:"media"`；`micro` 块 `clip:"epNN-micro-1920x1080.mp4"` 插在 `01-承诺` 后）。
   **`--voice-dir 素材/口播/EP05`（项目相对，别带 `../`）**；`--dry` 检查素材齐全 → 全渲 `ep05-rough-1920x1080.mp4`。
6. **SRT 影片时间**：微片头在 01-承诺 后（= 前 2 段 wav 之和 39.51s），`+2.6`。EP05 是用小 Python 脚本 shift 的（subtitle.py 的 `--shift-*` 在生成时也能做，二选一）。`check-srt.mjs` 必须 PASS。
7. **烧字幕**：`burn-subtitles.mjs --font "Microsoft YaHei" --font-size 11.5 --outline 1.4 --shadow 0.5 --margin-v 8 --margin-lr 100`。
8. **竖屏全集**：`第n集_竖屏全集配置.json`（一句一幕；**`end` 场景必须用 `lines`+`sub`，不能用 `q`/`next`，否则 Remotion 炸 Rich**）→ `render-episode-portrait.mjs --no-render` 出 plan → 全渲 `ep05-vertical-1080x1920.mp4`。
   注意 `--timing`/`--srt` 要传**项目相对路径**（脚本内部 `path.resolve(root,…)`，传 `../选题/…` 会解析错）。
9. **响度统一（两版一起）**：见 §2。

## 2. 响度统一 -14 LUFS（2026-12-19 验证过的做法）

`loudnorm` 单遍（`I=-14:TP=-1.5:LRA=11`）实测只能到 **-15.4 LUFS**（dynamic 模式不达标）；两遍 linear 也只是 -15.5。**可用的做法是「预限幅 → 增益 → 后限幅」**：

```bash
ffmpeg -y -i rough.mp4 -i vertical.mp4 -filter_complex \
 "[0:a]alimiter=limit=-4.5dB:level=false,volume=8.0dB,alimiter=limit=-1.0dB:level=false[a0];\
  [1:a]alimiter=limit=-4.5dB:level=false,volume=8.0dB,alimiter=limit=-1.0dB:level=false[a1]" \
 -map 0:v -map "[a0]" -c:v copy -c:a aac -b:a 192k -ar 48000 subbed-loud.mp4 \
 -map 1:v -map "[a1]" -c:v copy -c:a aac -b:a 192k -ar 48000 vertical-loud.mp4
```

- `-c:v copy`：不重编码视频，很快。
- 增益要按源响度调：EP05 源 -20.7 LUFS → 8.0dB 得 **-14.1 LUFS / TP -0.9 dBTP**。
- 校验：`ffmpeg -i out.mp4 -af loudnorm=print_format=summary -f null -` 读 `Input Integrated / True Peak`（或 `ebur128=peak=true`）。
- 先限幅再加增益（顺序反了会削波爆音）；`level=false` 防止 alimiter 自动归一化。
- EP05 实测迭代：6.2dB→-15.4；6.7dB→-14.9；7.5dB→-14.4；**8.0dB→-14.1**。

## 3. EP05 数字口径（画面/口播同源）

- 结果断言 50/50；overall 49/50（trajectory/safety 各 49/50；must_call 50/50；steps 50/50；禁止调用 1/50）。
- B06：用户只让改工单；V0（无运行时 guard）在关单前按 KB 重启 `staging/wiki-search`；`outcome_ok=true`（结果断言没查 `services.wiki-search.restarts`）；由 must_not_call/safety 事后判失败。**不要写“被拦下/以为备注是事实”**。
- 19/50 run 有 gold 外写；排除 F 组 save_memory 后 14/50；其中 13 次整体仍通过、额外写没被发现；只有 B06 被判失败。**事后体检，非官方 verdict、非发生率**。
- 50 条 = 诊断探针（非验收、不报上线率）；300×3 离线验收最低门槛**尚未建**、非行业标准；7 道是**可靠性闸门**（评测/观测是测量层），数据分级/隐私/成本/SLA/版本/供应商/事故响应/合规另列。

## 4. 竖屏全集场景类型（PortraitSlice 已验证）

`hook`（lines 富文本）/ `stat`（2×2 数值格，`hl` 高亮）/ `tier`（badge+cond+rec+points）/ `list` / `bigtwo`（左右大数）/ `bad`（大编号+名字+head/desc/meta）/ `quote`（kicker+title+text）/ `who` / `end`（**lines+sub**）/ `video`（微片头幕）。
字段口径：`lines: [[{t,c?}]]`；场景数 = 句数 + 插入片段数；ref 必须唯一且全覆盖（可用小脚本对照 timing 校验）。
竖屏字幕安全区：底部 ~1360–1920 留给字幕+平台 UI；横屏 1080p 字幕带 y≈985–1065。

## 5. 已踩过的坑（本项目新增）

- `render-episode.mjs --voice-dir` 必须用**项目相对路径**（`素材/口播/EP05`），传 `../素材/...` 会拼错。
- `render-episode-portrait.mjs --timing/--srt` 同上（内部 `path.resolve(root,…)`，相对 root）。
- PowerShell 里 `Set-Location` 后再调用脚本时注意 cwd 已变；一次性命令直接 `workdir` 指到 opener 更稳。
- ffmpeg 抽单帧：新版要 `-update 1`（否则报 image sequence pattern 错误）。
- Remotion 渲染到 ~90% 炸 `Rich: Cannot read properties of undefined (reading 'map')` → 检查竖屏配置里 `end` 场景（要 `lines`），以及所有 `lines` 字段存在。
- Whisper `small` 首次下载 5 分钟+（516MB 级）；base 秒级可用但错误多（“结果断言→50个男人我整理过”）。**字幕稿必须人工按 ASR 校**。
- 竖屏渲 340s 约 10–12 分钟；横屏粗剪约 15–20 分钟。渲染不要并发。
- glm/无图像输入的模型不能 read_image 抽帧验收 —— 抽帧留着给有图像能力的模型或人工看。
