# 实现细节（算法 / 字段 / 组件约定）

## 1. 字幕与逐句时间（scripts/subtitle.py）

### 1.1 为什么不是「ASR 转写直接出字幕」
- ASR 对技术词/数字/英文名（BM25、recall@5、2,129、bge-reranker-base）必然写错，改稿子更省事；
- 所以：**文字 100% 来自口播稿**，ASR 只负责**时间**。

### 1.2 流程
1. 读口播稿（`--text`）：解析 `## ... xxx.wav ...` 段，下面每行一句；`#` 行忽略。同一文件里的口播稿是所有段的有序清单。
2. 对 `--audio`（文件或目录，目录按文件名排序）逐个用 faster-whisper 转写：
   `language="zh", word_timestamps=True, vad_filter=True, condition_on_previous_text=False`。
   逐词转成**字级** `(char, start, end)`：每个字占词时间片内的等分位置。多文件用累计时长加偏移拼成一个全局字流。
3. 稿子字流：把每句 normalize 成只留中文/字母/数字（`t2s` 繁转简、小写）。用
   `difflib.SequenceMatcher(None, asr_str, script_str)` 找匹配块，得到「稿子第 k 个字 → ASR 第几个字」的映射。
4. 每句稿子取命中字首尾的 ASR 时间作为句 start/end；整句没命中就按前后句之间插值。
5. **拆行（一行一条 cue）**：每句按标点（`，。！？、；：…—,.!?;:`）切成短行；一行超过 `--cue-width`（默认 22 字）
   就在空格/标点最近的中间处再切。每行 cue 的时间取该行对应稿子字区间的命中 ASR 字首尾。
   - 若该行命中字覆盖率 < 50%（数字、英文被 ASR 写乱时常见）→ 不用稀疏命中时间，改为**句内插值**；
   - 缺失（无命中且无插值）的行与前后时间按字数分配；
   - 过短的行（<0.6s 或 ≤5 字）与**同句**相邻行合并（合并后仍 ≤ cue-width）；
   - 清理：重叠 → 截断；相邻 cue 之间停顿 <0.6s → 上一行保持到下一行出现（避免闪烁），
     停顿 ≥0.6s → 留白（字幕在停顿处消失）。
6. SRT 写出时每条 cue 的文字不再折行（已 ≤ cue-width），所以播放时**一次只有一行**。
7. `--json` 写 `timing.json`：每段 wav 一个 `file`，`dur` 和 `sentences: [{start,end,text}]`（**相对该段 wav 开头**，秒，两位小数）。给动效卡和切点对齐用。
8. `--shift-after A --shift-by D`：只对写出的 SRT 生效：起点 ≥A 秒的 cue 的 start/end 都 +D。
   用来补偿成片里插在中间的无声/画面片段（例如 1.2s 微片头插在第 41.66s）。`timing.json` 不受影响。

### 1.3 常用参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--audio` | 必填 | wav 文件或目录（目录按文件名排序拼接；因此文件名前缀要有序，如 `00-…`） |
| `--text` | 必填（不给会退出） | 口播稿；一行一句、`##` 分段 |
| `--out` | `字幕.srt` | SRT |
| `--json` | 无 | timing JSON |
| `--model` | `small` | tiny/base/small/medium/large-v3 或本地路径 |
| `--device` / `--compute` | cpu / int8 | GPU: `cuda` / `float16` |
| `--model-dir` | 环境变量 `WHISPER_MODEL_DIR` | 模型缓存目录 |
| `--mirror` | 关 | 设 `HF_ENDPOINT=https://hf-mirror.com` |
| `--cue-width` | 22 | 每行字幕最大字数（1080p 下 22 字≈950px；其它分辨率按比例改） |
| `--shift-after` / `--shift-by` | 关 | 成片时间轴修正（只改 SRT） |

### 1.4 SRT 体检（scripts/check-srt.mjs）

