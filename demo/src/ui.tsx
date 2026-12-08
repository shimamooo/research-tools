import React from "react";
import { Easing, interpolate } from "remotion";
import { C, MONO, SANS, SERIF } from "./theme";

// ---------- motion helpers ----------

const CLAMP = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

export const ease = (
  f: number,
  range: [number, number],
  out: [number, number] = [0, 1],
  easing: (t: number) => number = Easing.inOut(Easing.cubic),
) => interpolate(f, range, out, { ...CLAMP, easing });

export const pop = (f: number, start: number, len = 14) =>
  ease(f, [start, start + len], [0, 1], Easing.out(Easing.back(1.7)));

/** Fade + slide up, starting at frame `start`. */
export const appear = (f: number, start: number, len = 12, dy = 24): React.CSSProperties => ({
  opacity: ease(f, [start, start + len]),
  transform: `translateY(${ease(f, [start, start + len], [dy, 0])}px)`,
});

/** Position along keyframes [frame, x, y]; eased between each pair. */
export function track(f: number, keys: Array<[number, number, number]>): [number, number] {
  if (f <= keys[0][0]) return [keys[0][1], keys[0][2]];
  for (let i = 1; i < keys.length; i++) {
    const [f0, x0, y0] = keys[i - 1];
    const [f1, x1, y1] = keys[i];
    if (f <= f1) {
      const t = ease(f, [f0, f1]);
      return [x0 + (x1 - x0) * t, y0 + (y1 - y0) * t];
    }
  }
  const last = keys[keys.length - 1];
  return [last[1], last[2]];
}

export const typed = (text: string, f: number, start: number, perFrame = 0.7) =>
  text.slice(0, Math.max(0, Math.floor((f - start) * perFrame)));

/** Deterministic pseudo-noise in [-1, 1]. */
export const noise = (i: number) => Math.sin(i * 12.9898) * Math.sin(i * 4.1414 + 1.3);
/** Smoother noise for training curves: a few low frequencies plus a little jitter. */
const wobble = (i: number, s: number) =>
  0.55 * Math.sin(i * 0.37 + s) + 0.3 * Math.sin(i * 1.3 + 2 * s) + 0.15 * noise(i + s);

// ---------- slide furniture ----------

export const FrameTitle: React.FC<{ num: string; children: React.ReactNode }> = ({
  num,
  children,
}) => (
  <div
    style={{
      position: "absolute",
      left: 72,
      top: 0,
      height: 104,
      display: "flex",
      alignItems: "center",
      gap: 28,
      fontFamily: SANS,
      fontSize: 46,
      color: "white",
      zIndex: 5,
    }}
  >
    <span style={{ color: C.orange, fontWeight: 600 }}>{num}</span>
    <span style={{ fontWeight: 400 }}>{children}</span>
  </div>
);

export const Caption: React.FC<{
  label: string;
  y: number;
  f: number;
  start: number;
  children: React.ReactNode;
}> = ({ label, y, f, start, children }) => (
  <div
    style={{
      position: "absolute",
      left: 180,
      right: 180,
      top: y,
      textAlign: "center",
      fontFamily: SERIF,
      fontSize: 29,
      lineHeight: 1.35,
      color: "#2b2b2b",
      ...appear(f, start),
    }}
  >
    <span style={{ fontWeight: 600 }}>{label}</span> {children}
  </div>
);

