# 已知坑与修法（跨项目通用）

每条：现象 → 原因 → 修法。

## 字幕

- **一次出现 2–4 行 / 一行还没读完就换**
  → SRT 一条 cue 的文字超宽被字幕渲染器再折行，或 SRT 是「一句一条」的长句。
  → 用 `subtitle.py` 的单行 cue 输出（按标点拆、每行 ≤22 字）；`check-srt.mjs` 必须 `multi-line 0 / max ≤22`。
    不要靠烧录时缩小字号补救。

- **字幕在词中间断行（「答/得」「带/着」「BM25/78」）**
  → 旧的按宽度硬折。→ 按标点拆（标点留前行）；长分句在空格/标点找中点断，别在字中间硬切；折行时不要把空格吃掉（`BM25 78` 不能变 `BM2578`）。

- **短句/数字行一闪而过（0.1–0.3s）**
  → ASR 对「63%、100%、BM25、top 5」等识别错时，命中的字少、首尾时间塌缩。
  → 命中字覆盖率 <50% 的 cue 不用稀疏时间，句内按字数插值；<0.6s 或 ≤5 字的行与同句相邻行合并（合并后 ≤22 字）。
  → 验收 `min dur ≥0.5s`。

- **字幕与画面底角的角标/脚注重叠**
  → 1080p 字幕带在 y≈985–1065、水平居中（约 x 600–1330）；底角贴边的长句必撞。
  → 底角字缩短到 ≤约 12 字，或移进内容流（不贴底）；或调 MarginV/字号（按 3.75 因子换算）。

- **烧出来的字幕比预期大/小 3.75 倍**
  → libass 对 SRT 默认 `PlayResY=288`（1080 高 → 缩放 3.75）。FontSize 11.5≈43px，MarginV 8≈30px。
  → 改样式时先按 3.75 换算；或在烧录脚本里改成显式 `PlayResX/PlayResY` 的 ASS 样式。

- **字幕整体滞后/提前 1.2s（只在某片段之后）**
  → 成片中间插入了无声片段（如 1.2s 微片头）但 SRT 还是 WAV 时间轴。
  → 生成 SRT 时 `--shift-after <插入点秒> --shift-by <片段长>`；`timing.json` 不加偏移；
    烧成片一律用 `成片-影片时间.srt`（不是 `成片.srt`）。

- **ASR 把数字/英文写错，字幕跟着错？**
  → 不会（文字 100% 用口播稿）。若看到错字，说明用了纯 ASR 或用了旧版 SRT：检查是不是 `--text` 没传 / 旧产物。

- **`subtitle.py` 报 WinError 5 / 没 faster_whisper**
  → 环境装错（nlpbase3/别的 site 不可写、或用户 site 串版本）。
  → 用 venv 或 `pip install --target ./pydeps ...`（脚本会自动找同级/上级 `pydeps`）；Windows 上设 `PYTHONNOUSERSITE=1`。

- **HF 下载超时 / 卡住**
  → 国内直连 HF 不稳。→ `HF_ENDPOINT=https://hf-mirror.com`（`--mirror`）、`HF_HUB_DISABLE_XET=1`；已有模型时 `HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1`。

## 动效卡

- **卡上时间全不对（全挤在开头 / 没动）**
  → 没有 `timing.json`（走了兜底时间）或句子的 `start/end` 没减去画面起点。
  → 先跑 `subtitle.py --json data/timing.json`；确认合成器把「与该 visual 重叠的句子」换算成相对本画面的秒数再传入。

- **换文案后卡里的关键词/句子还是旧的**
  → 12 张内置卡的文字写死在组件里（对应 EP.01 的叙事），**换集要改组件文案**，或新建卡。

- **画面底角的字被字幕盖住**（见上一条）

- **数字/结论在口播、图、卡、结果表里不一致**
  → 重跑实测会抖动（P95 ±2%）。画面只读「主口径」JSON（`bench-heading.json` 之类），不要读每次重跑覆盖的 `latest.json`；
    差值用整数差（828−10=818）不用浮点差（817.4）；口播录完后不要改口径；重跑只作「我真跑过」的证据。

## 粗剪 / 渲染

- **改配置里的切点没用（图卡不按秒切、所有图平分）**
  → 渲染器只对 video/card 处理 `sec`，忘了 image（历史 bug）。→ 确认 `image`/`kinetic` 也吃 `sec`；检查 `episode-plan.json` 每项 `dur == round(sec*fps)`。