```bash
node scripts/check-srt.mjs <file.srt> [--max-chars 22] [--min-dur 0.5]
```
输出 `cues / max chars / min dur / multi-line / overlap / >22 / <0.5s`，全部为 0/达标 → `✓ PASS`（exit 0），否则列出前 12 条（exit 1）。
验收标准：`multi-line = 0`，`overlap = 0`，`max ≤ 22`，`min ≥ 0.5s`。

---

## 2. 动效卡（kinetic）约定

### 2.1 数据约定
配置里 `visuals` 写 `{ "kinetic": "<name>", "sec"?: N }`。合成器（`render-episode.mjs`）负责：
1. 读 `data/timing.json`，按块的 `voice`（wav 文件名）找到该段逐句 `sentences`；
2. 计算每个 visual 在块内的时间（frame → 秒）；筛出**与该 visual 重叠**的句子（`s.end > vStart+0.05 && s.start < vStart+dur-0.05`）；
3. 把它们的 `start/end` 减去该 visual 起点，得到**相对该画面起点**的秒数，连同 `dur`（画面秒数）传给组件。

组件签名（React/Remotion）：
```ts
type KineticProps = { sentences: { start: number; end: number }[]; dur: number };
```

### 2.2 组件写法（要会改的 4 件事）
- `const t = useCurrentFrame() / useVideoConfig().fps;` 得当前秒；
- 打字机：`text.slice(0, Math.round(p * text.length))`，`p = clamp((t-s.start)/(s.end-s.start))`；光标用 `t < s.end` 控制；
- 逐条出现：每条在 `s(i).start` 附近做 `opacity: p, translateY(1-p)*22px`（`p = clamp((t-at)/0.35)`）；
- 关键词点亮：`interpolateColors(t, [at+0.35, at+0.85], ["rgba(232,238,246,0.40)", 关键词色])`；需要「数字滚动」则用 `Math.round(val * p)`。

已验证可复用的 12 张叙事卡：`who / end / cost / roadmap / tease / promise / search / keyword / demo / premature / turn1 / result`（见 `case-ep01.md`）。
它们对应「钩子（代价→路线图→悬念）→ 承诺三样 → 我是谁 → 约束 → 四连诱因 → 转折① → 坏法三连 → 混合 → 拆开看 → 标题拼块 → 转折② → 判据 → 录屏结果 → 结论 → 结尾」这套叙事；**换了稿子主题，文案一定要改**。
新卡写法：`templates/kinetic-card.example.tsx` → 注册进合成器的 `KINETIC` 表 → 配置 `{ "kinetic": "name" }`。

### 2.3 安全区与排版
- 1080p 底部约 985–1065px 是字幕带（居中约 x 600–1330）；**画面底角不要放长字**。
- 普通说明/脚注放内容流里（不要在贴底 absolute 放长句）；底角角标 ≤ ~12 字。
- 字号层级参考：大标题 56–80px、大数字 84–150px、正文 26–42px、脚注 21–26px。

---

## 3. 粗剪合成（参考实现：`opener/scripts/render-episode.mjs` + `Episode.tsx`）

### 3.1 配置 JSON（`$CONFIG`）

```jsonc
{
  "id": "ep02",
  "title": "本集标题",
  "fps": 30,
  "blocks": [
    {
      "id": "hook",
      "voice": "00-钩子.wav",       // 口播（素材/口播/ 下同名）
      "placeholderSec": 25,          // 缺 wav 时的占位时长
      "visuals": [
        { "video": "hook-bars-5s-1920x1080.mp4", "sec": 5, "muted": false },
        { "kinetic": "cost", "sec": 7.26 },
        { "kinetic": "roadmap", "sec": 9.94 },
        { "kinetic": "tease" }       // 最后一项不带 sec → 吃掉剩余
      ]
    },
    { "id": "micro", "clip": "opener-micro-1920x1080.mp4" }, // 整块视频、无口播（mp4 自带音轨）
    { "id": "promise", "voice": "01-承诺.wav", "placeholderSec": 16,
      "visuals": [{ "kinetic": "promise" }] },
    { "id": "who", "voice": "02-我是谁.wav", "placeholderSec": 12,
      "aroll": null, "visuals": [{ "kinetic": "who" }] },
    { "id": "constraint", "voice": "03-约束.wav", "placeholderSec": 25,
      "visuals": [{ "image": "01-对比-两种结局.png" }] },
    { "id": "end", "voice": "17-结尾.wav", "placeholderSec": 18,
      "visuals": [{ "kinetic": "end" }] }
  ]
}
```