export const Keys: React.FC<{
  keys: string[];
  x: number;
  y: number;
  f: number;
  start: number;
  end: number;
}> = ({ keys, x, y, f, start, end }) => {
  const s = pop(f, start, 10) * ease(f, [end - 8, end], [1, 0]);
  if (s <= 0) return null;
  return (
    <div
      style={{
        position: "absolute",
        left: x,
        top: y,
        display: "flex",
        alignItems: "center",
        gap: 12,
        transform: `translateX(-50%) scale(${s})`,
        opacity: Math.min(1, s),
        zIndex: 60,
      }}
    >
      {keys.map((k, i) => (
        <React.Fragment key={k}>
          {i > 0 && (
            <span style={{ fontFamily: SANS, fontSize: 30, color: "white", fontWeight: 600 }}>
              +
            </span>
          )}
          <span
            style={{
              fontFamily: SANS,
              fontWeight: 600,
              fontSize: 30,
              color: C.teal,
              background: "white",
              border: "2px solid #C9D0D0",
              borderBottomWidth: 6,
              borderRadius: 12,
              padding: "8px 22px",
              boxShadow: "0 8px 24px rgba(0,0,0,0.25)",
            }}
          >
            {k}
          </span>
        </React.Fragment>
      ))}
    </div>
  );
};

/** Paper-style annotation: dashed orange box with italic serif text. */
export const Note: React.FC<{
  x: number;
  y: number;
  w: number;
  style?: React.CSSProperties;
  children: React.ReactNode;
}> = ({ x, y, w, style, children }) => (
  <div
    style={{
      position: "absolute",
      left: x,
      top: y,
      width: w,
      border: `2px dashed ${C.orange}`,
      borderRadius: 12,
      background: "rgba(255,248,240,0.96)",
      padding: "10px 18px",
      fontFamily: SERIF,
      fontStyle: "italic",
      fontSize: 24,
      color: "#5a3a10",
      zIndex: 40,
      ...style,
    }}
  >
    {children}
  </div>
);

// ---------- desktop pieces ----------

