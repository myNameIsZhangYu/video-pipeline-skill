# Remotion 参考实现（最小骨架）

本 skill 不强制框架。若用 Remotion 4 + React，可按这份骨架落地（与项目里的 `opener/` 等价，去掉业务文案）。
**要在你自己的 Remotion 工程里把这套骨架搭起来**——把 `Episode.tsx`、`kinetic/`、`render-episode.mjs` 按下面拼起来即可。

依赖：`react`、`react-dom`、`remotion`、`@remotion/bundler`、`@remotion/renderer`、`@remotion/cli`（版本对齐 4.x）。
fps、分辨率按 30 / 1920×1080 写死，换值同时改 `fps` 与 render 脚本。

## 1. 合成器 `src/episode/Episode.tsx`

```tsx
import React from "react";
import { AbsoluteFill, Audio, Img, Sequence, Video, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { KINETIC } from "../kinetic/Kinetic"; // 动效卡注册表

export type EpVisual = {
  kind: "image" | "video" | "card" | "kinetic";
  src?: string;
  text?: string;
  start: number; // 相对块起点的帧
  dur: number;   // 帧
  muted?: boolean;
  kinetic?: string;
  sentences?: { start: number; end: number }[]; // 相对本 visual 起点的秒
};
export type EpBlock = {
  id: string; start: number; dur: number;
  voice?: string | null; clip?: string | null;
  visuals: EpVisual[];
};
export type EpPlan = { totalFrames: number; blocks: EpBlock[] };

const Card: React.FC<{ text: string }> = ({ text }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ backgroundColor: "#070A0F", alignItems: "center", justifyContent: "center", opacity: Math.min(1, f / (fps * 0.25)) }}>
      <div style={{ padding: "40px 60px", border: "1px dashed rgba(245,158,11,0.45)", color: "rgba(232,238,246,0.9)", fontSize: 44 }}>
        {text}
      </div>
    </AbsoluteFill>
  );
};

export const Episode: React.FC<{ plan: EpPlan }> = ({ plan }) => {
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ backgroundColor: "#070A0F" }}>
      {plan.blocks.map((b) => (
        <Sequence key={b.id} from={b.start} durationInFrames={b.dur}>
          {b.voice ? <Audio src={staticFile(b.voice)} /> : null}
          {b.clip ? (
            <AbsoluteFill>
              <Video src={staticFile(b.clip)} style={{ width: "100%", height: "100%", objectFit: "contain" }} />
            </AbsoluteFill>
          ) : (
            b.visuals.map((v, i) => (
              <Sequence key={i} from={v.start} durationInFrames={v.dur}>
                {v.kind === "image" ? (
                  <Img src={staticFile(v.src!)} style={{ width: "100%", height: "100%", objectFit: "fill" }} />
                ) : v.kind === "video" ? (
                  <Video src={staticFile(v.src!)} muted={v.muted !== false} style={{ width: "100%", height: "100%", objectFit: "contain" }} />
                ) : v.kind === "kinetic" ? (
                  (() => {
                    const Cmp = v.kinetic ? KINETIC[v.kinetic] : undefined;
                    return Cmp ? <Cmp sentences={v.sentences ?? []} dur={v.dur / fps} /> : null;
                  })()
                ) : (
                  <Card text={v.text ?? ""} />
                )}
              </Sequence>
            ))
          )}
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
```

要点：
- `voice` 用 `<Audio>`；`clip`（整块视频，如微片头）用 `<Video>` 原声整段播；
- 块内 `video` 默认 `muted`（`v.muted !== false`）；需要自带音效时配置写 `"muted": false`（钩子双柱）；
- 块内 `kinetic` 需要 `sentences`（已减去 visual 起点的相对秒），见 `pipeline-details.md §2`。

## 2. 入口 `src/episode-entry.tsx`