字段与优先级（由参考实现决定，换实现请保持语义）：

| 字段 | 含义 |
|---|---|
| `voice` | 口播 wav；**块时长 = wav 实际时长**（缺文件时用 `placeholderSec`） |
| `aroll` | 块级出镜视频：找到就整块播视频（其原声顶替口播，wav 被忽略）；用于「出镜替换口播」 |
| `clip` | 块级视频：同样顶替口播（如微片头、纯片段） |
| `visuals[]` | 依次切块内时间；每项 `{"image"/"video"/"card"/"kinetic": …}`（必要时带 `sec`）；另有 `{"aroll": "A3.mp4"}` 块内静音插片、`"muted": false` |
| `sec` | 该项固定秒数；**对所有 visual 类型（image/video/card/kinetic/aroll）都生效**；不带则把剩余时长在 flex 项间平分 |
| `fit: "media"` | `{"video": …, "fit":"media"}` → 按视频自身时长定长（video 的 sec 优先） |
| `placeholderSec` | 块 voice 缺失时的时长（用占位卡） |

### 3.2 时长/切点规则
- 块内所有固定 `sec` 项按 `round(sec*fps)` 取整；剩余帧在 flex 项间平均（向下取整，最后一个拿尾数）。
- 找不到素材：图片/视频 → 用「缺图/缺视频」占位卡；`aroll` 缺失 → 该项跳过（不占时长）；记录在 `--dry` 的缺素材清单。
- 素材查找（参考实现）：`voice`→`素材/口播/`；`aroll`→`素材/出镜/`；`image`→`选题/图解/` 及 `选题/图解/竖屏/`；`video`→`opener/out/`（或已拷入 `public/ep/`）。命中后复制到 `opener/public/ep/`（Remotion `staticFile()` 只能读 public）。
- **切点以 `timing.json` 的句 start 为准**（例：钩子按句首切 5.0 / 12.26 / 22.2；拍 1 四连 10.35…）。写死 `sec` 时要跟着 `timing.json` 调整。

### 3.3 合成器（Episode）行为
- `plan = { totalFrames, blocks: [{ id, start, dur, voice, clip, visuals: [{kind,src,text,start,dur,muted?,kinetic?,sentences?}] }] }`
- 每个 block 用 `<Sequence from={start} durationInFrames={dur}>`，挂 `<Audio src={staticFile(voice)}>`；有 `clip` 或块级出镜时整段放 `<Video>`（原声）；
  否则按 visuals 逐项嵌套 `<Sequence>`，`image→<Img>`，`video→<Video muted={muted!==false}>`，`card→占位卡`，`kinetic→<Kinetic sentences dur>`。
- `--dry` 会写 `out/episode-timeline.md` 与 `out/episode-plan.json`；**只拼 `--only` 时块从 0 排**（时间轴是局部的）。
- 渲染：Remotion `bundle` → `selectComposition` → `renderMedia`（h264, yuv420p, crf20, aac 192k, 30fps, 1920×1080）。

### 3.4 钩子/片头/录屏片段
- 钩子双柱（`render-hook.mjs`）：`--sec 5` 为「撑满第一句」版（末帧保持到 5s 再收尾）；默认 3s 短版。动画内置 `Audio`（品牌音效 0.60s 落点）——合成器里块内视频默认静音，**钩子要 `"muted": false`** 才听得到。
- 微片头 1.2s：`opener-micro-*.mp4`；插在口播段之间（EP.01 在 0:41.66，`01-承诺` 与 `02-我是谁` 之间）；因此其后 SRT 要 `--shift-after 41.66 --shift-by 1.2`。
- 终端回放：从真实跑日志生成（`render-terminal.mjs`），无音轨，10.2s；禁止手写假日志。

---

## 4. 烧字幕（scripts/burn-subtitles.mjs）