export const Win: React.FC<{
  x: number;
  y: number;
  w: number;
  h: number;
  title: string;
  dark?: boolean;
  glow?: number;
  style?: React.CSSProperties;
  children?: React.ReactNode;
}> = ({ x, y, w, h, title, dark, glow = 0, style, children }) => (
  <div
    style={{
      position: "absolute",
      left: x,
      top: y,
      width: w,
      height: h,
      borderRadius: 14,
      overflow: "hidden",
      background: dark ? C.term : "white",
      boxShadow:
        "0 18px 50px rgba(20,30,40,0.20), 0 0 0 1px rgba(0,0,0,0.10)" +
        (glow > 0 ? `, 0 0 0 ${5 * glow}px rgba(235,129,27,${0.85 * glow})` : ""),
      ...style,
    }}
  >
    <div
      style={{
        height: 50,
        background: dark ? C.termBar : "#EDEDED",
        borderBottom: dark ? "1px solid #111" : "1px solid #D8D8D8",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontFamily: SANS,
        fontWeight: 500,
        fontSize: 20,
        color: dark ? "#D8D8E2" : "#333",
        position: "relative",
      }}
    >
      {title}
      <div
        style={{
          position: "absolute",
          right: 14,
          top: 12,
          width: 26,
          height: 26,
          borderRadius: 13,
          background: dark ? "#3B3E50" : "#DADADA",
          color: dark ? "#C8C8D0" : "#555",
          fontSize: 14,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        ✕
      </div>
    </div>
    <div style={{ position: "absolute", top: 50, left: 0, right: 0, bottom: 0 }}>{children}</div>
  </div>
);

export const Cursor: React.FC<{ x: number; y: number; pressed?: boolean; cross?: boolean }> = ({
  x,
  y,
  pressed,
  cross,
}) => {
  if (cross) {
    return (
      <svg
        style={{ position: "absolute", left: x - 22, top: y - 22, zIndex: 100 }}
        width={44}
        height={44}
        viewBox="0 0 44 44"
      >
        <path d="M22 0 V44 M0 22 H44" stroke="black" strokeWidth={4} />
        <path d="M22 0 V44 M0 22 H44" stroke="white" strokeWidth={2} />
      </svg>
    );
  }
  return (
    <svg
      style={{
        position: "absolute",
        left: x - 3,
        top: y - 2,
        width: 36,
        height: 36,
        transform: `scale(${pressed ? 0.86 : 1})`,
        transformOrigin: "3px 2px",
        filter: "drop-shadow(0 2px 3px rgba(0,0,0,0.35))",
        zIndex: 100,
      }}
      viewBox="0 0 24 24"
    >
      <path
        d="M3 2 L3 19 L7.4 14.9 L10.4 21.6 L13.3 20.4 L10.3 13.8 L16.4 13.8 Z"
        fill="white"
        stroke="black"
        strokeWidth={1.3}
        strokeLinejoin="round"
      />
    </svg>
  );
};

export const Ripple: React.FC<{ x: number; y: number; f: number; at: number; color?: string }> = ({
  x,
  y,
  f,
  at,
  color = C.orange,
}) => {
  const t = f - at;
  if (t < 0 || t > 18) return null;
  const r = interpolate(t, [0, 18], [8, 50]);
  return (
    <div
      style={{
        position: "absolute",
        left: x - r,
        top: y - r,
        width: 2 * r,
        height: 2 * r,
        borderRadius: "50%",
        border: `4px solid ${color}`,
        opacity: interpolate(t, [0, 18], [0.9, 0]),
        zIndex: 99,
      }}
    />
  );
};

/** A small mono "user@host" shell prompt. */
export const Prompt: React.FC<{ host?: string; dir?: string }> = ({
  host = "me@gpu-box",
  dir = "~/project",
}) => (
  <>
    <span style={{ color: C.prompt, fontWeight: 700 }}>{host}</span>
    <span style={{ color: C.termFg }}>:</span>
    <span style={{ color: C.path, fontWeight: 700 }}>{dir}</span>
    <span style={{ color: C.termFg }}>$ </span>
  </>
);

/** The agent's input box inside a terminal. */
export const AgentBox: React.FC<{ children: React.ReactNode; caret?: boolean; f: number }> = ({
  children,
  caret,
  f,
}) => (
  <div
    style={{
      border: "1.5px solid #6B6F86",
      borderRadius: 10,
      padding: "12px 16px",
      marginTop: 14,
      color: C.termFg,
      lineHeight: 1.45,
      overflowWrap: "anywhere",
    }}
  >
    <span style={{ color: "#9DA3BE" }}>&gt; </span>
    {children}
    {caret && (
      <span
        style={{
          display: "inline-block",
          width: 12,
          height: 26,
          marginLeft: 2,
          verticalAlign: "text-bottom",
          background: C.termFg,
          opacity: Math.floor(f / 15) % 2 ? 0.15 : 0.9,
        }}
      />
    )}
  </div>
);

export const TermText: React.FC<{ size?: number; children: React.ReactNode }> = ({
  size = 23,
  children,
}) => (
  <div style={{ fontFamily: MONO, fontSize: size, color: C.termFg, padding: "20px 26px" }}>
    {children}
  </div>
);

// ---------- pictures (all drawn, nothing copied from real apps) ----------

function curve(n: number, fn: (x: number, i: number) => number) {
  const pts: string[] = [];
  for (let i = 0; i <= n; i++) {
    const x = i / n;
    pts.push(`${(x * 100).toFixed(2)},${(100 - fn(x, i) * 100).toFixed(2)}`);
  }
  return "M" + pts.join(" L");
}

const LOSS = curve(160, (x, i) =>
  Math.min(0.97, 0.12 + 0.8 * Math.exp(-4.2 * x) + 0.03 * wobble(i, 1) + 0.3 * Math.exp(-(((x - 0.62) / 0.02) ** 2))),
);
const LOSS2 = curve(160, (x, i) => 0.18 + 0.7 * Math.exp(-3.1 * x) + 0.025 * wobble(i, 4));
const REWARD = curve(160, (x, i) => 0.08 + 0.78 * (1 - Math.exp(-3.4 * x)) + 0.035 * wobble(i, 7));
const REWARD2 = curve(160, (x, i) => 0.06 + 0.55 * (1 - Math.exp(-2.4 * x)) + 0.03 * wobble(i, 11));

/** A training plot. `progress` draws the lines from the left. */
export const Plot: React.FC<{
  w: number;
  h: number;
  kind?: "loss" | "reward";
  progress?: number;
  title?: string;
  axes?: boolean;
  bg?: string;
}> = ({ w, h, kind = "loss", progress = 1, title, axes = true, bg = "white" }) => {
  const [a, b] = kind === "loss" ? [LOSS, LOSS2] : [REWARD, REWARD2];
  const pad = axes ? Math.max(8, w * 0.07) : 4;
  const top = title ? Math.max(18, h * 0.14) : pad;
  const sw = Math.max(1.2, w / 220);
  const clip = "c" + React.useId().replace(/[^a-zA-Z0-9]/g, "");
  return (
    <div style={{ width: w, height: h, background: bg, position: "relative", overflow: "hidden" }}>
      {title && (
        <div
          style={{
            position: "absolute",
            left: pad,
            top: Math.max(2, h * 0.03),
            fontFamily: SANS,
            fontWeight: 500,
            fontSize: Math.max(9, h * 0.065),
            color: "#334",
          }}
        >
          {title}
        </div>
      )}
      <svg
        style={{ position: "absolute", left: pad, top }}
        width={w - pad * 1.4}
        height={h - top - pad}
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
      >
        <defs>
          <clipPath id={clip}>
            <rect x={-1} y={-20} width={progress * 101 + 1} height={140} />
          </clipPath>
        </defs>
        {axes &&
          [20, 40, 60, 80].map((g) => (
            <line key={g} x1={0} x2={100} y1={g} y2={g} stroke="#E4E8EA" strokeWidth={0.6} vectorEffect="non-scaling-stroke" />
          ))}
        {axes && (
          <path d="M0 0 V100 H100" fill="none" stroke="#9AA6A8" strokeWidth={1.2} vectorEffect="non-scaling-stroke" />
        )}
        <g clipPath={`url(#${clip})`}>
          <path d={b} fill="none" stroke="#9BB7D4" strokeWidth={sw} vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
          <path d={a} fill="none" stroke={kind === "loss" ? C.orange : C.blue} strokeWidth={sw * 1.4}
            vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
        </g>
      </svg>
    </div>
  );
};

export const AttnMap: React.FC<{ w: number; h: number }> = ({ w, h }) => {
  const n = 10;
  const cells = [];
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      const v = Math.max(0, Math.min(1, 0.9 * Math.exp(-Math.abs(r - c) / 1.6) + 0.12 * (noise(r * n + c) + 1) * (c <= r ? 1 : 0.3)));
      cells.push(
        <rect key={`${r}-${c}`} x={c * 10} y={r * 10} width={10} height={10}
          fill={`rgb(${Math.round(250 - 215 * v)},${Math.round(248 - 160 * v)},${Math.round(255 - 70 * v)})`} />,
      );
    }
  }
  return (
    <svg width={w} height={h} viewBox="0 0 100 100" preserveAspectRatio="none">
      {cells}
    </svg>
  );
};

