import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { C, MONO, SANS } from "../theme";
import {
  AgentBox, appear, Caption, Cursor, ease, FrameTitle, Note, Photo, pop, Prompt, Ripple,
  Robot, TermText, track, typed, VideoThumb, Whiteboard, Win,
} from "../ui";

// ---------------------------------------------------------------- 3.3 Taildrop shelf

const SHOTS: Array<{ name: string; conv: string; pic: (w: number, h: number) => React.ReactNode }> = [
  { name: "IMG_4012.png", conv: "HEIC → PNG", pic: (w, h) => <Whiteboard w={w} h={h} /> },
  { name: "IMG_4013.png", conv: "HEIC → PNG", pic: (w, h) => <div style={{ width: w, height: h, position: "relative", overflow: "hidden" }}><Robot w={w} h={h} /></div> },
  { name: "IMG_4014.mp4", conv: "MOV → MP4", pic: (w, h) => <VideoThumb w={w} h={h} dur="0:09" /> },
];

const TILE = (i: number): [number, number] => [1318 + i * 162, 548]; // absolute, 150×150

const AppIcon: React.FC<{ label: string; bg: string; hi?: boolean; children?: React.ReactNode }> = ({ label, bg, hi, children }) => (
  <div style={{ width: 66, textAlign: "center", fontFamily: SANS, fontSize: 13, color: "#333" }}>
    <div style={{ width: 60, height: 60, margin: "0 auto 6px", borderRadius: 15, background: bg, boxShadow: hi ? `0 0 0 4px ${C.orange}` : "none", display: "flex", alignItems: "center", justifyContent: "center" }}>
      {children}
    </div>
    {label}
  </div>
);

