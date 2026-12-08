import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { C, MONO, SANS } from "../theme";
import {
  AgentBox, appear, AttnMap, Caption, Cursor, ease, FrameTitle, Keys, Note, Plot, pop,
  Prompt, Ripple, TermText, track, typed, VideoThumb, Win,
} from "../ui";

const Callout: React.FC<{ x: number; y: number; f: number; start: number; children: React.ReactNode }> = ({ x, y, f, start, children }) => (
  <div style={{ position: "absolute", left: x, top: y, width: 560, background: "white", borderLeft: `6px solid ${C.orange}`, borderRadius: 10, padding: "14px 20px", boxShadow: "0 6px 20px rgba(20,40,50,0.08)", fontFamily: SANS, fontSize: 24, lineHeight: 1.38, color: C.teal, ...appear(f, start) }}>
    {children}
  </div>
);

const Progress: React.FC<{ p: number }> = ({ p }) => (
  <span style={{ display: "inline-block", width: 180, height: 12, borderRadius: 6, background: "#F3D9BC", verticalAlign: "middle", marginLeft: 12, overflow: "hidden" }}>
    <span style={{ display: "block", width: `${p * 100}%`, height: "100%", background: C.orange }} />
  </span>
);

// ---------------------------------------------------------------- 3.1 SSH drops

const FILES: Array<[string, React.ReactNode]> = [
  ["loss_curve.png", <Plot key="a" w={180} h={135} kind="loss" />],
  ["attention_map.png", <AttnMap key="b" w={180} h={135} />],
  ["rollout.mp4", <VideoThumb key="c" w={180} h={135} dur="0:41" />],
];

