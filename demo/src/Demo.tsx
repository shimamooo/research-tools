import React from "react";
import { AbsoluteFill, Series, useCurrentFrame } from "remotion";
import { Contributions, Motivation, Title } from "./scenes/Intro";
import { Conclusion, Results } from "./scenes/Outro";
import { Screenshots, SshDrops } from "./scenes/Tools1";
import { RightClick, Taildrop } from "./scenes/Tools2";
import { C, SANS } from "./theme";
import { ease } from "./ui";

export const SCENES: Array<[React.FC, number]> = [
  [Title, 150],
  [Motivation, 276],
  [Contributions, 156],
  [SshDrops, 380],
  [Screenshots, 360],
  [Taildrop, 330],
  [RightClick, 264],
  [Results, 240],
  [Conclusion, 270],
];
export const TOTAL = SCENES.reduce((n, [, d]) => n + d, 0);

/** Each slide fades in and out; the Beamer header, progress bar and footer stay put. */
const Slide: React.FC<{ d: number; children: React.ReactNode }> = ({ d, children }) => {
  const f = useCurrentFrame();
  return <AbsoluteFill style={{ opacity: Math.min(ease(f, [0, 10]), ease(f, [d - 10, d], [1, 0])) }}>{children}</AbsoluteFill>;
};

const Chrome: React.FC = () => {
  const f = useCurrentFrame();
  const start = SCENES[0][1];
  if (f < start - 8) return null;
  const show = ease(f, [start - 8, start + 6]);
  let page = 1;
  for (let i = 0, acc = 0; i < SCENES.length; i++) {
    acc += SCENES[i][1];
    if (f < acc) {
      page = i + 1;
      break;
    }
  }
  const progress = (f - start) / (TOTAL - start);
  return (
    <>
      <div style={{ position: "absolute", left: 0, right: 0, top: 0, height: 104, background: C.teal, transform: `translateY(${(1 - show) * -110}px)` }} />
      <div style={{ position: "absolute", left: 0, right: 0, top: 104, height: 5, background: C.rule, opacity: show }}>
        <div style={{ width: `${Math.max(0, progress) * 100}%`, height: "100%", background: C.orange }} />
      </div>
      <div style={{ position: "absolute", left: 72, right: 72, bottom: 16, display: "flex", justifyContent: "space-between", fontFamily: SANS, fontSize: 21, color: C.gray, opacity: show }}>
        <span>shimamooo · Research Tools</span>
        <span style={{ fontVariantNumeric: "tabular-nums" }}>{page} / {SCENES.length}</span>
      </div>
    </>
  );
};

export const Demo: React.FC = () => (
  <AbsoluteFill style={{ background: C.bg }}>
    <Chrome />
    <Series>
      {SCENES.map(([Scene, d], i) => (
        <Series.Sequence key={i} durationInFrames={d}>
          <Slide d={d}>
            <Scene />
          </Slide>
        </Series.Sequence>
      ))}
    </Series>
  </AbsoluteFill>
);
