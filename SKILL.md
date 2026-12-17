---
name: video-pipeline
description: 技术口播 / 知识类视频的成片流水线：从已定稿的口播稿和录音 WAV，到带逐句动效卡与单行字幕的 1080p 成片。覆盖口播稿分段与素材命名、Remotion 图解与动效卡（逐句打字机/关键词随语音点亮）、终端回放与钩子片段、JSON 驱动的粗剪合成、faster-whisper 字级对齐字幕与逐句时间 timing.json、按标点拆行（每行 ≤22 字）的单行 SRT、ffmpeg/libass 烧字幕、抽帧验收与已知坑。当用户要把口播录音配画面做成片、加字幕/烧字幕、做带语音同步的动画卡或图解、修音画不同步、重渲成片，或按模板开下一集时使用。写选题/脚本/分镜不归它（先用 tech-video 之类的写稿 skill）；哪些句子配什么画面可用 kelip-edit 之类的剪辑决策 skill。
---

# 技术口播视频 · 成片流水线

把「已定稿的口播稿 + 录好的 WAV」变成「带逐句动效卡和单行字幕的 1080p 成片」。
本 skill 自带脚本、模板、参考实现说明，**换项目/换 agent 只改变量表**，不依赖特定宿主的工具。

## 0. 变量表（先定，后面命令都用它）

| 变量 | 含义 | 例 |
|---|---|---|
| `$WS` | 项目根（含 `opener/`、`素材/`、`选题/`） | `~/media/ep01` |
| `$SKILL` | 本 skill 目录（整包复制到任一 agent 的 skills 目录后的路径） | `~/.claude/skills/video-pipeline` |
| `$VOICE` | 口播 WAV 目录（每段一个同名文件） | `$WS/素材/口播` |
| `$SCRIPT` | 口播稿 txt（`##` 分段，唯一文字来源） | `$WS/选题/实验/口播稿.txt` |
| `$WORK` | 字幕/时间输出目录 | `$WS/选题/实验` |
| `$CONFIG` | 本集粗剪配置 JSON | `$WS/选题/第N集_粗剪配置.json` |
| `$OUT` | 输出目录 | `$WS/opener/out` |

先探测工具（缺什么按 `references/environment.md` 装）：

```bash
node -v                                   # ≥ 18（用 Remotion 时需要 Node 18/20+）
ffmpeg -version | head -1                 # 要有 libass：ffmpeg -filters | grep subtitles
python -c "import faster_whisper, opencc; print('ok')"
```

Windows/PowerShell、虚拟环境、国内镜像、模型目录等见 `references/environment.md`。

## 1. 输入约定

### 1.1 口播稿（`$SCRIPT`）—— 唯一文字来源

模板：`templates/script.template.txt`

```
# 注释行以 # 开头，不读
## 00-钩子 → 00-钩子.wav（4 句 / 约 25s）
我把向量库删了，召回率从 63% 涨到 95%。
……
## 01-承诺 → 01-承诺.wav（4 句 / 约 16s）
……
```

- `##` = 一个录音文件；标题里必须含 `xxx.wav`（脚本用 `([\w\u4e00-\u9fff.-]+\.wav)` 提取）。
- 标题下**一句一行**（句末标点保留）；字幕 100% 用这里的文字，技术词不会错。
- 录的时候改了词 → 改这个文件；不要另起版本。

### 1.2 录音 WAV（`$VOICE`）

- 文件名 = `##` 里的 wav 名，一段一个文件；WAV、44.1kHz 以上（不要 MP3/微信传输）。
- 句尾留 1s 静默；**不报段号、不打板说话**；读错整段重录（本流程不做自动剪重读）。
- 语速：先录一段测「秒数/字数」，后面所有时长预算用它。实测常见 ≈ 4.0 字/秒（不是 280–300 字/分）。
- 出镜（可选）：整段出镜视频放 `素材/出镜/`，配置里给对应块写 `"aroll": "A1.mp4"`（替代该块 wav 原声）。块中间插入可选 `{ "aroll": "A3.mp4" }`（默认静音，缺则跳过）。

