import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C, MONO, SANS, SERIF } from "../theme";
import { appear, Caption, ease, FrameTitle, pop, typed } from "../ui";

// ---------------------------------------------------------------- results

const ROWS: Array<[string, number, number]> = [
  ["Screenshot → agent on the GPU box", 5, 2],
  ["Phone photo → agent on the GPU box", 6, 2],
  ["Screen recording → agent on the GPU box", 5, 3],
  ["16 HEIC photos → JPEG", 4, 1],
];
const X = 300, W = 1320;
const COLS = [0, 700, 880, 1120, 1320]; // column edges, relative to X

const Cell: React.FC<{ col: number; children: React.ReactNode; style?: React.CSSProperties }> = ({ col, children, style }) => (
  <div style={{ position: "absolute", left: COLS[col], width: COLS[col + 1] - COLS[col], textAlign: col === 0 ? "left" : "center", paddingLeft: col === 0 ? 16 : 0, ...style }}>
    {children}
  </div>
);

const Rule: React.FC<{ y: number; h: number; f: number; at: number }> = ({ y, h, f, at }) => (
  <div style={{ position: "absolute", left: X, top: y, height: h, width: W * ease(f, [at, at + 16]), background: C.teal }} />
);

export const Results: React.FC = () => {
  const f = useCurrentFrame();
  const top = 180;
  return (
    <AbsoluteFill>
      <FrameTitle num="4">Results</FrameTitle>
      <Rule y={top} h={3} f={f} at={4} />
      <div style={{ position: "absolute", left: X, top: top + 18, width: W, height: 50, fontFamily: SANS, fontWeight: 600, fontSize: 29, color: C.teal, opacity: ease(f, [10, 18]) }}>
        <Cell col={0}>Task</Cell>
        <Cell col={1}>Manual</Cell>
        <Cell col={2}>Ours</Cell>
        <Cell col={3}>Δ steps</Cell>
      </div>
      <Rule y={top + 72} h={1.5} f={f} at={10} />
      {ROWS.map(([task, manual, ours], i) => {
        const s = 26 + i * 24;
        const n = Math.round(manual - (manual - ours) * ease(f, [s + 8, s + 22]));
        const done = f >= s + 22;
        return (
          <div key={task} style={{ position: "absolute", left: X, top: top + 92 + i * 78, width: W, height: 60, fontFamily: SANS, fontSize: 31, color: C.teal, ...appear(f, s, 10, 12) }}>
            <Cell col={0}>{task}</Cell>
            <Cell col={1} style={{ color: C.gray }}>{manual}</Cell>
            <Cell col={2} style={{ fontWeight: done ? 700 : 400, color: done ? C.green : C.teal, fontVariantNumeric: "tabular-nums" }}>{n}</Cell>
            <Cell col={3} style={{ color: C.green, opacity: ease(f, [s + 22, s + 30]) }}>
              −{Math.round((100 * (manual - ours)) / manual)}%
            </Cell>
          </div>
        );
      })}
      <Rule y={top + 92 + 4 * 78 - 6} h={1.5} f={f} at={120} />
      <div style={{ position: "absolute", left: X, top: top + 92 + 4 * 78 + 12, width: W, height: 60, fontFamily: SANS, fontSize: 31, color: C.teal, fontWeight: 600, ...appear(f, 126, 10, 12) }}>
        <Cell col={0}>Total</Cell>
        <Cell col={1} style={{ color: C.gray, fontWeight: 400 }}>20</Cell>
        <Cell col={2} style={{ color: C.green, fontWeight: 700 }}>8</Cell>
        <Cell col={3} style={{ color: C.orange, fontWeight: 700, transform: `scale(${pop(f, 136)})` }}>2.5× fewer</Cell>
      </div>
      <Rule y={top + 92 + 5 * 78 + 6} h={3} f={f} at={124} />

      <Caption label="Table 1:" y={top + 540} f={f} start={18}>
        Steps per task, counted by hand. Lower is better; best in <b>bold</b>. Ours: one capture or share, then one drag.
      </Caption>
      <div style={{ position: "absolute", left: 0, right: 0, top: 840, textAlign: "center", fontFamily: SERIF, fontStyle: "italic", fontSize: 30, color: C.gray, ...appear(f, 168) }}>
        * The 100× in the title is pending peer review.
      </div>
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- conclusion

const CODE: Array<[string, number, number]> = [
  ["git clone https://github.com/shimamooo/research-tools", 16, 1.6],
  ["cd research-tools", 52, 1.2],
  ["./install.sh --shortcuts print --taildrop", 70, 1.4],
];

export const Conclusion: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill>
      <FrameTitle num="5">Conclusion</FrameTitle>
      <div style={{ position: "absolute", left: 90, top: 168, width: 820, fontFamily: SANS, fontWeight: 600, fontSize: 58, lineHeight: 1.15, color: C.teal, ...appear(f, 4) }}>
        Drag-and-drop is <span style={{ color: C.orange }}>all you need.</span>
      </div>
      <div style={{ position: "absolute", left: 90, top: 346, width: 820, fontFamily: SANS, fontSize: 31, lineHeight: 1.38, color: C.teal }}>
        {[
          "Paths are valid on the machine your agent runs on.",
          "No passwords: rsync reuses your open SSH connection.",
          "One install script. MIT licensed.",
          "Ubuntu 22.04+, GNOME on Xorg.",
        ].map((t, i) => (
          <div key={t} style={{ display: "flex", gap: 16, marginBottom: 18, ...appear(f, 20 + i * 12) }}>
            <span style={{ color: C.orange }}>▸</span>
            <span>{t}</span>
          </div>
        ))}
      </div>

      <div style={{ position: "absolute", left: 980, top: 170, width: 850, borderRadius: 16, background: C.term, padding: "26px 30px", fontFamily: MONO, fontSize: 23, lineHeight: 1.75, color: C.termFg, boxShadow: "0 16px 40px rgba(0,0,0,0.2)", ...appear(f, 8) }}>
        {CODE.map(([line, start, speed]) => (
          <div key={line} style={{ minHeight: 40 }}>
            {f >= start && <span style={{ color: C.prompt }}>$ </span>}
            {typed(line, f, start, speed)}
          </div>
        ))}
        <div style={{ minHeight: 40, opacity: ease(f, [104, 110]) }}>
          <span style={{ color: C.green, fontWeight: 700 }}>==&gt;</span> Done. Restart Files to load the menu:{"  "}
          <span style={{ color: C.path }}>nautilus -q</span>
        </div>
      </div>
      <div style={{ position: "absolute", left: 980, top: 500, width: 850, textAlign: "center", transform: `scale(${pop(f, 116, 16)})` }}>
        <span style={{ display: "inline-block", fontFamily: SANS, fontWeight: 600, fontSize: 40, color: "white", background: C.orange, borderRadius: 40, padding: "14px 38px", boxShadow: "0 10px 30px rgba(235,129,27,0.35)" }}>
          ★ github.com/shimamooo/research-tools
        </span>
      </div>

      <div style={{ position: "absolute", left: 0, right: 0, top: 700, textAlign: "center", fontFamily: SANS, fontWeight: 600, fontSize: 84, color: C.teal, transform: `scale(${pop(f, 150, 16)})`, opacity: ease(f, [150, 156]) }}>
        Thank you!
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, top: 815, textAlign: "center", fontFamily: SANS, fontSize: 32, color: C.gray, ...appear(f, 166) }}>
        Questions → open an issue · PRs welcome
      </div>
    </AbsoluteFill>
  );
};
