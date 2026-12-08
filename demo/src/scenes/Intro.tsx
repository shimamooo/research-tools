import React from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame } from "remotion";
import { C, MONO, SANS, SERIF } from "../theme";
import { appear, Caption, ease, FrameTitle, pop } from "../ui";

// ---------------------------------------------------------------- title page

export const Title: React.FC = () => {
  const f = useCurrentFrame();
  const n = Math.round(
    interpolate(f, [34, 100], [1, 100], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.cubic),
    }),
  );
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      {/* faint dot grid, like graph paper */}
      <AbsoluteFill
        style={{
          backgroundImage: "radial-gradient(#D9DFE0 1.6px, transparent 1.6px)",
          backgroundSize: "34px 34px",
          opacity: 0.6,
          maskImage: "linear-gradient(90deg, transparent 35%, black 75%)",
        }}
      />
      <div style={{ position: "absolute", left: 150, top: 236, display: "flex", gap: 22, alignItems: "center", ...appear(f, 4) }}>
        <span style={{ fontFamily: SANS, fontWeight: 700, fontSize: 26, letterSpacing: 3, color: "white", background: C.orange, borderRadius: 8, padding: "6px 16px" }}>
          ORAL
        </span>
        <span style={{ fontFamily: SANS, fontSize: 28, color: C.gray }}>
          Workshop on Desktop Superpowers · 2026
        </span>
      </div>
      <div style={{ position: "absolute", left: 146, top: 300, fontFamily: SANS, fontWeight: 600, fontSize: 124, color: C.teal, letterSpacing: -2, ...appear(f, 10) }}>
        Research Tools
      </div>
      <div style={{ position: "absolute", left: 150, top: 462, fontFamily: SANS, fontWeight: 300, fontSize: 52, color: C.teal, lineHeight: 1.22, ...appear(f, 18) }}>
        Drag-and-Drop Is All You Need
        <br />
        for a 100× Research Desktop
      </div>
      <div style={{ position: "absolute", left: 150, top: 636, height: 4, width: ease(f, [26, 62], [0, 1620]), background: C.orange }} />
      <div style={{ position: "absolute", left: 150, top: 668, fontFamily: SANS, fontSize: 40, fontWeight: 500, color: C.teal, ...appear(f, 34) }}>
        shimamooo<sup style={{ fontSize: 24, color: C.orange }}>1</sup>
      </div>
      <div style={{ position: "absolute", left: 150, top: 728, fontFamily: SANS, fontSize: 29, color: C.gray, ...appear(f, 40) }}>
        <sup style={{ fontSize: 18, color: C.orange }}>1</sup> github.com/shimamooo/research-tools
      </div>

      <div style={{ position: "absolute", right: 150, top: 214, textAlign: "right", fontFamily: SANS, fontWeight: 700, fontSize: 236, lineHeight: 1, color: C.orange, opacity: ease(f, [30, 38]), fontVariantNumeric: "tabular-nums" }}>
        {n}×<span style={{ fontSize: 90, verticalAlign: "top", fontWeight: 600 }}>*</span>
      </div>
      <div style={{ position: "absolute", right: 150, top: 456, fontFamily: SANS, fontSize: 30, color: C.gray, textAlign: "right", opacity: ease(f, [40, 52]) }}>
        research-desktop speed-up
      </div>

      <div style={{ position: "absolute", left: 150, bottom: 110, fontFamily: SERIF, fontStyle: "italic", fontSize: 26, color: C.gray, ...appear(f, 104) }}>
        * Vibes, not a measurement. See Table 1.
      </div>
      <div style={{ position: "absolute", right: 150, bottom: 110, fontFamily: MONO, fontSize: 22, color: C.gray, ...appear(f, 104) }}>
        Ubuntu · GNOME · MIT
      </div>
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- motivation

const Phone: React.FC<{ x: number; y: number; s?: number }> = ({ x, y, s = 1 }) => (
  <div style={{ position: "absolute", left: x, top: y, width: 112 * s, height: 206 * s, borderRadius: 22 * s, background: "#1d1d1f", padding: 7 * s, boxShadow: "0 10px 30px rgba(0,0,0,0.2)" }}>
    <div style={{ width: "100%", height: "100%", borderRadius: 16 * s, background: "linear-gradient(160deg,#8EC5FC,#E0C3FC)", overflow: "hidden", display: "grid", gridTemplateColumns: "1fr 1fr", gap: 3 * s, padding: 8 * s }}>
      {[0, 1, 2, 3, 4, 5].map((i) => (
        <div key={i} style={{ borderRadius: 3, background: `hsl(${(i * 53) % 360},45%,${55 + (i % 3) * 8}%)` }} />
      ))}
    </div>
  </div>
);