## 2. 流水线与每步产物

```
口播稿.txt + 录音WAV
   └─ subtitle.py ──► 成片.srt / 成片-影片时间.srt（单行 cue）+ data/timing.json（逐句秒）
        └─ 动效卡/图解（kinetic、静态数据图、钩子/录屏片段）
             └─ 粗剪配置 JSON + render-episode ──► out/episode-rough-1920x1080.mp4
                  └─ burn-subtitles.mjs ──► out/episode-subbed-1920x1080.mp4
                       └─ check-srt.mjs + ffprobe + 抽帧验收
```

### 2.1 字幕与逐句时间

```bash
python "$SKILL/scripts/subtitle.py" --audio "$VOICE" --text "$SCRIPT" \
  --out "$WORK/成片.srt" --json "$WORK/data/timing.json" --model small
# 成片时间轴（若成片中间插入了无声片段，例如 1.2s 微片头插在第 41.66s）：
python "$SKILL/scripts/subtitle.py" --audio "$VOICE" --text "$SCRIPT" \
  --out "$WORK/成片-影片时间.srt" --shift-after 41.66 --shift-by 1.2 \
  --json "$WORK/data/timing.json" --model small
node "$SKILL/scripts/check-srt.mjs" "$WORK/成片-影片时间.srt"
```

- 产物：**一行一条**的字幕 SRT（按标点拆行，每行 ≤22 字，逐行随语音出现）+ `timing.json`（每段 wav 的逐句 `start/end`，秒、相对段首）。
- 文字只来自口播稿；时间来自 faster-whisper 字级时间戳 + 稿子字流 `difflib` 对齐（细节/参数：`references/pipeline-details.md`）。
- `--shift-after A --shift-by D` 只作用 SRT（起点 ≥A 秒的 cue 全部 +D）；`timing.json` 不加偏移（动效卡要的是相对秒）。
- **烧成片用「影片时间」版 SRT**（含插入片段偏移）；未加偏移的 `成片.srt` 只用于对照。
- 首次下载模型：国内 `--mirror`（`HF_ENDPOINT=https://hf-mirror.com`）；已有缓存用 `--model-dir` 或 `WHISPER_MODEL_DIR`；离线加 `HF_HUB_OFFLINE=1`。

### 2.2 画面（数据图 / 动效卡 / 片段）

- **静态数据图**：由数据生成（数值自动填），**不要手改图里的数字**；数据源固定为「主口径」JSON（例：`results/bench-heading.json`），**不要读会被「亲手重跑」覆盖的 `latest.json`**——P95 会抖 ±2%（如 828→840），口播和画面只认主口径那组。差值用**整数差**（如 828−10=818），不要浮点差 817.4。
- **动效卡（kinetic）**：配置写 `{ "kinetic": "<name>" }`；组件 props `{ sentences: [{start,end}], dur }`，在画面内用 `useCurrentFrame()/fps` 驱动：标题打字机、逐条出现、关键词变亮、数字滚动。时间来自 `timing.json`，由合成器按「与本画面重叠的句子，减去画面起点」传入。
  - 可复制的最小示例：`templates/kinetic-card.example.tsx`；接入/注册/写法：`references/pipeline-details.md`。
  - 复用已有 12 张叙事卡（`who/end/cost/roadmap/tease/promise/search/keyword/demo/premature/turn1/result`）时它们绑定特定文案，换稿要改文案；不匹配就按示例新写。
- **片段类**：钩子双柱（长版 `--sec 5` 撑满钩子第一句，短版 3s 备用）、1.2s 微片头、终端回放（只放真跑日志，不手写假日志）。
- **字幕安全区**：1080p 底部约 985–1065px 留给字幕（横向居中约 600–1330px）。画面底角角标/脚注保持短（约 ≤12 字）或移进内容流，否则烧字幕后会撞。

### 2.3 粗剪合成