export const VideoThumb: React.FC<{ w: number; h: number; dur?: string }> = ({ w, h, dur = "0:12" }) => (
  <div style={{ width: w, height: h, position: "relative", background: "linear-gradient(135deg,#2b3a55,#141a26)", overflow: "hidden" }}>
    <Robot w={w} h={h} dim />
    <div style={{ position: "absolute", left: "50%", top: "50%", width: h * 0.34, height: h * 0.34, transform: "translate(-50%,-50%)", borderRadius: "50%", background: "rgba(0,0,0,0.55)", display: "flex", alignItems: "center", justifyContent: "center" }}>
      <svg width={h * 0.16} height={h * 0.16} viewBox="0 0 10 10"><path d="M2 1 L9 5 L2 9 Z" fill="white" /></svg>
    </div>
    <div style={{ position: "absolute", right: 6, bottom: 5, fontFamily: SANS, fontSize: Math.max(10, h * 0.1), color: "white", background: "rgba(0,0,0,0.6)", borderRadius: 5, padding: "0 5px" }}>{dur}</div>
  </div>
);

/** A cartoon robot arm on a table: stands in for a lab photo. */
export const Robot: React.FC<{ w: number; h: number; dim?: boolean }> = ({ w, h, dim }) => (
  <svg width={w} height={h} viewBox="0 0 100 75" preserveAspectRatio="xMidYMid slice" style={{ position: "absolute", left: 0, top: 0, opacity: dim ? 0.55 : 1 }}>
    <rect width={100} height={75} fill="#DCE6EE" />
    <rect y={50} width={100} height={25} fill="#B98A5E" />
    <rect y={50} width={100} height={2} fill="#9C7149" />
    <rect x={20} y={44} width={14} height={7} rx={1.5} fill="#3D4A56" />
    <path d="M27 45 L36 26 L56 30" stroke="#E8ECEF" strokeWidth={5.5} strokeLinecap="round" fill="none" />
    <path d="M27 45 L36 26 L56 30" stroke="#8C99A5" strokeWidth={1} strokeLinecap="round" fill="none" />
    <circle cx={36} cy={26} r={3.6} fill="#3D4A56" />
    <circle cx={27} cy={45} r={3.6} fill="#3D4A56" />
    <path d="M56 30 L60 38 M56 30 L52 38" stroke="#3D4A56" strokeWidth={2.2} strokeLinecap="round" />
    <rect x={52} y={43} width={9} height={8} fill="#D7263D" />
    <rect x={70} y={45} width={10} height={6} rx={1} fill="#3584E4" />
  </svg>
);