const Laptop: React.FC<{ x: number; y: number }> = ({ x, y }) => (
  <div style={{ position: "absolute", left: x, top: y }}>
    <div style={{ width: 250, height: 156, borderRadius: 12, background: "#2E3440", padding: 9, boxShadow: "0 10px 30px rgba(0,0,0,0.18)" }}>
      <div style={{ width: "100%", height: "100%", borderRadius: 5, background: "linear-gradient(135deg,#DDE7EE,#F7F9FA)", position: "relative" }}>
        <div style={{ position: "absolute", left: 14, top: 14, width: 70, height: 52, background: "white", borderRadius: 4, boxShadow: "0 1px 4px rgba(0,0,0,0.2)" }} />
        <div style={{ position: "absolute", left: 96, top: 30, width: 110, height: 70, background: C.term, borderRadius: 4 }} />
      </div>
    </div>
    <div style={{ width: 300, height: 14, marginLeft: -25, background: "#C5CBD3", borderRadius: "0 0 14px 14px" }} />
  </div>
);

const Server: React.FC<{ x: number; y: number }> = ({ x, y }) => (
  <div style={{ position: "absolute", left: x, top: y, width: 196, height: 262, borderRadius: 14, background: "#2E3440", padding: 12, boxShadow: "0 10px 30px rgba(0,0,0,0.2)", display: "flex", flexDirection: "column", gap: 10 }}>
    <div style={{ flex: 1.6, borderRadius: 6, background: C.term, fontFamily: MONO, fontSize: 15, color: C.termFg, padding: "8px 10px", lineHeight: 1.5 }}>
      <span style={{ color: C.prompt }}>$</span> claude
      <br />
      <span style={{ color: C.orange }}>&gt;</span> look at this
    </div>
    {[0, 1].map((i) => (
      <div key={i} style={{ flex: 1, borderRadius: 6, background: "#3B4252", display: "flex", alignItems: "center", padding: "0 12px", gap: 8 }}>
        <div style={{ width: 10, height: 10, borderRadius: 5, background: C.green }} />
        <div style={{ width: 10, height: 10, borderRadius: 5, background: "#6B7B7E" }} />
        <div style={{ flex: 1 }} />
        {[0, 1, 2, 3].map((k) => (
          <div key={k} style={{ width: 6, height: 26, background: "#4C566A", borderRadius: 2 }} />
        ))}
      </div>
    ))}
  </div>
);

const Label: React.FC<{ x: number; y: number; children: React.ReactNode; w?: number }> = ({ x, y, children, w = 250 }) => (
  <div style={{ position: "absolute", left: x, top: y, width: w, textAlign: "center", fontFamily: SANS, fontSize: 24, color: C.gray }}>
    {children}
  </div>
);

const STEPS = [
  "Send the photo to yourself",
  "Download it",
  "Convert HEIC → JPG",
  "scp it to gpu-box",
  "Work out the remote path",
  "Type it into the agent",
];

