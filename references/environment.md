# 环境与依赖（通用；Windows / macOS / Linux）

本 skill 的所有脚本都是普通命令行程序，不依赖某个 agent 宿主。以下给检测命令与安装建议；
「已验证机器的具体路径」在 `case-ep01.md`，不要把它们写死进流程。

## 1. 必备 / 可选

| 组件 | 用途 | 要求 | 检测 |
|---|---|---|---|
| Node.js | `check-srt.mjs`、`burn-subtitles.mjs`；Remotion 需要 ≥18（建议 20+） | ≥ 18 | `node -v` |
| ffmpeg | 烧字幕需要 `subtitles`/libass；另用于抽帧验收 `ffprobe` | 任意近版；**必须带 libass** | `ffmpeg -filters \| grep subtitles`（Windows：`ffmpeg -filters \| findstr subtitles`） |
| Python | 跑 `subtitle.py` | ≥ 3.9（3.10–3.12 最稳） | `python --version` |
| faster-whisper | 字级时间戳（ASR） | pip：`faster-whisper`（自带 ctranslate2/av/tokenizers/hf-hub 等） | `python -c "import faster_whisper; print('ok')"` |
| opencc（可选） | ASR 繁体→简体（不做也能跑） | pip：`opencc-python-reimplemented` | `python -c "import opencc; print('ok')"` |
| Remotion 工程 | 渲染图解/动效卡/粗剪（参考实现） | React 18 + Remotion 4；浏览器壳首渲自动下载 | 看第 5 节 |

## 2. 安装 Python 依赖（三种方式任选）

```bash
# A) 推荐：虚拟环境
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install faster-whisper opencc-python-reimplemented

# B) 装进项目旁 pydeps/（subtitle.py 会自动加到 sys.path：脚本同目录或上一级的 pydeps/）
pip install --target ./pydeps faster-whisper opencc-python-reimplemented

# C) 已有 conda 环境（如只跑 CPU int8）
conda activate <env>
pip install faster-whisper opencc-python-reimplemented
```

注意：
- 不要往别的 Python 环境的 site-packages 里硬装；若报 **WinError 5 / PermissionError**，改用 A 或 B。
- 某些 Windows 上用户 site（`%APPDATA%\Python\PythonXX\site-packages`）里有别的 Python 版本包时，
  conda/venv 的运行可能被串入——加 `PYTHONNOUSERSITE=1`（PowerShell：`$env:PYTHONNOUSERSITE='1'`）即可隔离。
- 如果 Python 太新、包还没轮子，换 3.10/3.11 的 venv。

## 3. 模型下载与缓存

- `subtitle.py --model` 支持 `tiny/base/small/medium/large-v3` 或本地模型路径；推荐 `small`（中文更快更准），最快调试用 `base`。
- **首次运行要联网下模型**（Hugging Face）。已有缓存可完全离线；缓存位置：
  - `--model-dir <dir>` 或环境变量 `WHISPER_MODEL_DIR`（推荐放固定目录，换 shell 不重下）；
  - 省略则用 faster-whisper 默认缓存（HF cache）。
- 常见问题处理（环境变量删了不用联网）：
  - HF 直连慢/超时：设 `HF_ENDPOINT=https://hf-mirror.com`（或脚本加 `--mirror`）；`HF_HUB_DISABLE_XET=1` 防 Xet 卡住。
  - 已有模型后离线：`HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1`。
- 模型运行设备：默认 `--device cpu --compute int8`（任何机器可用）；有 GPU 时可 `--device cuda --compute float16`。

## 4. ffmpeg

- 需要带 libass 的构建（`subtitles` 滤镜）。Windows 可用 gyan.dev / BtbN 的 full/gpl 构建；macOS `brew install ffmpeg`；Linux `apt install ffmpeg`。
- **不要把 Remotion 余带的精简 ffmpeg 拿来烧字幕**（缺 libass）。
- `burn-subtitles.mjs` 找 ffmpeg 的顺序：`--ffmpeg` → 环境变量 `FFMPEG` → PATH 里的 `ffmpeg`。
  不在 PATH 就显式给路径或设变量（Windows 例子：`$env:FFMPEG='<ffmpeg.exe 所在路径>'`）。
- `ffprobe` 一般与 ffmpeg 同目录（验收用）。

## 5. Remotion 参考工程（可选，但做画面要）

本 skill 的 `references/remotion-reference.md` 给最小合成器约定。需要：
- Node ≥ 18、`npm install` / `pnpm install` 装 `remotion`、`@remotion/bundler`、`@remotion/renderer`（4.x）；
- `src/episode/Episode.tsx`（合成器）、`src/kinetic/*.tsx`（动效卡）、工程内 `opener/scripts/render-episode.mjs` 等；
- 首次 `bundle()` 会下载 Chrome Headless Shell（100–150MB），之后复用。离线机器要提前下好。
- 渲染占用 CPU；6 分钟 1080p 约 12–14 分钟（4 核左右），单块预览 5–25s 只需几十秒。

## 6. 平台差异速查

| 事项 | Windows PowerShell | macOS / Linux |
|---|---|---|
| 设临时环境变量 | `$env:NAME='value'`（只影响当前会话） | `NAME=value command` 或 `export NAME=value` |
| 清空环境变量 | `Remove-Item Env:NAME` | `unset NAME` |
| Python 启动 | `& '<venv>\Scripts\python.exe' script.py ...` | `python script.py ...` |
| ffmpeg 路径带空格 | 引号包住整个路径 | 引号同样 |
| 路径/编码 | 脚本用 UTF-8（Node `utf8` / Python 显式 `encoding="utf-8"`）；Windows 控制台可 `chcp 65001` | 默认 UTF-8 |
| 文件通配/清理 | `Remove-Item` | `rm` |

## 7. 目录变量（填在命令里）

见 `SKILL.md` 第 0 节变量表：`$WS / $SKILL / $VOICE / $SCRIPT / $WORK / $CONFIG / $OUT`。
换一个项目（或换一台机器）只改变量表；不要依赖特定绝对路径。EP.01 那台机器的实际路径记录在 `case-ep01.md` 仅作示例。