- 参数与默认值见 `--help` / SKILL 2.4；核心：把 `-vf subtitles=<srt 文件名>:force_style='…'` 传给带 libass 的 ffmpeg。
- 为了避免 Windows 盘符在滤镜里的转义问题，脚本 `cwd` 切到 SRT 所在目录、滤镜里只用 `path.basename(srt)`；视频与输出用绝对路径。
- 视频重编码（libx264 / yuv420p / crf18 / preset medium / `+faststart`）；音频默认 `-c:a copy`（不损原声）；`--loudnorm` 时改为 `loudnorm=I=-14:TP=-1.5:LRA=11` + aac 192k。
- 样式缩放：libass 对 SRT 的默认 `PlayResY=288`，在 1080p 上所有尺寸 ×3.75：FontSize 11.5→≈43px、MarginV 8→≈30px、MarginLR 100→≈375px。`11.5*3.75*22` ≈ 950px，一行 22 字落在 1170px 可用宽度内。
- 单行 cue 的前提在 SRT 本身（见 §1）；若 SRT 一行 >22 字，字幕会自己折成多行，**不要靠烧录阶段补救**。

## 5. 验收方法

```bash
# 1) 字幕
node scripts/check-srt.mjs 成片-影片时间.srt
# 2) 流参数与时长
ffprobe -v error -show_entries format=duration -of csv=p=0 out/episode-subbed-1920x1080.mp4
ffprobe -v error -show_entries stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels -of csv=p=0 out/episode-subbed-1920x1080.mp4
# 3) 抽帧（按需要的时间点），再拼 3x3 联系表看排版/字幕
ffmpeg -v error -y -ss 8 -i out/episode-subbed-1920x1080.mp4 -frames:v 1 frames/f-8.png
```
- 动效卡同步：抽句子起点前 0.15s / 后 0.3s 各一帧看切换。
- 字幕：抽 3 个句首边界（±0.1s）确认出现/消失，抽有底角字的位置确认不撞。
- 数字：口播/图/卡/结果表必须同源（同一 JSON/同一次实测）；别把另一次跑的数字拼进来。

---

## 6. 竖屏切片（手机观看，可选）

把一集 16:9 的内容剪成 30–60s 的 1080×1920 竖屏切片（抖音/视频号/Shorts）。不重录，直接用同一批 WAV 的句子。

### 6.1 流程
1. **挑句**：在切片配置里按 `timing.json` 的「文件 + 句索引」列音频段；每幕 = 一个画面 + 一句或多句。
   - 例：切片 = 钩子句 + 3 个要点句 + 结论句；句间 `gapSec` 0.28s，头 0.35s / 尾 0.6s 静默；无音频的幕（片尾卡）给 `sec`。
2. **切音频**：对每个句段 `ffmpeg -ss <start> -t <dur> -i 源.wav -af "afade=t=in:st=0:d=0.02,afade=t=out:st=<dur-0.02>:d=0.02" -ar 44100 -ac 2 -c:a pcm_s16le`，再 `-f concat -c copy` 拼成一条，放 `public/slices/<id>.wav`。
3. **幕时间**：cursor=lead；每幕依次放句段（句间 gap）→ scene.start/end；幕间 gap；最后 tail。幕时长 = 实际音频长。
4. **字幕**：从全片 `成片.srt`（wav 时间轴、一行一条）里取落在 `[句段全局起点, 句段全局终点]` 的 cue，映射为 `segAt + (cue − 源全局)`，两端按句段裁剪；这就得到切片内字幕（仍 ≤22 字、可先 `check-srt`）。
   注意：用 `成片.srt`（未加微片头偏移的 wav 时间轴版）配 `timing.json` 的偏移；**不要**用 `成片-影片时间.srt`。