- 配置：`$CONFIG`，结构模板 `templates/episode-config.template.json`。
- `blocks[]`：`id`、`voice`（wav 名）或 `clip`（整块视频）或 `aroll`（块级出镜，原声替代口播）、`placeholderSec`（缺 wav 时）、`visuals[]`。
- `visuals[]`（顺序切块内时间）：
  - `{"image": "x.png", "sec": N}` / `{"video": "x.mp4", "sec": N}` / `{"card": "文字", "sec": N}`：带 `sec` 固定秒数，不带则平分剩余；
  - `{"video": "x.mp4", "fit": "media"}`：按视频自身时长；
  - `{"kinetic": "<name>", "sec": N}`：动效卡，`sec` 可省（平分）；
  - `{"aroll": "A3.mp4", "sec": N}`：块内出镜（默认静音；缺文件跳过）。
  - `"muted": false` 让该视频自带音效（钩子双柱要）；默认 `muted=true`。
- 块时长 = 该块口播 wav 实际时长；找不到素材 → 占位卡（缺图/缺视频写明），不报错。
- 参考实现（React/Remotion）：`opener/scripts/render-episode.mjs` + `opener/src/episode/Episode.tsx`（见 `references/remotion-reference.md`）。命令：
  ```bash
  cd "$WS/opener"
  node scripts/render-episode.mjs --dry                 # 只出 out/episode-timeline.md + episode-plan.json
  node scripts/render-episode.mjs --only promise --out out/k-promise.mp4   # 单块预览（从 0 起排）
  node scripts/render-episode.mjs                        # 全片 → out/episode-rough-1920x1080.mp4
  # 另有 --max-sec N / --out / --config <config.json>
  ```
- 校验：`--dry` 的「缺素材」只应剩预期可选项；`episode-plan.json` 里每项 `dur` 应等于 `sec*fps`（回归检查 `sec` 对所有 visual 类型都生效，见 troubleshooting）。
- 切点以 `timing.json` 的真实句首为准（不是字数估算）；多图块常见做法：按每句 start 设 `sec`，最后一张 flex。

### 2.4 烧字幕

```bash
node "$SKILL/scripts/burn-subtitles.mjs" \
  --video "$OUT/episode-rough-1920x1080.mp4" \
  --srt "$WORK/成片-影片时间.srt" \
  --out "$OUT/episode-subbed-1920x1080.mp4"
# 选项：--ffmpeg <bin>（或环境变量 FFMPEG）--crf 18 --preset medium
#       --font "Microsoft YaHei" --font-size 11.5 --outline 1.4 --shadow 0.5
#       --margin-v 8 --margin-lr 100 --loudnorm  --dry  --help
```

- 系统 ffmpeg 必须带 libass（`subtitles` 滤镜；Remotion 自带的精简 ffmpeg 没有）。
- 默认：h264 crf18/yuv420p/faststart，音频 `-c:a copy`；`--loudnorm` 则 `-14 LUFS` 并重编码 aac。
- 样式是 libass 对 SRT 默认 `PlayResY=288`（1080 → ×3.75）：`FontSize=11.5`≈43px、`MarginV=8`≈30px、`MarginLR=100`≈375px（22 字/行 ≈950px）。改值按 ×3.75 换算。
- SRT 必须是单行 cue（见 2.1）；如果一行超宽被 SRT 本身折成两行，画面就会一次出现多行。

### 2.5 验收

- [ ] `check-srt.mjs` PASS：`multi-line 0 / overlap 0 / 每行 ≤22 字 / min dur ≥0.5s`
- [ ] `--dry` 总时长 = WAV 实际总长 + 插入片段总长；`ffprobe` 确认 h264 / WxH / fps / yuv420p / aac
- [ ] 抽帧（`ffmpeg -ss t -i f.mp4 -frames:v 1 a.png`，可 3×3 联系表）：每张动效卡在对的句点出现/点亮、无占位卡、底角字不撞字幕
- [ ] 字幕框：单行、可读、`成片-影片时间.srt` 的时间与口播对齐（句首 ±0.2s）
- [ ] 数字口径一致（口播、数据图、动效卡、结果表同源、同一次数据）