export const SshDrops: React.FC = () => {
  const f = useCurrentFrame();
  const [cx, cy] = track(f, [
    [0, 700, 780], [76, 700, 780], [104, 210, 300], [116, 210, 300], [178, 1250, 410],
    [250, 1250, 410], [282, 1560, 610],
  ]);
  const pressed = f >= 112 && f < 182;
  const dragging = f >= 116 && f < 182;
  const glow = ease(f, [148, 158]) * ease(f, [244, 256], [1, 0]);
  const copy = ease(f, [188, 238]);
  const pasted = f >= 246;
  return (
    <AbsoluteFill>
      <FrameTitle num="3.1">SSH drops: files go where your agent is</FrameTitle>

      <Win x={90} y={150} w={660} h={500} title="plots">
        {FILES.map(([name, pic], i) => (
          <div key={name} style={{ position: "absolute", left: 30 + i * 205, top: 34, width: 180, textAlign: "center" }}>
            <div style={{ width: 180, height: 135, borderRadius: 8, overflow: "hidden", boxShadow: "0 0 0 1px #DDD", opacity: i === 0 && dragging ? 0.5 : 1, outline: i === 0 && f >= 104 && f < 190 ? `3px solid ${C.blue}` : "none" }}>
              {pic}
            </div>
            <div style={{ fontFamily: SANS, fontSize: 19, marginTop: 10, background: i === 0 && f >= 104 && f < 190 ? C.blue : "transparent", color: i === 0 && f >= 104 && f < 190 ? "white" : "#333", borderRadius: 6, padding: "1px 4px" }}>
              {name}
            </div>
          </div>
        ))}
        <div style={{ position: "absolute", left: 30, bottom: 26, fontFamily: SANS, fontSize: 20, color: "#888" }}>
          ~/plots on the laptop
        </div>
      </Win>

      <Win x={820} y={150} w={1010} h={500} title="me@gpu-box: ~/project" dark glow={glow}>
        <TermText>
          <div><Prompt />python train.py --run 7</div>
          <div style={{ color: "#9DA3BE" }}>step 38000 | loss 0.414 | 3.1 it/s</div>
          <div style={{ color: "#9DA3BE" }}>step 40000 | loss <span style={{ color: "#FF7B72" }}>0.731 ▲</span> | 3.1 it/s</div>
          <div><Prompt />claude</div>
          <div style={{ color: "#9DA3BE" }}>✻ Agent ready in ~/project</div>
          <AgentBox f={f} caret>
            {typed("why does the loss spike at step 40k? ", f, 14, 0.62)}
            {pasted && (
              <span style={{ color: C.orange, background: `rgba(235,129,27,${ease(f, [246, 300], [0.32, 0])})`, borderRadius: 4 }}>
                /home/me/incoming/loss_curve.png
              </span>
            )}
          </AgentBox>
        </TermText>
      </Win>

      {f >= 186 && (
        <Note x={820} y={670} w={1010} style={{ opacity: ease(f, [186, 194]) }}>
          under the hood: advanced-sshdrop runs <span style={{ fontFamily: MONO, fontStyle: "normal", fontSize: 21 }}>rsync loss_curve.png gpu-box:~/incoming/</span>
          {copy < 1 ? <Progress p={copy} /> : <span style={{ color: C.green, fontStyle: "normal", fontWeight: 600 }}>&nbsp; ✓ then pastes the remote path</span>}
        </Note>
      )}

      {dragging && (
        <div style={{ position: "absolute", left: cx - 70, top: cy - 52, width: 150, height: 112, borderRadius: 8, overflow: "hidden", opacity: 0.88, transform: "rotate(-4deg)", boxShadow: "0 14px 30px rgba(0,0,0,0.3)", zIndex: 90 }}>
          <Plot w={150} h={112} kind="loss" />
        </div>
      )}
      {f >= 150 && f < 182 && (
        <div style={{ position: "absolute", left: cx + 30, top: cy + 66, fontFamily: MONO, fontSize: 18, color: "white", background: C.teal, borderRadius: 8, padding: "5px 12px", zIndex: 95, opacity: ease(f, [150, 156]) }}>
          XdndProxy → advanced-sshdrop
        </div>
      )}
      <Ripple x={1250} y={410} f={f} at={182} />
      <Cursor x={cx} y={cy} pressed={pressed} />

      <Callout x={90} y={772} f={f} start={262}>
        Every terminal and VS Code window gets an <b>XdndProxy</b>, so drops on it pass through the service first.
      </Callout>
      <Callout x={680} y={772} f={f} start={274}>
        <b>rsync</b> reuses your open SSH connection (ControlMaster). No passwords.
      </Callout>
      <Callout x={1270} y={772} f={f} start={286}>
        Several files paste <b>every</b> path. Hold <b>Ctrl</b> to paste the local paths instead.
      </Callout>
      <Caption label="Figure 2:" y={935} f={f} start={40}>
        A local plot dropped on a terminal logged in to gpu-box. The agent gets a path that exists on gpu-box.
      </Caption>
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- 3.2 Screenshots

const QACard: React.FC<{ x: number; y: number; children: React.ReactNode; hover?: number }> = ({ x, y, children, hover = 0 }) => (
  <div style={{ position: "absolute", left: x, top: y, width: 300, height: 215, borderRadius: 14, overflow: "hidden", border: "3px solid white", boxShadow: "0 16px 40px rgba(0,0,0,0.45)", zIndex: 30 }}>
    {children}
    {hover > 0 && (
      <div style={{ position: "absolute", inset: 0, background: `rgba(10,15,20,${0.45 * hover})`, display: "flex", alignItems: "center", justifyContent: "center", gap: 12, opacity: hover }}>
        {["Copy", "Save"].map((b) => (
          <span key={b} style={{ fontFamily: SANS, fontWeight: 600, fontSize: 21, background: "rgba(255,255,255,0.92)", color: C.teal, borderRadius: 18, padding: "6px 18px" }}>{b}</span>
        ))}
        {["✕", "📌", "✎", "🗑"].map((g, i) => (
          <span key={g} style={{ position: "absolute", left: i % 2 ? undefined : 8, right: i % 2 ? 8 : undefined, top: i < 2 ? 8 : undefined, bottom: i < 2 ? undefined : 8, width: 30, height: 30, borderRadius: 15, background: "rgba(255,255,255,0.9)", fontSize: 15, display: "flex", alignItems: "center", justifyContent: "center" }}>{g}</span>
        ))}
      </div>
    )}
  </div>
);

const FEATURES = ["Area", "Window", "Fullscreen", "All-In-One", "Self-timer", "OCR → clipboard", "Annotate", "Pin to screen", "Recent shelf", "MP4 recording"];

export const Screenshots: React.FC = () => {
  const f = useCurrentFrame();
  // stage-local coordinates (the stage is the desktop at 90,140)
  const sel0: [number, number] = [880, 105];
  const crossKeys: Array<[number, number, number]> = [[0, 700, 640], [20, 700, 640], [44, 880, 105], [48, 880, 105], [100, 1480, 535]];
  const [xx, xy] = track(f, crossKeys);
  const [ax, ay] = track(f, [
    [104, 1480, 535], [134, 180, 560], [148, 180, 560], [158, 1000, 430], [178, 1078, 268],
    [200, 1150, 640], [262, 1150, 640], [282, 800, 572],
  ]);
  const cross = f >= 18 && f < 104;
  const dim = ease(f, [18, 26]) * (f < 104 ? 1 : 0);
  const selecting = f >= 48 && f < 104;
  const selX1 = Math.min(sel0[0], xx), selY1 = Math.min(sel0[1], xy);
  const selW = Math.abs(xx - sel0[0]), selH = Math.abs(xy - sel0[1]);
  const flash = f >= 104 && f <= 118 ? interpolate(f, [104, 107, 118], [0, 0.75, 0]) : 0;
  const cardX = ease(f, [110, 124], [-340, 30]);
  const hover = f >= 136 && f < 150 ? ease(f, [136, 140]) : 0;
  const editor = ease(f, [148, 156]) * ease(f, [204, 212], [1, 0]);
  const arrowP = ease(f, [158, 178]);
  const rec = f >= 222 && f < 288;
  const secs = Math.floor(Math.max(0, f - 222) / 30);
  const growA = f < 222 ? 0.55 : ease(f, [222, 286], [0.55, 1]);
  const vcard = ease(f, [292, 306], [-340, 30]);

  return (
    <AbsoluteFill>
      <FrameTitle num="3.2">Advanced Screenshot: capture, annotate, record, drag</FrameTitle>
      <div style={{ position: "absolute", left: 90, top: 140, width: 1740, height: 700, borderRadius: 16, overflow: "hidden", background: "linear-gradient(135deg,#2C5364,#203A43 55%,#0F2027)" }}>
        <Win x={240} y={40} w={1260} h={540} title="Training dashboard · run 7">
          <div style={{ position: "absolute", left: 30, top: 25, boxShadow: "0 0 0 1px #E3E7E8" }}>
            <Plot w={580} h={410} kind="loss" title="train/loss" progress={growA} />
          </div>
          <div style={{ position: "absolute", left: 650, top: 25, boxShadow: "0 0 0 1px #E3E7E8" }}>
            <Plot w={580} h={410} kind="reward" title="eval/reward" />
          </div>
        </Win>

        {/* capture overlay: dim everything except the selection */}
        {dim > 0 && (
          <>
            {selecting ? (
              <>
                <div style={{ position: "absolute", left: 0, top: 0, width: 1740, height: selY1, background: `rgba(0,0,0,${0.45 * dim})`, zIndex: 50 }} />
                <div style={{ position: "absolute", left: 0, top: selY1 + selH, width: 1740, bottom: 0, background: `rgba(0,0,0,${0.45 * dim})`, zIndex: 50 }} />
                <div style={{ position: "absolute", left: 0, top: selY1, width: selX1, height: selH, background: `rgba(0,0,0,${0.45 * dim})`, zIndex: 50 }} />
                <div style={{ position: "absolute", left: selX1 + selW, top: selY1, right: 0, height: selH, background: `rgba(0,0,0,${0.45 * dim})`, zIndex: 50 }} />
                <div style={{ position: "absolute", left: selX1, top: selY1, width: selW, height: selH, border: "2px solid white", zIndex: 51 }} />
                <div style={{ position: "absolute", left: selX1 + selW - 150, top: selY1 + selH + 12, fontFamily: SANS, fontWeight: 600, fontSize: 22, color: "white", background: "rgba(0,0,0,0.75)", borderRadius: 8, padding: "3px 12px", zIndex: 52, fontVariantNumeric: "tabular-nums" }}>
                  {Math.round(selW)} × {Math.round(selH)}
                </div>
              </>
            ) : (
              <div style={{ position: "absolute", inset: 0, background: `rgba(0,0,0,${0.45 * dim})`, zIndex: 50 }} />
            )}
            {/* magnifier */}
            <div style={{ position: "absolute", left: xx + 30, top: xy + 30, width: 132, height: 132, borderRadius: 66, border: "3px solid white", overflow: "hidden", zIndex: 55, boxShadow: "0 6px 18px rgba(0,0,0,0.5)", background: "white", backgroundImage: "linear-gradient(#ccd 1px, transparent 1px), linear-gradient(90deg, #ccd 1px, transparent 1px)", backgroundSize: "12px 12px" }}>
              <div style={{ position: "absolute", left: 60, top: 0, width: 12, height: 132, background: "rgba(53,132,228,0.35)" }} />
              <div style={{ position: "absolute", top: 60, left: 0, height: 12, width: 132, background: "rgba(53,132,228,0.35)" }} />
            </div>
            <div style={{ position: "absolute", left: xx + 30, top: xy + 168, width: 132, textAlign: "center", fontFamily: MONO, fontSize: 16, color: "white", background: "rgba(0,0,0,0.7)", borderRadius: 6, zIndex: 55 }}>
              {Math.round(xx + 90)}, {Math.round(xy + 140)}
            </div>
          </>
        )}
        <div style={{ position: "absolute", inset: 0, background: "white", opacity: flash, zIndex: 70 }} />

        {/* annotate */}
        {editor > 0 && (
          <div style={{ opacity: editor, transform: `scale(${0.96 + 0.04 * editor})`, position: "absolute", inset: 0, zIndex: 60 }}>
            <Win x={430} y={60} w={880} h={590} title="Annotate">
              <div style={{ height: 56, background: "#F6F6F6", borderBottom: "1px solid #DDD", display: "flex", alignItems: "center", gap: 6, padding: "0 16px", fontFamily: SANS, fontSize: 22, color: "#444" }}>
                {["↗", "▭", "◯", "╱", "T", "✎", "▒", "①", "◐", "⌗"].map((t, i) => (
                  <span key={t} style={{ width: 42, height: 40, borderRadius: 8, display: "flex", alignItems: "center", justifyContent: "center", background: i === 0 ? C.blue : "transparent", color: i === 0 ? "white" : "#444" }}>{t}</span>
                ))}
                <span style={{ flex: 1 }} />
                {["#D7263D", "#EB811B", "#14B03D", "#3584E4"].map((c, i) => (
                  <span key={c} style={{ width: 24, height: 24, borderRadius: 12, background: c, boxShadow: i === 0 ? `0 0 0 3px white, 0 0 0 5px ${c}` : "none", marginLeft: 6 }} />
                ))}
              </div>
              <div style={{ position: "absolute", left: 90, top: 76 }}>
                <Plot w={700} h={420} kind="reward" title="eval/reward" />
              </div>
            </Win>
            <svg style={{ position: "absolute", left: 0, top: 0, zIndex: 61 }} width={1740} height={700}>
              <defs>
                <marker id="ah" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto">
                  <path d="M0 0 L10 5 L0 10 z" fill={C.red} />
                </marker>
              </defs>
              <path d={`M1000 430 L${1000 + 78 * arrowP} ${430 - 162 * arrowP}`} stroke={C.red} strokeWidth={8} strokeLinecap="round" markerEnd={arrowP > 0.15 ? "url(#ah)" : undefined} />
            </svg>
            <div style={{ position: "absolute", left: 880, top: 440, zIndex: 62, fontFamily: SANS, fontWeight: 700, fontSize: 36, color: C.red, WebkitTextStroke: "1px white", opacity: ease(f, [180, 186]), transform: `scale(${pop(f, 180)})` }}>
              plateau?
            </div>
            <div style={{ position: "absolute", left: 640, top: 380, zIndex: 62, width: 46, height: 46, borderRadius: 23, background: C.orange, color: "white", fontFamily: SANS, fontWeight: 700, fontSize: 26, display: "flex", alignItems: "center", justifyContent: "center", transform: `scale(${pop(f, 190)})` }}>
              1
            </div>
          </div>
        )}

        {/* recording */}
        {rec && (
          <>
            <div style={{ position: "absolute", left: 254, top: 99, width: 612, height: 442, border: `4px solid ${C.red}`, borderRadius: 4, zIndex: 45, opacity: ease(f, [222, 226]) }} />
            <div style={{ position: "absolute", left: 560, top: 552, height: 48, display: "flex", alignItems: "center", gap: 16, padding: "0 18px", borderRadius: 24, background: "rgba(20,22,30,0.92)", fontFamily: SANS, fontSize: 21, color: "white", zIndex: 46, opacity: ease(f, [222, 228]) }}>
              <span style={{ width: 14, height: 14, borderRadius: 7, background: C.red, opacity: Math.floor(f / 12) % 2 ? 0.35 : 1 }} />
              <span style={{ fontVariantNumeric: "tabular-nums" }}>0:0{secs}</span>
              <span style={{ fontWeight: 600 }}>■ Stop</span>
              <span style={{ color: "#AAB" }}>Discard</span>
            </div>
          </>
        )}
        <Ripple x={800} y={572} f={f} at={286} color={C.red} />

        {/* Quick Access cards */}
        {f >= 110 && (
          <QACard x={cardX} y={470} hover={hover}>
            <Plot w={294} h={209} kind="reward" title="eval/reward" />
          </QACard>
        )}
        {f >= 292 && (
          <QACard x={vcard} y={240}>
            <div style={{ position: "relative", width: 294, height: 209 }}>
              <div style={{ opacity: 0.85 }}><Plot w={294} h={209} kind="loss" title="train/loss" /></div>
              <div style={{ position: "absolute", left: "50%", top: "50%", width: 64, height: 64, transform: "translate(-50%,-50%)", borderRadius: 32, background: "rgba(0,0,0,0.6)", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <svg width={26} height={26} viewBox="0 0 10 10"><path d="M2 1 L9 5 L2 9 Z" fill="white" /></svg>
              </div>
              <div style={{ position: "absolute", right: 8, bottom: 6, fontFamily: SANS, fontSize: 16, color: "white", background: "rgba(0,0,0,0.6)", borderRadius: 5, padding: "0 6px" }}>0:02 · MP4</div>
            </div>
          </QACard>
        )}

        <Keys keys={["Print"]} x={870} y={606} f={f} start={10} end={72} />
        <Keys keys={["Ctrl", "Print"]} x={870} y={606} f={f} start={212} end={262} />
        <Cursor x={cross ? xx : ax} y={cross ? xy : ay} cross={cross} pressed={(f >= 48 && f < 104) || (f >= 146 && f < 150) || (f >= 158 && f < 178) || (f >= 284 && f < 288)} />
      </div>

      <div style={{ position: "absolute", left: 90, right: 90, top: 862, display: "flex", flexWrap: "wrap", gap: 12, justifyContent: "center" }}>
        {FEATURES.map((t, i) => (
          <span key={t} style={{ fontFamily: SANS, fontSize: 22, color: C.teal, background: "#EEF1F1", borderRadius: 20, padding: "6px 16px", ...appear(f, 40 + i * 5, 10, 10) }}>{t}</span>
        ))}
      </div>
      <Caption label="Figure 3:" y={928} f={f} start={30}>
        Print captures an area; Ctrl+Print records it to MP4. Each capture becomes a thumbnail to annotate, pin or drag anywhere.
      </Caption>
    </AbsoluteFill>
  );
};
