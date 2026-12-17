/**
 * 动效卡示例（React + Remotion）。自包含，可直接改成你的卡。
 *
 * 约定：组件只收 props `{ sentences: {start:number; end:number}[], dur:number }`
 *   - sentences：**相对本画面起点**的逐句起止秒（由 timing.json 裁剪；没有就按兜底时间）
 *   - dur：本画面时长（秒）
 * 用 useCurrentFrame()/fps 得到当前秒 t，按句子时间驱动：打字机 / 逐条出现 / 关键词点亮。
 */
import React from "react";
import { interpolateColors, useCurrentFrame, useVideoConfig } from "remotion";

export type KSentence = { start: number; end: number };
export type KineticProps = { sentences: KSentence[]; dur: number };

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

const appear = (t: number, at: number, dist = 22, dur = 0.35) => {
  const p = Math.max(0, Math.min(1, (t - at) / dur));
  return { opacity: p, transform: `translateY(${(1 - p) * dist}px)` };
};

export const KineticExample: React.FC<KineticProps> = ({ sentences, dur }) => {
  const t = useCurrentFrame() / useVideoConfig().fps;
  const s = (i: number, fallbackStart = 0.3 + i * 3): KSentence =>
    sentences[i] ?? { start: fallbackStart, end: fallbackStart + 2 };

  const s0 = s(0, 0.3);
  const title = "看完你会拿到三样东西";
  const p = Math.max(0, Math.min(1, (t - s0.start) / Math.max(0.4, s0.end - s0.start)));
  const typed = title.slice(0, Math.round(p * title.length));

  const items = [
    { pre: "一张按段落数分档的", kw: "判据树", post: "", c: "#5EEAD4" },
    { pre: "小语料上，纯向量的", kw: "三个机制", post: "", c: "#F87171" },
    { pre: "一个 ", kw: "20 分钟", post: "能跑完的自测脚本", c: "#F59E0B" },
  ];

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        background: "#070A0F",
        color: "#F5F7FA",
        fontFamily: '"Microsoft YaHei", "PingFang SC", "Noto Sans SC", sans-serif',
        padding: "170px 96px 150px",
        boxSizing: "border-box",
      }}
    >
      <div style={{ fontSize: 58, fontWeight: 700, minHeight: 76 }}>
        {typed}
        <span style={{ color: "#5EEAD4", opacity: t >= s0.start && t < s0.end ? 0.8 : 0, marginLeft: 4 }}>▌</span>
      </div>
      <div style={{ marginTop: 36, display: "flex", flexDirection: "column", gap: 18 }}>
        {items.map((it, i) => {
          const si = s(i + 1);
          const kwColor = interpolateColors(
            t,
            [si.start + 0.35, si.start + 0.85],
            ["rgba(232,238,246,0.40)", it.c],
          );
          return (
            <div
              key={it.kw}
              style={{
                ...appear(t, si.start - 0.06),
                fontSize: 42,
                fontWeight: 700,
                border: "1px solid rgba(255,255,255,0.16)",
                borderRadius: 14,
                padding: "20px 30px",
                background: "rgba(255,255,255,0.035)",
              }}
            >
              {i + 1}　{it.pre}
              <span style={{ color: kwColor }}>{it.kw}</span>
              {it.post}
            </div>
          );
        })}
      </div>
      <div
        style={{
          position: "absolute",
          right: 96,
          bottom: 48,
          fontFamily: "monospace",
          fontSize: 19,
          color: "rgba(255,255,255,0.32)",
        }}
      >
        {t.toFixed(2)} / {dur.toFixed(1)}s
      </div>
    </div>
  );
};

/**
 * 注册 + 配置：
 *   // 你的粗剪合成器里
 *   import { KineticExample } from "./KineticExample";
 *   export const KINETIC = { example: KineticExample };
 *   // 配置 JSON
 *   { "kinetic": "example", "sec": 9.5 }
 *
 * 合成器要做的两件事：① 读 timing.json 的逐句时间；② 过滤掉与本画面不重叠的句子，
 * 并把 start/end 减去本画面起点（得到相对秒）传给组件。参考 references/remotion-reference.md。
 */