### 2.6 竖屏切片（手机观看，可选）

- 用同一批 wav 按句截取拼 30–60s 的 **1080×1920** 切片：句段来自 `timing.json`（文件+句索引），截取（20ms 淡入出）+ 句间 0.28s、头尾 0.35/0.6s；每幕时长由音频长度决定。
- 字幕：从 `成片.srt` 取落在各句段内的 cue，映射到切片时间轴，**直接画在竖屏画面内**（底部约 560px 留给字幕+平台 UI：单行 43px、离底约 300px、半透明底）；同时导出 `.srt`。
- 画面**不要裁横版图**：按竖屏重排版式（hook / tier / bad / quote / stat / bigtwo / end 这类文本卡）；顶栏品牌 + 切片号 + 进度线。
- 参考实现（项目内）：`opener/scripts/render-slices.mjs` + `opener/src/slices/PortraitSlice.tsx` + `选题/第1集_竖屏切片配置.json`；输出 `out/slices/<id>.mp4` + `.srt`。验收：30–60s、自带头尾结论、字幕单行 PASS。
- **竖屏长版**（整集 9:16）：同一套组件，**一句口播 = 一屏**（句数 + 微片头 = 幕数）；音轨直接抽正片整轨、字幕直接复用成片时间轴 SRT（不重算时间）；每幕 start = 本句起点、end = 下一秒起点（无黑屏）。参考 `opener/scripts/render-episode-portrait.mjs` + `选题/第1集_竖屏全集配置.json`。同样是手机阅读的字幕安全区。

## 3. 下一集 / 新项目（最小步骤）

1. 写稿 → 按 `templates/script.template.txt` 建 `$SCRIPT`（`##` 分段，一句一行）。
2. 录 WAV 到 `$VOICE`（同名）；出镜可选。
3. `subtitle.py` → `成片-影片时间.srt`（按需 `--shift-*`）+ `timing.json`；`check-srt.mjs`。
4. 图 / 动效卡 / 片段：数据图走主口径 JSON；新卡按 `templates/kinetic-card.example.tsx` 写并注册；复用旧卡要改文案。
5. 抄 `templates/episode-config.template.json` → `$CONFIG`；`--dry` → 单块 `--only` 预览 → 全片 render。
6. `burn-subtitles.mjs` 烧字幕 → 抽帧验收。

换集要改的常量（EP.01 的例外项都列在 `references/case-ep01.md`）：配置默认路径、图/卡清单与文案、数据 JSON 路径、钩子与录屏片段来源、微片头插入点和时长、口播里的数字。

## 4. 资源索引

- 脚本：`scripts/subtitle.py`、`scripts/check-srt.mjs`、`scripts/burn-subtitles.mjs`
- 模板：`templates/script.template.txt`、`templates/episode-config.template.json`、`templates/kinetic-card.example.tsx`
- 参考：`references/environment.md`（依赖/安装/环境变量）、`references/pipeline-details.md`（算法/字段/实现细节）、`references/remotion-reference.md`（合成器参考实现与最小代码）、`references/troubleshooting.md`（坑）、`references/case-ep01.md`（已验证案例与数字）
- 安装到各 agent：`README.md`

## 5. 反模式（见到就停）

- 手填图里的数字 / 读 `latest.json` 当口径 / 用浮点差 818.4 这类数。
- 字幕一句一条多行、或一段 3–4 行一次闪出；烧字用错时间轴 SRT（`成片.srt` vs `成片-影片时间.srt`）。
- 用字数硬折分镜时长（一定要以实测语速/真实 wav 时长为准）。
- 报段号/打板说话录进 wav；用 MP3；把口播稿改完不更新 txt。
- 让 Remotion 自带精简 ffmpeg 去烧字幕 / loudnorm。
- 画面底角放长脚注或长角标（烧字后必然相撞）。
- 不管音画同步/验收就交片（先 `--dry`、`check-srt`、抽帧，再全片）。
