# video-pipeline（可移植 skill 包）

技术口播视频从「已定稿口播稿 + 录音 WAV」到「带逐句动效卡与单行字幕的 1080p 成片」的完整流水线。
本目录是 **Agent Skills 标准结构**（`SKILL.md` + `scripts/` + `templates/` + `references/`），不依赖某个宿主
的专有工具；`SKILL.md` 是入口，其余按需读。

> **2026-12-19 更新**：交付物改为「横屏全集 + 竖屏全集」（竖屏切片已废弃）；字幕改为**跟实际音频**（用户口语化录音，稿子只作参考）；新增响度统一 -14 LUFS 标准步骤。当前主力 SOP 见 `references/case-ep05.md`；旧 EP.01 案例与切片流程保留作参考。

## 安装到不同 agent / 宿主

把整个 `video-pipeline/` 文件夹复制到对应位置即可（**保持目录结构**，`SKILL.md` 里的路径都是相对本目录的）：

| 宿主 | 放置位置 | 说明 |
|---|---|---|
| DSH（DeepSeek Harness） | `项目/.dsh/skills/video-pipeline/`（工作区级）或 `~/.dsh/skills/video-pipeline/`（用户级） | 原样支持 `SKILL.md` 的 YAML frontmatter |
| Claude Code（Anthropic） | `~/.claude/skills/video-pipeline/` 或 `项目/.claude/skills/video-pipeline/` | 标准 Agent Skills；frontmatter 只有 `name` + `description` |
| 其它支持 Agent Skills 的 agent | 它读取 SKILL.md 的 skills 目录 | 不支持 skills 的，把 `SKILL.md` 加到 system prompt / rules 文件，并说明附件目录位置 |
| Cursor / Copilot 等只用规则文件的 | 把 `SKILL.md` 贴进规则；在对话中告知 `scripts/` 目录绝对路径（供执行命令） | `scripts/` 仍是普通脚本，可直接跑 |

> 兜底：任何能跑命令的 agent 都能用——把 `SKILL.md` 和 `scripts/` 路径贴给它，让它照着做。
> 不需要联网安装 Python 包以外的东西（脚本依赖见下）。

## 包内文件

```
video-pipeline/
├─ SKILL.md                 入口：变量表 → 输入约定 → 流水线 → 验收 → 反模式
├─ README.md                本文件
├─ scripts/
│   ├─ subtitle.py          ASR 字级时间 + 口播稿字流对齐 → 单行 SRT + 逐句 timing.json
│   ├─ check-srt.mjs        SRT 体检（单行/字数/最短时长/重叠）
│   └─ burn-subtitles.mjs   用系统 ffmpeg(+libass) 烧字幕（音频默认 copy）
├─ templates/
│   ├─ script.template.txt   `## 段 → 文件.wav` 格式
│   ├─ episode-config.template.json  块/画面/动效卡的配置结构
│   └─ kinetic-card.example.tsx  动效卡最小示例（React + Remotion）
└─ references/
    ├─ environment.md       依赖、安装、环境变量、平台差异
    ├─ pipeline-details.md  算法、字段、实现细节
    ├─ remotion-reference.md 参考合成器（Episode 组件与脚本约定）
    ├─ troubleshooting.md   坑与修法
    ├─ case-ep05.md         当前主力 SOP（字幕跟音频/微片头/横屏+竖屏全集/响度统一）
    ├─ case-ep01.md         EP.01 实测案例（数字/时间轴/命令）
    └─ case-ep01-script.txt 案例口播稿原文
```

## 运行前的依赖（摘要，详见 references/environment.md）

- **Node.js ≥ 18**（`check-srt.mjs` / `burn-subtitles.mjs` 只需内置模块；动效卡需要 Remotion 4 + React）
- **ffmpeg**：烧字幕需要带 `libass`（`ffmpeg -filters` 里有 `subtitles`）；Remotion 自带的精简版没有
- **Python ≥ 3.9** + `faster-whisper`、`opencc-python-reimplemented`（`pip install -r` 不提供，直接 pip 两个包名；不建议装进系统 Python，推荐 venv 或 `--target ./pydeps`；脚本会自动把同级的 `pydeps/` 加进 `sys.path`）
- 可选：Remotion 项目（`opener/`）用于真正的画面渲染；没有的话本 skill 的字幕/校验脚本仍独立可用

## 冒烟测试（不跑 ASR、不渲染，几十秒）

```bash
python scripts/subtitle.py --help
node scripts/burn-subtitles.mjs --help
node scripts/check-srt.mjs <任意一行一条的 .srt>
```

预期：`subtitle.py --help` 列出 `--audio/--text/--out/--json/--shift-after/--shift-by/--cue-width ...`；
`burn-subtitles.mjs --help` 列出选项；`check-srt` 输出 `✓ PASS` 或列出要修的行。

## 已验证（构建本包时的检查）

- `subtitle.py`：语法编译 + `--help` OK；在 EP.01 18 段录音上跑出 147 条单行 cue，
  `check-srt` = `multi-line 0 / overlap 0 / max 22 字 / min 0.50s`
- `burn-subtitles.mjs`：在 EP.01 成片（5:52, 1080p）上 `--dry` 与真实烧录均通过（音频 copy）
- 模板 JSON 解析通过；`kinetic-card.example.tsx` 仅示例（需在你的 Remotion 工程中编译）
- 详情与数字见 `references/case-ep01.md`
- **EP.05（2026-12-19）**：完整跑通新 SOP——ASR 校准字幕稿（命中 93%）→ 横屏 12 卡粗剪 → 烧字幕 → 竖屏全集（60 幕）→ 双版响度统一 **-14.1 LUFS / TP -0.9 dBTP**；细节见 `references/case-ep05.md`

## 版本 / 兼容性

- 包版本：1.0（2026-12-17）
- 平台：Windows / macOS / Linux（脚本跨平台；示例命令按 POSIX shell 写，Windows PowerShell 对应写法见 `references/environment.md`）
- 不绑定 DSH：只用了标准文件读写与子进程；没有用 DSH 专有工具或字段（frontmatter 只有 `name`/`description`）