5. **画面**：竖屏重排文本卡（不要裁 16:9 图）：
   - 1080×1920 安全区：顶部 0–150 品牌/进度；内容区 ~154–1360；底部 ~1360–1920 留给字幕 + 平台 UI（字幕放底部 ~300px 处、43px、白字 + 半透明黑底、单行 ≤22 字；最底 112 一行小字品牌）。
   - 常用画面类型：`hook`（大标题）、`tier`（档位卡）、`bad`（编号+名字+一句原因）、`quote`（引述）、`stat`（2×2 数值格）、`bigtwo`（左右两个大数对照）、`end`（结论 + 品牌）。
   - 用 `useCurrentFrame` 给每幕做入场（fade/上移 0.35s，条目依次 0.2s 级联）。
6. **渲染**：Remotion Composition `PortraitSlice`（1080×1920、30fps，`calculateMetadata` 用 `plan.totalFrames`）；每幕 `<Sequence from dur>` + 一个 `<Audio src=切片wav>` + caption 覆盖层。h264 crf19 / yuv420p / aac 192k。
7. **验收**：`ffprobe`（1080×1920 / 30fps / h264+aac）；字幕 `check-srt`（可用内容区宽 ~1000px → 22 字）；抽帧看每幕与字幕不压；听句子衔接无爆音（淡入出）。

### 6.2 配置结构（参考 `选题/第1集_竖屏切片配置.json`）
```jsonc
{
  "fps": 30, "width": 1080, "height": 1920, "leadSec": 0.35, "gapSec": 0.28, "tailSec": 0.6,
  "slices": [{
    "id": "slice1", "name": "标题", "file": "slice1-xxx", "label": "切片 01 / 03",
    "scenes": [
      { "visual": { "type": "hook", "kicker": "…", "lines": [[{ "t": "…" }, { "t": "高亮词", "c": "accent" }]], "sub": "…" },
        "audio": [{ "file": "14-判据.wav", "sentences": [0] }] },
      { "visual": { "type": "end", "lines": [[{ "t": "结论…" }]], "sub": "企业 AI 落地手记 · EP.01" },
        "audio": [], "sec": 2.4 }
    ]
  }]
}
```
- `audio` 为 `[]` 时用 `sec` 静音定长；`sentences` 是 `timing.json` 里该文件句子的下标。
- 输出：`out/slices/<id>.mp4`、`<id>.srt`、`<id>.plan.json`；参考实现脚本 `opener/scripts/render-slices.mjs`。
- 坑：Remotion 临时目录用系统 TEMP；不可写（如缓存目录权限）会报 `pre-encode.mp4 Permission denied` —— 包装脚本开头把 `TMP/TEMP/TMPDIR` 设到工程内 `.tmp` 再渲染。

### 6.3 竖屏长视频（整集 9:16）
- **一句口播 = 一屏**：N 句 → N 幕（+ 中间插入片段如微片头各算一幕）。幕边界：首幕 start=0；其余 start = 该句的 film 起点（`timing.json` 的段内时间 + 前面所有 wav 累计 + 插入片段偏移）；end = 下一幕 start；最后一幕 end = 成片总长。这样停顿被前一屏自然盖住，无黑屏。
- **音轨**：不重拼，直接从正片（如 `episode-rough-*.mp4`）抽一条完整 wav：`ffmpeg -i film.mp4 -vn -ac 2 -ar 44100 -c:a pcm_s16le full.wav`；正片里的钩子/微片头音效全保留。
- **字幕**：直接复用成片时间轴 SRT（已含插入片段偏移，且是单行 cue），不用重新映射；套进竖屏底部安全区。
- **画面**：复用竖屏切片组件；长片每 2–10 秒换一屏，靠 `hook/list/quote/tier/bad/stat/bigtwo/who/end` 这些竖屏文本卡收集信息；不套横版图。无口播的幕（如插入片段）用 `video`（1.2s 微片头竖版）或品牌卡。
- 校验：幕数 = 句数 + 插入片段数；`sum(幕时长帧) = 成片总帧`；字幕 `check-srt` 仍 PASS；抽帧每个 type 至少 1 张看溢出。
- 参考实现：`opener/scripts/render-episode-portrait.mjs`、`opener/src/slices/PortraitSlice.tsx`、`选题/第1集_竖屏全集配置.json`；输出 `out/ep01-vertical-1080x1920.mp4`（+ `.srt` / `.plan.json`）。