export const Motivation: React.FC = () => {
  const f = useCurrentFrame();
  const struck = ease(f, [186, 204]);
  const green = ease(f, [196, 226], [0, 1], Easing.out(Easing.cubic));
  return (
    <AbsoluteFill>
      <FrameTitle num="1">Motivation: your agent lives on the GPU box</FrameTitle>

      <div style={{ position: "absolute", left: 90, top: 168, width: 730, fontFamily: SANS, fontSize: 35, lineHeight: 1.35, color: C.teal }}>
        {[
          "Coding agents run over SSH on the GPU box.",
          "Your plots, screenshots and phone photos live on the laptop.",
          "Every hand-off costs six steps and a path you retype by hand.",
        ].map((t, i) => (
          <div key={t} style={{ display: "flex", gap: 18, marginBottom: 28, ...appear(f, 10 + i * 26) }}>
            <span style={{ color: C.orange }}>▸</span>
            <span>{t}</span>
          </div>
        ))}
      </div>

      {/* Figure 1 */}
      <div style={{ opacity: ease(f, [60, 76]) }}>
        <Phone x={960} y={170} />
        <Label x={891} y={386}>phone</Label>
        <Laptop x={890} y={560} />
        <Label x={890} y={742}>laptop</Label>
        <Server x={1610} y={350} />
        <Label x={1583} y={624}>gpu-box (SSH)</Label>
      </div>

      <svg style={{ position: "absolute", left: 0, top: 0 }} width={1920} height={1080}>
        <defs>
          <marker id="ar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
            <path d="M0 0 L10 5 L0 10 z" fill={C.red} />
          </marker>
          <marker id="ag" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
            <path d="M0 0 L10 5 L0 10 z" fill={C.green} />
          </marker>
        </defs>
        <g opacity={ease(f, [86, 100]) * (1 - 0.85 * struck)}>
          <path d="M1078 250 C 1130 250, 1150 205, 1196 205" stroke={C.red} strokeWidth={3} strokeDasharray="9 8" fill="none" markerEnd="url(#ar)" />
          <path d="M1500 590 C 1560 590, 1560 480, 1602 470" stroke={C.red} strokeWidth={3} strokeDasharray="9 8" fill="none" markerEnd="url(#ar)" />
        </g>
        <path d="M1150 630 C 1300 700, 1480 640, 1600 540" stroke={C.green} strokeWidth={7} fill="none" markerEnd="url(#ag)"
          pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - green} />
        <path d="M1078 300 C 1250 300, 1450 330, 1600 420" stroke={C.green} strokeWidth={7} fill="none" markerEnd="url(#ag)"
          pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - green} />
      </svg>

      {STEPS.map((s, i) => (
        <div key={s} style={{ position: "absolute", left: 1205, top: 176 + i * 70, opacity: (1 - 0.82 * struck) * ease(f, [92 + i * 13, 102 + i * 13]), transform: `scale(${0.85 + 0.15 * pop(f, 92 + i * 13)})`, transformOrigin: "left center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, border: `2px solid ${C.red}`, borderRadius: 30, padding: "6px 16px 6px 8px", background: "white", fontFamily: SANS, fontSize: 23, color: "#7a1020", position: "relative" }}>
            <span style={{ width: 30, height: 30, borderRadius: 15, background: C.red, color: "white", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 700, fontSize: 18 }}>{i + 1}</span>
            {s}
            <div style={{ position: "absolute", left: 8, right: 10, top: "50%", height: 2.5, background: C.red, transform: `scaleX(${struck})`, transformOrigin: "left" }} />
          </div>
        </div>
      ))}
      <div style={{ position: "absolute", left: 1235, top: 612, fontFamily: SANS, fontWeight: 700, fontSize: 34, color: C.red, opacity: (1 - struck) * ease(f, [170, 178]), transform: `scale(${pop(f, 170)})` }}>
        = 6 manual steps
      </div>
      <div style={{ position: "absolute", left: 1290, top: 690, fontFamily: SANS, fontWeight: 700, fontSize: 44, color: C.green, opacity: ease(f, [214, 222]), transform: `scale(${pop(f, 214)})` }}>
        1 drag
      </div>

      <div style={{ position: "absolute", left: 0, right: 0, top: 820, textAlign: "center", fontFamily: SERIF, fontSize: 40, color: C.teal, ...appear(f, 228) }}>
        <i>min</i>
        <sub style={{ fontSize: 22 }}>workflow</sub>
        &nbsp;𝔼[&thinsp;#steps&thinsp;]&nbsp;&nbsp;&nbsp;<span style={{ fontSize: 32 }}>s.t.</span>&nbsp;&nbsp;every path is valid where the agent runs
      </div>
      <Caption label="Figure 1:" y={930} f={f} start={100}>
        Getting a phone photo to an agent on the GPU box. Red: by hand. Green: with Research Tools.
      </Caption>
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- contributions

const Icon: React.FC<{ kind: number }> = ({ kind }) => {
  const s = { stroke: C.teal, strokeWidth: 4, fill: "none", strokeLinecap: "round", strokeLinejoin: "round" } as const;
  return (
    <svg width={110} height={90} viewBox="0 0 110 90">
      {kind === 0 && (
        <>
          <rect x={8} y={24} width={94} height={60} rx={8} fill={C.term} />
          <path d="M22 46 L32 54 L22 62" stroke={C.prompt} strokeWidth={4} fill="none" strokeLinecap="round" />
          <path d="M40 64 H58" stroke={C.termFg} strokeWidth={4} strokeLinecap="round" />
          <rect x={62} y={2} width={28} height={30} rx={4} fill="white" stroke={C.orange} strokeWidth={3} />
          <path d="M76 36 V48 M70 42 L76 48 L82 42" stroke={C.orange} strokeWidth={3.5} fill="none" strokeLinecap="round" />
        </>
      )}
      {kind === 1 && (
        <>
          <rect x={14} y={14} width={82} height={62} rx={4} {...s} strokeDasharray="10 7" />
          {[[14, 14], [96, 14], [14, 76], [96, 76]].map(([x, y]) => (
            <rect key={`${x}${y}`} x={x - 6} y={y - 6} width={12} height={12} fill="white" stroke={C.orange} strokeWidth={3} />
          ))}
          <circle cx={55} cy={45} r={13} fill={C.red} />
        </>
      )}
      {kind === 2 && (
        <>
          <rect x={10} y={8} width={42} height={76} rx={9} {...s} />
          <rect x={18} y={20} width={26} height={20} rx={3} fill={C.orange} />
          <path d="M60 46 H96 M86 36 L96 46 L86 56" {...s} stroke={C.orange} />
          <rect x={18} y={46} width={26} height={20} rx={3} fill="#9BB7D4" />
        </>
      )}
      {kind === 3 && (
        <>
          <rect x={10} y={8} width={70} height={76} rx={7} fill="white" stroke={C.teal} strokeWidth={3} />
          {[22, 38, 54, 70].map((y, i) => (
            <rect key={y} x={18} y={y - 5} width={54} height={10} rx={3} fill={i === 1 ? C.orange : "#C9D3D5"} />
          ))}
          <path d="M70 52 L70 84 L77 77 L82 88 L87 86 L82 75 L92 75 Z" fill="white" stroke="black" strokeWidth={2.5} strokeLinejoin="round" />
        </>
      )}
    </svg>
  );
};

const CARDS = [
  ["SSH drops", "Drop files on a terminal or VS Code logged in over SSH. They are copied there and the remote paths pasted.", "§3.1"],
  ["Advanced Screenshot", "Capture, annotate, pin, OCR and record the screen. Every capture is a thumbnail you can drag anywhere.", "§3.2"],
  ["Taildrop shelf", "Photos and videos from your phone arrive as PNG and MP4 in a shelf you drag from.", "§3.3"],
  ["Advanced Right Click", "48 batch actions in the Files menu: convert, resize, PDF, video, rename. All undoable.", "§3.4"],
];

export const Contributions: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill>
      <FrameTitle num="2">Contributions</FrameTitle>
      <div style={{ position: "absolute", left: 90, top: 160, fontFamily: SANS, fontSize: 38, color: C.teal, ...appear(f, 4) }}>
        Four tools, one <span style={{ fontFamily: MONO, fontSize: 34, background: "#EEF1F1", borderRadius: 8, padding: "2px 10px" }}>./install.sh</span>
      </div>
      {CARDS.map(([name, text, ref], i) => {
        const p = pop(f, 16 + i * 12, 16);
        return (
          <div key={name} style={{ position: "absolute", left: 90 + i * 440, top: 262, width: 410, height: 560, borderRadius: 20, background: "white", boxShadow: "0 14px 40px rgba(20,40,50,0.12), 0 0 0 1px rgba(0,0,0,0.05)", opacity: Math.min(1, p * 1.5), transform: `translateY(${(1 - p) * 40}px)`, overflow: "hidden" }}>
            <div style={{ height: 150, background: "#F1F4F4", display: "flex", alignItems: "center", justifyContent: "center" }}>
              <Icon kind={i} />
            </div>
            <div style={{ height: 6, background: C.orange, width: `${ease(f, [30 + i * 12, 50 + i * 12]) * 100}%` }} />
            <div style={{ padding: "26px 30px" }}>
              <div style={{ fontFamily: SANS, fontSize: 22, fontWeight: 600, color: C.orange, letterSpacing: 1.5 }}>C{i + 1}</div>
              <div style={{ fontFamily: SANS, fontSize: 36, fontWeight: 600, color: C.teal, margin: "6px 0 16px" }}>{name}</div>
              <div style={{ fontFamily: SANS, fontSize: 26, lineHeight: 1.4, color: "#45585C" }}>{text}</div>
            </div>
            <div style={{ position: "absolute", left: 30, bottom: 24, fontFamily: SERIF, fontStyle: "italic", fontSize: 24, color: C.gray }}>{ref}</div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};
