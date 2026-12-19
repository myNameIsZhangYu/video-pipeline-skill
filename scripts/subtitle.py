"""字幕 + 逐句时间：ASR 只取时间戳，文字以口播稿为准（技术词天然零错字）。

做法：faster-whisper 出「字级时间戳」→ 整段 ASR 字流与口播稿字流做 difflib 序列比对 →
每句稿子取命中字的首尾时间，再按标点拆成**一行一条**的 cue（每行 ≤22 字，逐行随语音出现）。
SRT 文字 100% 来自口播稿；另用 `--json` 导出每段录音的逐句时间（给动效卡/切点用）。

用法：
    python subtitle.py --audio <wav目录或文件> --text 口播稿.txt \\
        --out 成片.srt --json timing.json [--model small] [--shift-after 41.66 --shift-by 1.2]

    口播稿格式：`## 00-钩子 → 00-钩子.wav（4 句 / 约 25s）` 起一段，下面一行一句；`#` 行忽略。
    --shift-after A --shift-by D ：成片时间轴修正 —— 起点 ≥ A 秒的 cue 全部 +D 秒
                                    （用于中间插入了无声片段，例如 1.2s 微片头；json 不改）。

依赖（装在当前 Python 或本脚本旁边的 pydeps/ 都行）：
    pip install faster-whisper opencc-python-reimplemented
首次运行会下载 Whisper 模型（加 --mirror 走 hf-mirror.com；已有模型可用 --model-dir 或 WHISPER_MODEL_DIR）。
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _cand in (HERE / "pydeps", HERE.parent / "pydeps"):
    if _cand.is_dir():
        sys.path.insert(0, str(_cand))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

try:  # 可选：Whisper 中文常出繁体，先转简再做序列比对
    from opencc import OpenCC

    _CC = OpenCC("t2s")

    def to_simp(s: str) -> str:
        return _CC.convert(s)
except Exception:  # 没装 opencc 也能跑

    def to_simp(s: str) -> str:
        return s


WAV_RE = re.compile(r"([0-9A-Za-z\u4e00-\u9fff._-]+\.wav)")
KEEP_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff]+")


def norm_chars(s: str) -> str:
    """只留中文/字母/数字，用于序列比对（标点、空格、大小写、繁简都抹平）。"""
    return KEEP_RE.sub("", to_simp(s).lower())


def fmt_ts(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def audio_files(path: Path) -> list[Path]:
    exts = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac"}
    if path.is_file():
        return [path]
    return sorted(p for p in path.iterdir() if p.suffix.lower() in exts)


def duration_of(path: Path) -> float:
    try:
        import av

        with av.open(str(path)) as c:
            return float(c.duration / 1_000_000) if c.duration else 0.0
    except Exception:
        return 0.0


def load_script(path: Path) -> list[tuple[str, list[str]]]:
    """解析口播稿：`## ... → xx.wav` 开始一段，到下一个 `##` 结束；`#` 行忽略。"""
    raw = path.read_text(encoding="utf-8").splitlines()
    blocks: list[list] = []
    cur = None
    for line in raw:
        l = line.strip().lstrip("\ufeff")
        if not l:
            continue
        if l.startswith("## "):
            m = WAV_RE.search(l)
            if m:
                cur = [m.group(1), []]
                blocks.append(cur)
            else:
                cur = None
            continue
        if l.startswith("#"):
            continue
        if cur is not None:
            cur[1].append(l)
    return [(name, lines) for name, lines in blocks if lines]


def transcribe_chars(model, path: Path, offset: float, prompt: str | None) -> list[tuple[str, float, float]]:
    """ASR → 字级 (char, start, end) 列表（全局时间）。"""
    segs, _info = model.transcribe(
        str(path),
        language="zh",
        word_timestamps=True,
        vad_filter=True,
        initial_prompt=prompt,
        condition_on_previous_text=False,
    )
    out: list[tuple[str, float, float]] = []
    for seg in segs:
        words = list(seg.words or [])
        if not words:
            # 没有词级时间：整段按字数均分
            cs = norm_chars(seg.text)
            n = len(cs) or 1
            for i, c in enumerate(cs):
                out.append((c, offset + seg.start + (seg.end - seg.start) * i / n, offset + seg.start + (seg.end - seg.start) * (i + 1) / n))
            continue
        for w in words:
            cs = norm_chars(w.word)
            n = len(cs)
            if not n:
                continue
            s, e = float(w.start), float(w.end)
            for i, c in enumerate(cs):
                out.append((c, offset + s + (e - s) * i / n, offset + s + (e - s) * (i + 1) / n))
    return out


CLAUSE_RE = re.compile(r"[^，。！？、；：…—,.!?;:]+[，。！？、；：…—,.!?;:]*")


def _split_long(c: str, width: int) -> tuple[str, str]:
    """超长分句：在空格/标点附近找最靠中间的断点；找不到就硬切。"""
    for cut in range(len(c) // 2, int(width * 0.45), -1):
        if c[cut - 1] == " " or c[cut : cut + 1] == " " or c[cut - 1] in "，。！？、；：…—,.!?;:":
            return c[:cut].strip(), c[cut:].strip()
    # 回落：优先靠近 width 的自然边界，且两边都要有正文——避免切出一个只有「。」的 cue
    for cut in range(min(width, len(c) - 1), 0, -1):
        if c[cut - 1] == " " or c[cut : cut + 1] == " " or c[cut - 1] in "，。！？、；：…—,.!?;:":
            if norm_chars(c[:cut]) and norm_chars(c[cut:]):
                return c[:cut].strip(), c[cut:].strip()
    return c[:width], c[width:]


def wrap_text(t: str, width: int = 22) -> str:
    """按标点分句，再贪心装行（每行 ≤ width 字，约 22×43px ≈ 950px，塞得进 1920 安全区）。"""
    t = t.strip()
    if len(t) <= width:
        return t
    lines: list[str] = []
    cur = ""
    for c in CLAUSE_RE.findall(t):
        c = c.strip()
        if not c:
            continue
        if len(cur) + len(c) <= width:
            cur += c
            continue
        if cur:
            lines.append(cur)
            cur = ""
        rest = c
        while len(rest) > width + 2:
            a, rest = _split_long(rest, width)
            lines.append(a)
        cur = rest
    if cur:
        lines.append(cur)
    return "\n".join(lines or [t])


def write_srt(path: Path, subs: list[tuple[float, float, str]]) -> None:
    def wrap(t: str, width: int = 22) -> str:
        return wrap_text(t, width)

    chunks = []
    for i, (s, e, t) in enumerate(subs, 1):
        chunks.append(f"{i}\n{fmt_ts(s)} --> {fmt_ts(e)}\n{wrap(t)}\n")
    path.write_text("\n".join(chunks), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True, help="音频文件或目录（目录按文件名排序）")
    ap.add_argument("--out", default="字幕.srt")
    ap.add_argument("--text", default=None, help="口播稿 txt（## 分段；必填——不给会退出，本脚本不做纯 ASR 字幕）")
    ap.add_argument("--model", default="small", help="tiny/base/small/medium/large-v3 或本地路径")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--compute", default="int8")
    ap.add_argument("--model-dir", default=os.environ.get("WHISPER_MODEL_DIR"), help="Whisper 模型缓存目录（默认取环境变量 WHISPER_MODEL_DIR，否则用库的默认缓存）")
    ap.add_argument("--mirror", action="store_true", help="使用 hf-mirror.com 下模型")
    ap.add_argument("--prompt", default="", help="initial_prompt，给模型一点上下文")
    ap.add_argument("--cue-width", type=int, default=22, help="每行字幕最多字数（默认 22）")
    ap.add_argument("--json", default=None, help="另存逐句时间 JSON（每段录音一个 file：{file,dur,sentences:[{start,end,text}]}，相对该段开头）")
    ap.add_argument("--shift-after", type=float, default=None, help="成片时间轴修正：起点 ≥ 该秒的句子整体后移（例：41.66，微片头 1.2s 插在这里）")
    ap.add_argument("--shift-by", type=float, default=0.0, help="配合 --shift-after 的后移秒数（例：1.2）")
    args = ap.parse_args()

    if args.mirror:
        os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

    from faster_whisper import WhisperModel

    files = audio_files(Path(args.audio))
    if not files:
        raise SystemExit(f"没有找到音频：{args.audio}")
    print(f"音频 {len(files)} 个")

    blocks: list[tuple[str, list[str]]] = []
    if args.text:
        blocks = load_script(Path(args.text))
        n_lines = sum(len(ls) for _, ls in blocks)
        print(f"口播稿 {len(blocks)} 段 / {n_lines} 句（`#` 行忽略；按 `## xx.wav` 分段）")
        if not blocks:
            raise SystemExit("口播稿里没找到 `## ... → xx.wav` 分段标题")

    model = WhisperModel(args.model, device=args.device, compute_type=args.compute, download_root=args.model_dir or None)
    prompt = args.prompt or None

    # 逐文件 ASR，累计多文件全局时间
    chars: list[tuple[str, float, float]] = []
    files_info: list[tuple[str, float, float]] = []  # (name, rel_start, dur)
    offset = 0.0
    for f in files:
        print(f"→ {f.name}")
        d = duration_of(f)
        chars.extend(transcribe_chars(model, f, offset, prompt))
        files_info.append((f.name, offset, d))
        offset += d
        print(f"  累计 {offset:.1f}s  (ASR 字 {len(chars)})")

    subs: list[tuple[float, float, str]] = []
    file_sentences: dict[str, list[tuple[float, float, str]]] = {name: [] for name, _, _ in files_info}
    file_start = {name: (s, s + d) for name, s, d in files_info}

    if blocks:
        # 口播稿字流（按块的顺序拼）；每句记下在字流里的范围
        script_sents: list[tuple[str, str, int, int]] = []  # (wav, text, a, b)
        parts: list[str] = []
        pos = 0
        for wav, lines in blocks:
            for line in lines:
                nc = norm_chars(line)
                script_sents.append((wav, line, pos, pos + len(nc)))
                parts.append(nc)
                pos += len(nc)
        script_str = "".join(parts)
        asr_str = "".join(c[0] for c in chars)

        sm = difflib.SequenceMatcher(None, asr_str, script_str, autojunk=False)
        mapping: list[int | None] = [None] * len(script_str)
        matched = 0
        for a, b, n in sm.get_matching_blocks():
            for k in range(n):
                mapping[b + k] = a + k
                matched += 1
        print(f"字流比对：稿子 {len(script_str)} 字，ASR {len(asr_str)} 字，命中 {matched} 字（{matched / max(1, len(script_str)) * 100:.0f}%）")

        # 每句时间：取句内命中字的首尾时间；没命中的句后面按前后句插值
        times: list[list[float] | None] = []
        for wav, text, a, b in script_sents:
            idx = [mapping[k] for k in range(a, b) if mapping[k] is not None]
            if idx:
                times.append([chars[idx[0]][1], chars[idx[-1]][2]])
            else:
                times.append(None)

        # 插值缺失句
        i = 0
        while i < len(script_sents):
            if times[i] is not None:
                i += 1
                continue
            j = i
            while j < len(script_sents) and times[j] is None:
                j += 1
            prev_end = times[i - 1][1] if i > 0 and times[i - 1] else 0.0
            next_start = times[j][0] if j < len(script_sents) and times[j] else offset
            weights = [max(1, len(norm_chars(script_sents[k][1]))) for k in range(i, j)]
            total_w = sum(weights) or 1
            t = prev_end
            for k in range(i, j):
                d = (next_start - prev_end) * weights[k - i] / total_w
                times[k] = [t, t + d]
                t += d
            i = j

        # ---- 字幕 cue：一行一条（按标点拆句、每行 ≤ CUE_WIDTH 字），用 ASR 字级时间逐行出现 ----
        CUE_WIDTH = args.cue_width

        def split_cues(text: str, width: int = CUE_WIDTH) -> list[str]:
            out: list[str] = []
            for c in CLAUSE_RE.findall(text) or [text]:
                rest = c.strip()
                while len(rest) > width:
                    a2, rest = _split_long(rest, width)
                    if a2.strip():
                        out.append(a2.strip())
                if rest.strip():
                    out.append(rest.strip())
            return out

        for (wav, text, a, b), tt in zip(script_sents, times):
            assert tt is not None
            chunks = split_cues(text)
            # 每个 cue 对应稿子字流区间（norm_chars 后），用 mapping 拿 ASR 字时间
            ranges: list[tuple[int, int]] = []
            p = a
            for c in chunks:
                n = len(norm_chars(c))
                ranges.append((p, p + n))
                p += n
            ct: list[list[float] | None] = []
            for ca, cb in ranges:
                idx = [mapping[x] for x in range(ca, cb) if 0 <= x < len(mapping) and mapping[x] is not None]
                # 命中字覆盖不到一半（数字/英文常见的错识别）→ 不用这段稀疏时间，改为句内按字数插值
                cov = len(idx) / max(1, cb - ca)
                ct.append([chars[idx[0]][1], chars[idx[-1]][2]] if idx and cov >= 0.5 else None)
            # 没命中的 cue 在句内插值
            i2 = 0
            while i2 < len(ct):
                if ct[i2] is not None:
                    i2 += 1
                    continue
                j2 = i2
                while j2 < len(ct) and ct[j2] is None:
                    j2 += 1
                prev_end2 = ct[i2 - 1][1] if i2 > 0 else tt[0]
                next_start2 = ct[j2][0] if j2 < len(ct) else tt[1]
                w2 = [max(1, ranges[x][1] - ranges[x][0]) for x in range(i2, j2)]
                tw2 = sum(w2) or 1
                tcur = prev_end2
                for x in range(i2, j2):
                    dw = max(0.05, next_start2 - prev_end2) * w2[x - i2] / tw2
                    ct[x] = [tcur, tcur + dw]
                    tcur += dw
                i2 = j2
            # 合并过短的一行（<0.6s 或 ≤5 字）到相邻行，合并后 ≤22 字
            mchunks: list[str] = []
            mct: list[list[float]] = []
            for ctext, tpair in zip(chunks, ct):
                assert tpair is not None
                if (
                    mchunks
                    and len(mchunks[-1]) + len(ctext) <= CUE_WIDTH
                    and (
                        (tpair[1] - tpair[0]) < 0.6
                        or len(ctext) <= 5
                        or len(mchunks[-1]) <= 5
                        or (mct[-1][1] - mct[-1][0]) < 0.6
                    )
                ):
                    mchunks[-1] += ctext
                    mct[-1] = [mct[-1][0], max(mct[-1][1], tpair[1])]
                else:
                    mchunks.append(ctext)
                    mct.append([tpair[0], tpair[1]])
            for (cs, ce), ctext in zip(mct, mchunks):
                subs.append((max(0.0, cs), max(cs + 0.15, ce), ctext))

        # 清理：重叠截断；短停顿（<0.6s）时上一行保持到下一行出现，长停顿则留白
        for i in range(len(subs) - 1):
            s, e, t = subs[i]
            ns = subs[i + 1][0]
            if ns > e and ns - e < 0.6:
                subs[i] = (s, ns - 0.02, t)
            elif e > ns:
                subs[i] = (s, max(s + 0.1, ns - 0.02), t)

        # 过短（<0.5s）的 cue：后面有空间就向后补到 0.55s（check-srt 要求 ≥0.5s）
        MIN_DUR = 0.55
        for i, (s, e, t) in enumerate(subs):
            if e - s >= MIN_DUR:
                continue
            limit = subs[i + 1][0] - 0.02 if i + 1 < len(subs) else s + MIN_DUR
            subs[i] = (s, max(e, min(s + MIN_DUR, limit)), t)

        # 按段归到文件（相对时间）——timing.json 保持「逐句」，给动效用
        for (wav, text, a, b), tt in zip(script_sents, times):
            if wav not in file_start or tt is None:
                continue
            f0, f1 = file_start[wav]
            file_sentences[wav].append((max(0.0, tt[0] - f0), max(0.0, tt[1] - f0), text))
    else:
        raise SystemExit("请给 --text 口播稿（本版本不做纯 ASR 字幕；文字以稿子为准才没有技术词错字）。")

    srt_subs = subs
    if args.shift_after is not None and args.shift_by:
        a, d = args.shift_after, args.shift_by
        srt_subs = [
            (s + d if s >= a else s, e + d if s >= a else e, t) for s, e, t in subs
        ]
        print(f"成片时间轴修正：起点 ≥ {a:.2f}s 的句子 +{d:.2f}s（共 {sum(1 for s, _, _ in subs if s >= a)} 句）")

    write_srt(Path(args.out), srt_subs)
    print(f"→ {Path(args.out).resolve()}（{len(subs)} 条，{offset:.1f}s）")

    if args.json:
        data = {"total": round(offset, 2), "files": []}
        for name, f0, d in files_info:
            sents = [
                {"start": round(s, 2), "end": round(e, 2), "text": t}
                for s, e, t in file_sentences.get(name, [])
            ]
            data["files"].append({"file": name, "dur": round(d, 2), "sentences": sents})
        Path(args.json).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"→ {Path(args.json).resolve()}（timing JSON，{len(data['files'])} 个文件）")


if __name__ == "__main__":
    main()