- **`--dry` 过了但成片缺素材**
  → `--dry` 没覆盖新配置，或素材不在解析目录。
  → 改完配置重跑 `--dry`；按 `episode-timeline.md` 的缺素材清单核对：voice 在 `素材/口播/`、a-roll 在 `素材/出镜/`、图在 `选题/图解/`、视频在 `opener/out/`。
  → 素材被解析后拷到 `public/ep/`；同名更新会按 mtime 覆盖（`public/ep/` 累积可清）。

- **素材改了点渲染没变化**
  → 同名文件 mtime 判断/缓存；重跑 `--dry` 或删 `public/ep/` 里对应文件再渲。

- **`--only` 的预览跟全片时间轴不一致**
  → `--only` 只拼所选块、从 0 起排（故意）。全片切点以全片 `--dry` 为准。

- **渲染到一半中断 / 已存在输出文件**
  → 重新跑即可（会覆盖）；渲染很吃 CPU，不要并发；全片 6 分钟约 12–14 分钟。

- **`staticFile()` 找不到图/视频**
  → 文件没放进 `public/`；参考实现会自动拷到 `public/ep/`。别直接把素材留在 `src/` 里引用。

- **音频/画面不同步**
  → 切点不是按真实句首（见上）→ 用 `timing.json` 的 start 设 `sec`；对 `image` 的 `sec` 检查是否生效；
  → 导出后仍有个别偏差，可用剪映专业版/必达等手动修（音频锁、切视频轨、波纹编辑），或改配置重渲。

## 烧字幕

- **`subtitles` 滤镜不存在 / No such filter**
  → 用了没有 libass 的 ffmpeg（常是 Remotion 自带的精简版）。→ 用系统 ffmpeg（`--ffmpeg` 或 `FFMPEG` 环境变量）。

- **Windows 上滤镜语法报错（盘符冒号）**
  → 滤镜里直接写 `盘符:\...\a.srt` 会被解析成分隔符。→ 脚本已切 `cwd` 到 SRT 目录并用文件名；自己写命令时照做（`cd` 到 srt 目录，`subtitles=a.srt`）。

- **输出没声音/声音变了**
  → 默认 `-c:a copy` 原样；用了 `--loudnorm` 会转 aac（-14 LUFS）。检查是否误加了别的音频滤镜。

- **成片文件太大 / 不兼容**
  → crf 18 对 1080p 30fps 约 20MB/6 分钟（可 `--crf 20`）；`+faststart` 已开；h264/aac/yuv420p 兼容各平台。

## 流程/习惯

- **按 280–300 字/分排的分镜录出来对不上**
  → 真实语速常约 4.0 字/秒（242 字/分）；先录 1 段实测，再按真实语速排时间轴；`--dry` 的时长才是准的。
- **录进了「第 1 遍/打板/报段号」**
  → 这些会被 ASR 当字幕、或留在整段出镜原声里；改成手拍板、直接开读。
- **口播稿改了但字幕还是旧词**
  → 改 `口播稿.txt` 后重新跑 `subtitle.py`；不要手工改 SRT。

## 口语化录音 / 字幕跟音频（2026-12-19 起）

- **用户录音与稿子字面不同（换词、加语气词）**
  → 字幕必须跟**实际音频**：先跑 ASR 存字级 JSON，把稿子逐句改成「音频忠实版」字幕稿（只改用词、不动分段/句数/数据口径），再对齐。不要硬套稿子；不要覆盖用户手改稿。
- **ASR 错得离谱（“结果断言”→“50个男人我整理过”）**
  → `base` 模型太弱。用 `small` + `initial_prompt` 带上本集术语（工具名/工单号/专有词）；命中仍低就人工按 ASR 逐句校字幕稿。
- **响度统一 loudnorm 单遍只有 -15.4 LUFS**
  → dynamic 模式不达标。用 `alimiter=limit=-4.5dB:level=false → volume=N dB → alimiter=limit=-1.0dB:level=false`（预限幅→增益→后限幅，顺序不能反），增益按源响度迭代；EP05：源 -20.7 LUFS → 8.0dB → -14.1 LUFS / TP -0.9。详见 `case-ep05.md §2`。
- **竖屏渲染 90% 崩 `Rich: Cannot read properties of undefined (reading 'map')`**
  → 竖屏配置里 `end` 场景用了 `q`/`next` 字段（旧切片版字段）。`end` 必须用 `lines` + `sub`。
- **`--voice-dir ../素材/...` 或 `--timing ../选题/...` 找不到文件**
  → `render-episode.mjs` 用 cwd、`render-episode-portrait.mjs` 用工程根 resolve；都应传**项目相对路径**（`素材/口播/EP05`、`选题/实验/data/...`）。
- **ffmpeg 抽单帧报 "does not contain an image sequence pattern"**
  → 新版 ffmpeg 抽单帧要加 `-update 1`。