export const Taildrop: React.FC = () => {
  const f = useCurrentFrame();
  const sheet = ease(f, [24, 40]) * ease(f, [76, 88], [1, 0]);
  const picked = f >= 58;
  const shelf = pop(f, 92, 14) * ease(f, [298, 310], [1, 0]);
  const [cx, cy] = track(f, [
    [130, 1200, 860], [146, 1798, 778], [148, 1798, 778], [176, 1305, 536], [182, 1305, 536],
    [196, 1555, 623], [202, 1555, 623], [240, 930, 365], [262, 930, 365], [290, 1150, 640],
  ]);
  const boxing = f >= 148 && f < 178;
  const bx = Math.min(1798, cx), by = Math.min(778, cy), bw = Math.abs(cx - 1798), bh = Math.abs(cy - 778);
  const selected = (i: number) => {
    if (f < 150) return false;
    if (!boxing) return f >= 178;
    const [tx, ty] = TILE(i);
    return tx < bx + bw && tx + 150 > bx && ty < by + bh && ty + 150 > by;
  };
  const dragging = f >= 202 && f < 242;
  const glow = ease(f, [222, 230]) * ease(f, [272, 284], [1, 0]);
  const sent = f >= 262;
  return (
    <AbsoluteFill>
      <FrameTitle num="3.3">Taildrop shelf: from your phone to the GPU box</FrameTitle>

      {/* phone */}
      <div style={{ position: "absolute", left: 110, top: 150, width: 330, height: 660, borderRadius: 52, background: "#111", padding: 12, boxShadow: "0 20px 50px rgba(0,0,0,0.25)" }}>
        <div style={{ width: "100%", height: "100%", borderRadius: 42, background: "white", overflow: "hidden", position: "relative" }}>
          <div style={{ display: "flex", justifyContent: "space-between", padding: "14px 30px 0", fontFamily: SANS, fontWeight: 600, fontSize: 16 }}>
            <span>9:41</span><span>●●●</span>
          </div>
          <div style={{ fontFamily: SANS, fontWeight: 700, fontSize: 28, padding: "14px 18px 10px" }}>Recents</div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 96px)", gap: 4, padding: "0 9px" }}>
            {Array.from({ length: 12 }).map((_, i) => (
              <div key={i} style={{ width: 96, height: 96, position: "relative", overflow: "hidden" }}>
                {i < 3 ? SHOTS[i].pic(96, 96) : <Photo w={96} h={96} seed={i + 3} />}
                {i < 3 && (
                  <div style={{ position: "absolute", right: 5, bottom: 5, width: 22, height: 22, borderRadius: 11, background: C.blue, border: "2px solid white", color: "white", fontSize: 13, display: "flex", alignItems: "center", justifyContent: "center" }}>✓</div>
                )}
              </div>
            ))}
          </div>
          {/* share sheet */}
          <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 300, borderRadius: "22px 22px 0 0", background: "#F2F2F7", transform: `translateY(${(1 - sheet) * 320}px)`, boxShadow: "0 -6px 20px rgba(0,0,0,0.15)", padding: "18px 18px" }}>
            <div style={{ fontFamily: SANS, fontWeight: 600, fontSize: 19, marginBottom: 18 }}>3 Photos Selected</div>
            {!picked ? (
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <AppIcon label="Messages" bg="#34C759" />
                <AppIcon label="Mail" bg="#0A84FF" />
                <AppIcon label="Tailscale" bg="#1F1F1F" hi={f >= 46}>
                  <svg width={34} height={34} viewBox="0 0 30 30">
                    {[0, 1, 2].flatMap((r) => [0, 1, 2].map((c) => (
                      <circle key={`${r}${c}`} cx={5 + c * 10} cy={5 + r * 10} r={3.4} fill="white" opacity={r === 1 || (r === 2 && c === 1) ? 1 : 0.35} />
                    )))}
                  </svg>
                </AppIcon>
                <AppIcon label="Notes" bg="#FFD60A" />
              </div>
            ) : (
              <div style={{ fontFamily: SANS, fontSize: 19 }}>
                <div style={{ color: "#888", marginBottom: 8 }}>Send to</div>
                {["laptop", "desktop"].map((d, i) => (
                  <div key={d} style={{ background: i === 0 && f >= 66 ? "#DCE9FB" : "white", borderRadius: 12, padding: "12px 14px", marginBottom: 8, display: "flex", justifyContent: "space-between" }}>
                    <span>💻 {d}</span>{i === 0 && f >= 70 && <span style={{ color: C.blue }}>Sending…</span>}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
      <Ripple x={358} y={598} f={f} at={46} color={C.blue} />
      <Ripple x={260} y={668} f={f} at={66} color={C.blue} />

      {/* desktop */}
      <div style={{ position: "absolute", left: 500, top: 150, width: 1330, height: 660, borderRadius: 16, overflow: "hidden", background: "linear-gradient(135deg,#2C5364,#203A43 55%,#0F2027)" }} />
      <Win x={540} y={190} w={800} h={330} title="me@gpu-box: ~/project" dark glow={glow}>
        <TermText size={21}>
          <div><Prompt />claude</div>
          <AgentBox f={f} caret>
            {typed("compare these runs: ", f, 8, 0.5)}
            {sent && (
              <span style={{ color: C.orange, background: `rgba(235,129,27,${ease(f, [262, 310], [0.32, 0])})`, borderRadius: 4 }}>
                /home/me/incoming/IMG_4012.png /home/me/incoming/IMG_4013.png /home/me/incoming/IMG_4014.mp4
              </span>
            )}
          </AgentBox>
        </TermText>
      </Win>

      {shelf > 0 && (
        <div style={{ position: "absolute", left: 0, top: 0, width: 1920, height: 1080, transform: `scale(${0.9 + 0.1 * Math.min(1, shelf)})`, transformOrigin: "1810px 790px", opacity: Math.min(1, shelf) }}>
          <Win x={1300} y={480} w={510} h={310} title="From phone">
            <div style={{ position: "absolute", left: 18, bottom: 16, display: "flex", gap: 14, fontFamily: SANS, fontSize: 17 }}>
              <span style={{ background: "#EEE", borderRadius: 8, padding: "4px 12px" }}>Copy paths</span>
              <span style={{ background: "#EEE", borderRadius: 8, padding: "4px 12px" }}>SSH folders ▾</span>
            </div>
          </Win>
          {SHOTS.map((s, i) => {
            const land = 112 + i * 8;
            if (f < land) return null;
            const [tx, ty] = TILE(i);
            const sel = selected(i);
            return (
              <div key={s.name} style={{ position: "absolute", left: tx, top: ty, width: 150 }}>
                <div style={{ width: 150, height: 150, borderRadius: 10, overflow: "hidden", position: "relative", boxShadow: sel ? `0 0 0 4px ${C.blue}` : "0 0 0 1px #DDD", opacity: sent ? 0.4 : dragging && sel ? 0.55 : 1, transform: `scale(${pop(f, land, 10)})` }}>
                  {s.pic(150, 150)}
                </div>
                {sel && !sent && <div style={{ position: "absolute", right: 6, top: 6, width: 26, height: 26, borderRadius: 13, background: C.blue, color: "white", fontSize: 15, display: "flex", alignItems: "center", justifyContent: "center" }}>✓</div>}
                {f < land + 22 && (
                  <div style={{ position: "absolute", left: 10, top: 112, fontFamily: SANS, fontWeight: 600, fontSize: 15, color: "white", background: C.orange, borderRadius: 10, padding: "2px 9px", opacity: ease(f, [land + 14, land + 22], [1, 0]) }}>{s.conv}</div>
                )}
                {sent && <div style={{ position: "absolute", left: 44, top: 60, fontFamily: SANS, fontWeight: 600, fontSize: 17, color: "white", background: "rgba(0,0,0,0.72)", borderRadius: 12, padding: "2px 12px" }}>Sent</div>}
                <div style={{ fontFamily: SANS, fontSize: 15, color: "#333", textAlign: "center", marginTop: 4 }}>{s.name}</div>
              </div>
            );
          })}
        </div>
      )}

      {/* photos flying from the phone */}
      {SHOTS.map((s, i) => {
        const t0 = 84 + i * 8;
        if (f < t0 || f >= t0 + 28) return null;
        const [tx, ty] = TILE(i);
        const sx = 132 + i * 100, sy = 300;
        const t = ease(f, [t0, t0 + 28]);
        const x = interpolate(t, [0, 1], [sx, tx]);
        const y = interpolate(t, [0, 1], [sy, ty]) - Math.sin(t * Math.PI) * 180;
        const sz = interpolate(t, [0, 1], [96, 150]);
        return (
          <div key={s.name} style={{ position: "absolute", left: x, top: y, width: sz, height: sz, borderRadius: 10, overflow: "hidden", boxShadow: "0 12px 30px rgba(0,0,0,0.35)", zIndex: 80 }}>
            {s.pic(sz, sz)}
          </div>
        );
      })}

      {boxing && (
        <div style={{ position: "absolute", left: bx, top: by, width: bw, height: bh, border: `1.5px solid ${C.blue}`, background: "rgba(53,132,228,0.2)", zIndex: 85 }} />
      )}
      {dragging && (
        <div style={{ position: "absolute", left: cx - 60, top: cy - 50, zIndex: 90 }}>
          {[2, 1, 0].map((i) => (
            <div key={i} style={{ position: "absolute", left: i * 10, top: i * 8, width: 110, height: 110, borderRadius: 10, overflow: "hidden", boxShadow: "0 10px 24px rgba(0,0,0,0.35)", transform: `rotate(${(i - 1) * 5}deg)` }}>
              {SHOTS[i].pic(110, 110)}
            </div>
          ))}
          <div style={{ position: "absolute", left: 118, top: -8, width: 34, height: 34, borderRadius: 17, background: C.red, color: "white", fontFamily: SANS, fontWeight: 700, fontSize: 19, display: "flex", alignItems: "center", justifyContent: "center" }}>3</div>
        </div>
      )}
      {f >= 244 && (
        <Note x={540} y={532} w={740} style={{ opacity: ease(f, [244, 250]) * ease(f, [300, 310], [1, 0]) }}>
          SSH drops copy all three to <span style={{ fontFamily: MONO, fontStyle: "normal", fontSize: 21 }}>gpu-box:~/incoming/</span>, then paste every path
        </Note>
      )}
      <Ripple x={930} y={365} f={f} at={242} />
      {f >= 130 && <Cursor x={cx} y={cy} pressed={boxing || (f >= 198 && f < 242)} />}

      <Caption label="Figure 4:" y={850} f={f} start={30}>
        Photos shared with Tailscale arrive converted (HEIC → PNG, MOV → MP4) in a shelf that never takes the focus.
        Select like in Files, drag anywhere; the shelf hides once everything is sent.
      </Caption>
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- 3.4 Advanced Right Click

const MENU: Array<string | null> = ["Open With Image Viewer", "Open With…", null, "Cut", "Copy", "Move to Trash", null, "Advanced Right Click", "Properties"];
const SUB: Array<string | null> = ["Convert to JPEG (16 images)", "Convert to PNG (16 images)", null, "Images", "Documents", "Video & Audio", "Files", "Copy", null, "Settings…"];
const ARROWS = new Set(["Advanced Right Click", "Images", "Documents", "Video & Audio", "Files"]);

const Menu: React.FC<{ x: number; y: number; w: number; items: Array<string | null>; hi?: string; f: number; at: number; dimmed?: string[] }> = ({ x, y, w, items, hi, f, at, dimmed = [] }) => (
  <div style={{ position: "absolute", left: x, top: y, width: w, background: "white", borderRadius: 12, padding: "8px 6px", boxShadow: "0 14px 40px rgba(0,0,0,0.28), 0 0 0 1px rgba(0,0,0,0.08)", fontFamily: SANS, fontSize: 21, color: "#222", zIndex: 70, opacity: ease(f, [at, at + 4]), transform: `scale(${0.96 + 0.04 * ease(f, [at, at + 6])})`, transformOrigin: "top left" }}>
    {items.map((it, i) =>
      it === null ? (
        <div key={`sep${i}`} style={{ height: 1, background: "#E2E2E2", margin: "6px 8px" }} />
      ) : (
        <div key={it} style={{ height: 44, display: "flex", alignItems: "center", padding: "0 14px", borderRadius: 8, background: it === hi ? C.blue : "transparent", color: it === hi ? "white" : dimmed.includes(it) ? "#999" : "#222", fontWeight: it === "Advanced Right Click" || it.startsWith("Convert") ? 500 : 400 }}>
          <span style={{ flex: 1 }}>{it}</span>
          {(ARROWS.has(it) || (it === "Copy" && items === SUB)) && <span>›</span>}
        </div>
      ),
    )}
  </div>
);

const CATS: Array<[string, string[]]> = [
  ["Images", ["JPEG", "PNG", "WebP", "HEIC", "AVIF", "Resize", "Rotate", "Strip metadata", "Shrink to size", "Contact sheet"]],
  ["Documents", ["Combine into PDF", "Office → PDF", "Split", "Extract pages", "Compress", "Pages → images"]],
  ["Video & Audio", ["→ MP4", "Compress", "GIF", "Trim", "Extract audio", "→ MP3"]],
  ["Files & Folders", ["Batch rename", "ZIP each", "Checksums", "Duplicates", "Largest files", "By month"]],
];

export const RightClick: React.FC = () => {
  const f = useCurrentFrame();
  const [cx, cy] = track(f, [[0, 900, 900], [30, 470, 430], [44, 470, 430], [62, 600, 712], [70, 600, 712], [96, 930, 452], [130, 930, 452], [160, 1060, 560]]);
  const menus = f >= 42 && f < 102;
  return (
    <AbsoluteFill>
      <FrameTitle num="3.4">Advanced Right Click: 48 batch actions, one menu</FrameTitle>

      <Win x={90} y={150} w={1000} h={690} title="iPhone photos">
        {Array.from({ length: 16 }).map((_, i) => {
          const r = Math.floor(i / 4), c = i % 4;
          const flip = 106 + r * 9 + c * 2;
          const sx = Math.abs(interpolate(f, [flip, flip + 4, flip + 8], [1, 0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }));
          const done = f >= flip + 4;
          return (
            <div key={i} style={{ position: "absolute", left: 30 + c * 240, top: 20 + r * 160, width: 200, height: 148, borderRadius: 12, background: "rgba(53,132,228,0.16)", textAlign: "center" }}>
              <div style={{ width: 110, height: 84, margin: "12px auto 0", borderRadius: 6, overflow: "hidden", position: "relative", transform: `scaleX(${sx})`, boxShadow: "0 2px 6px rgba(0,0,0,0.2)" }}>
                <Photo w={110} h={84} seed={i} />
                <span style={{ position: "absolute", right: 3, bottom: 3, fontFamily: SANS, fontWeight: 700, fontSize: 12, color: "white", background: done ? C.orange : "#8E44AD", borderRadius: 4, padding: "0 5px" }}>
                  {done ? "JPG" : "HEIC"}
                </span>
              </div>
              <div style={{ fontFamily: SANS, fontSize: 17, color: "white", background: C.blue, display: "inline-block", borderRadius: 6, padding: "1px 8px", marginTop: 10 }}>
                IMG_{String(4020 + i).padStart(4, "0")}.{done ? "jpg" : "HEIC"}
              </div>
            </div>
          );
        })}
      </Win>

      {menus && <Menu x={476} y={436} w={340} items={MENU} hi={f >= 62 ? "Advanced Right Click" : undefined} f={f} at={42} />}
      {menus && f >= 70 && <Menu x={818} y={420} w={420} items={SUB} hi={f >= 90 ? "Convert to JPEG (16 images)" : undefined} f={f} at={70} />}
      <Ripple x={470} y={430} f={f} at={40} color={C.blue} />
      <Ripple x={930} y={452} f={f} at={100} />

      {f >= 148 && (
        <div style={{ position: "absolute", left: 250, top: 124, width: 680, background: "white", borderRadius: 16, padding: "16px 20px", boxShadow: "0 16px 40px rgba(0,0,0,0.25)", display: "flex", gap: 16, zIndex: 80, ...appear(f, 148, 10, -20) }}>
          <div style={{ width: 52, height: 52, borderRadius: 12, background: C.orange, flexShrink: 0, display: "flex", alignItems: "center", justifyContent: "center", color: "white", fontSize: 28 }}>✓</div>
          <div style={{ fontFamily: SANS }}>
            <div style={{ fontWeight: 600, fontSize: 23, color: "#222" }}>Converted 16 images to JPEG</div>
            <div style={{ fontSize: 19, color: "#555", marginTop: 4 }}>The originals were replaced. Use “Undo last action” to get them back.</div>
          </div>
        </div>
      )}
      <Cursor x={cx} y={cy} pressed={(f >= 38 && f < 44) || (f >= 98 && f < 102)} />

      <div style={{ position: "absolute", left: 1150, top: 150, width: 680 }}>
        <div style={{ fontFamily: SANS, fontWeight: 600, fontSize: 34, color: C.teal, marginBottom: 14, ...appear(f, 110) }}>Also in the menu</div>
        {CATS.map(([cat, items], k) => (
          <div key={cat} style={{ marginBottom: 20, ...appear(f, 122 + k * 16) }}>
            <div style={{ fontFamily: SANS, fontWeight: 600, fontSize: 24, color: C.orange, marginBottom: 8 }}>{cat}</div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {items.map((t) => (
                <span key={t} style={{ fontFamily: SANS, fontSize: 20, color: C.teal, background: "#EEF1F1", borderRadius: 16, padding: "4px 13px" }}>{t}</span>
              ))}
            </div>
          </div>
        ))}
        <div style={{ fontFamily: SANS, fontSize: 25, color: C.teal, ...appear(f, 190) }}>
          Every action can be <b style={{ color: C.orange }}>undone</b>. Also from the CLI:
          <div style={{ fontFamily: MONO, fontSize: 21, whiteSpace: "nowrap", marginTop: 6 }}>$ advanced-right-click img.jpeg *.HEIC</div>
        </div>
      </div>

      <Caption label="Figure 5:" y={872} f={f} start={30}>
        Sixteen iPhone photos to JPEG in about 1.3 s, keeping rotation, EXIF and dates. Undo brings the originals back.
      </Caption>
    </AbsoluteFill>
  );
};