/** A whiteboard photo with an equation on it. */
export const Whiteboard: React.FC<{ w: number; h: number }> = ({ w, h }) => (
  <div style={{ width: w, height: h, background: "#F4F2EC", position: "relative", overflow: "hidden" }}>
    <div style={{ position: "absolute", inset: h * 0.07, border: `${Math.max(2, h * 0.025)}px solid #B9B4A6`, borderRadius: 4, background: "white" }} />
    <div style={{ position: "absolute", left: "14%", top: "22%", fontFamily: SERIF, fontStyle: "italic", fontSize: h * 0.15, color: "#1F4E9C" }}>
      ∇<sub style={{ fontSize: h * 0.08 }}>θ</sub>J = 𝔼[∇log π]
    </div>
    <div style={{ position: "absolute", left: "14%", top: "52%", width: "38%", height: "26%", border: `${Math.max(1.5, h * 0.015)}px solid #C0392B`, borderRadius: 3 }} />
    <svg style={{ position: "absolute", left: "56%", top: "50%" }} width={w * 0.3} height={h * 0.3} viewBox="0 0 30 30">
      <path d="M2 26 Q 10 2 28 8" stroke="#1F4E9C" strokeWidth={2} fill="none" />
    </svg>
  </div>
);

/** Phone-photo-ish colour field, for file grids. */
export const Photo: React.FC<{ w: number; h: number; seed: number }> = ({ w, h, seed }) => {
  const hues = [18, 200, 140, 260, 35, 175, 320, 95];
  const a = hues[seed % hues.length];
  const b = hues[(seed * 3 + 2) % hues.length];
  return (
    <div style={{ width: w, height: h, background: `linear-gradient(${(seed * 47) % 360}deg, hsl(${a},55%,62%), hsl(${b},45%,40%))`, position: "relative", overflow: "hidden" }}>
      <div style={{ position: "absolute", left: "-10%", right: "-10%", bottom: "-30%", height: "60%", borderRadius: "50%", background: `hsla(${b},40%,25%,0.55)` }} />
      <div style={{ position: "absolute", right: "18%", top: "16%", width: h * 0.18, height: h * 0.18, borderRadius: "50%", background: "rgba(255,250,230,0.85)" }} />
    </div>
  );
};