```tsx
import React from "react";
import { Composition, registerRoot } from "remotion";
import { Episode, type EpPlan } from "./episode/Episode";

const FPS = 30;
const EMPTY: EpPlan = { totalFrames: 30, blocks: [] };

const Root: React.FC = () => (
  <Composition
    id="Episode"
    component={Episode}
    width={1920}
    height={1080}
    fps={FPS}
    durationInFrames={30}
    defaultProps={{ plan: EMPTY }}
    calculateMetadata={({ props }) => ({ durationInFrames: Math.max(1, props.plan.totalFrames) })}
  />
);
registerRoot(Root);
```

## 3. 动效卡注册表 `src/kinetic/Kinetic.tsx`

```tsx
import type React from "react";
import { KineticExample } from "./KineticExample"; // 你的卡组件

export type KSentence = { start: number; end: number };
export type KineticProps = { sentences: KSentence[]; dur: number };

export const KINETIC: Record<string, React.FC<KineticProps>> = {
  example: KineticExample,
  // 你的卡名: 组件
};
```

（`templates/kinetic-card.example.tsx` 是一张可编译的最小卡，直接拷改名。）

## 4. 渲染脚本（render-episode.mjs）要做的事（伪码）

```js
// 1) 读配置 cfg（含 blocks[]，见 pipeline-details.md §3）
// 2) 读 timing.json（可选）：timingByFile[file] = sentences(相对该段开头秒)
// 3) 逐块算时长：
//    aroll/clip（块级）→ 系统 ffprobe 测视频时长；voice → 测 wav 时长；都缺 → placeholderSec
// 4) visuals 先解析素材（找不到→占位卡记录 missing）；固定 sec 项给 fixedFrames=round(sec*FPS)；
//    剩余帧由 flex 项平分（向下取整，最后一项拿尾数）
//    注意：image/video/card/kinetic 的 sec 都要生效（曾出过 image 不认 sec 的 bug）
// 5) 每个 visual 计算 start(帧)/dur(帧)：
//    kinetic → sentences = timing 中与该 visual 重叠的句子，start/end 减去 visual 起点（秒）
// 6) 拷贝素材到 public/ep/（staticFile 只能读 public），写 out/episode-plan.json、out/episode-timeline.md
// 7) 若 --dry 退出；否则 Remotion bundle → selectComposition({inputProps:{plan}}) → renderMedia：
//    codec h264, crf 20, yuv420p, audioCodec aac (192k), imageFormat jpeg(85)
```

完整参考代码在项目里（EP.01）：`opener/scripts/render-episode.mjs`、`opener/src/episode/Episode.tsx`、`opener/scripts/burn-subtitles.mjs`、`opener/scripts/render-slides.mjs`。
本 skill 的 `scripts/` 只带**通用工具**（字幕/校验/烧字幕），不带业务卡和 Remotion 工程；要直接复制 EP.01 的参考实现时，注意把其中的 EP.01 常量改掉（见 `case-ep01.md` 第 5 节）。

## 5. 数据图解（slidable 静帧）可选

- 用 Remotion 的 `renderStill`（`@remotion/renderer`）把每个 React 图组件渲染成 1920×1080 PNG；数字从主口径 JSON 注入（`inputProps`），**不手填**。
- 每张图是一个纯组件（`React.FC<{...}>`），不要动效（静帧）；
- 编号/角标命名（`01-…png`）与配置里的 `image` 对应；动效卡所需的专属版面用 kinetic 而不是 PNG。

## 6. 常见运行参数

- 单块预览：`render-episode.mjs --only promise --out out/k-promise.mp4`（块从 0 起排，几秒到几十秒）；
- 全片：约 12–14 分钟（6 分钟 1080p，CPU）；
- 首次 `bundle()` 自动下载 Chrome Headless Shell；
- 渲染中不要同时开两个全片渲染（CPU 抢满，反而慢）；
- 输出统一放 `opener/out/`，粗剪/最终成片分开命名。
