// The factory floor's drawing (docs/studio-spec.md §4): seven rooms seen at an angle, one robot per studio agent,
// each room's output on its walls, the step and a short line on its floor. Pure SVG markup from the rooms' state.
export type RoomState = "waiting" | "working" | "done" | "failed";
export type Room = { key: string; name: string; step: number; agent: string | null; state: RoomState; line: string; runs: number };

const C = 0.8660254, S = 0.82, W = 160, H = 78;
const col = {
  bg: "#101217", floor: "#191c22", slabL: "#121419", slabR: "#0e1014", wall: "#15171c", line: "#6f747d", lineHi: "#a9aeb7",
  tan: "#c7b192", tanD: "#9a8468", cream: "#ece5d8", paper: "#e8e4dc", ink: "#14161b", dim: "#3a3e46", warm: "#d9c7a6", bad: "#d0614f",
};
const f = (n: number) => n.toFixed(1);
type Pt = [number, number];
const P = (o: Pt, x: number, y: number, z: number): Pt => [o[0] + (x - y) * C * S, o[1] + (x + y) * 0.5 * S - z * S];
const poly = (pts: Pt[], a: string) => `<polygon points="${pts.map((p) => `${f(p[0])},${f(p[1])}`).join(" ")}" ${a}/>`;
const RW = (o: Pt, c: string) => `<g transform="matrix(${C * S},${0.5 * S},0,${S},${o[0]},${o[1] - H * S})">${c}</g>`;
const LW = (o: Pt, c: string) => `<g transform="matrix(${C * S},${-0.5 * S},0,${S},${o[0] - W * C * S},${o[1] + W * 0.5 * S - H * S})">${c}</g>`;
const FL = (o: Pt, c: string) => `<g transform="matrix(${C * S},${0.5 * S},${-C * S},${0.5 * S},${o[0]},${o[1]})">${c}</g>`;
const LBL = (o: Pt, xf: number, yf: number, c: string) => { const p = P(o, xf, yf, 0); return `<g transform="matrix(${C * S},${-0.5 * S},${C * S},${0.5 * S},${p[0]},${p[1]})">${c}</g>`; };
const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

function box(o: Pt, x: number, y: number, s: number, h: number, fill = col.tan) {
  const t = [P(o, x, y, h), P(o, x + s, y, h), P(o, x + s, y + s, h), P(o, x, y + s, h)];
  const cx = (t[0][0] + t[2][0]) / 2, cy = (t[0][1] + t[2][1]) / 2;
  return poly([P(o, x, y + s, 0), P(o, x + s, y + s, 0), P(o, x + s, y + s, h), P(o, x, y + s, h)], `fill="${col.tanD}"`) +
    poly([P(o, x + s, y, 0), P(o, x + s, y + s, 0), P(o, x + s, y + s, h), P(o, x + s, y, h)], `fill="#7f6c55"`) +
    poly(t, `fill="${fill}"`) + `<line x1="${f(cx - 6)}" y1="${f(cy)}" x2="${f(cx + 6)}" y2="${f(cy)}" stroke="${col.tanD}" stroke-width="2"/>`;
}

function robot(p: Pt, o: { sleep: boolean; hold: string; headphones?: boolean; bob: boolean }) {
  const eyes = o.sleep
    ? `<line x1="-9" y1="-47" x2="-3" y2="-47" stroke="${col.cream}" stroke-width="2" stroke-linecap="round"/><line x1="3" y1="-47" x2="9" y2="-47" stroke="${col.cream}" stroke-width="2" stroke-linecap="round"/>`
    : `<g class="${o.bob ? "blink" : ""}"><ellipse cx="-6" cy="-47" rx="3.2" ry="4.2" fill="#fff"/><ellipse cx="6" cy="-47" rx="3.2" ry="4.2" fill="#fff"/></g>`;
  const hp = o.headphones ? `<path d="M-21,-45 a21,21 0 0 1 42,0" fill="none" stroke="${col.tan}" stroke-width="3"/><rect x="-25" y="-52" width="7" height="13" rx="3" fill="${col.tan}"/><rect x="18" y="-52" width="7" height="13" rx="3" fill="${col.tan}"/>` : "";
  return `<ellipse cx="${f(p[0])}" cy="${f(p[1])}" rx="20" ry="6" fill="#07080a" opacity="0.7"/>
  <g transform="translate(${f(p[0])},${f(p[1] - 12)}) scale(0.95)" opacity="${o.sleep ? 0.55 : 1}"><g class="${o.bob ? "bob" : ""}">
   <line x1="0" y1="-62" x2="0" y2="-71" stroke="${col.tan}" stroke-width="2"/><circle cx="0" cy="-73" r="3.2" fill="${col.cream}"/>${hp}
   <rect x="-20" y="-62" width="40" height="30" rx="12" fill="${col.cream}"/><rect x="-15" y="-55" width="30" height="16" rx="7" fill="${col.ink}"/>${eyes}
   <rect x="-5" y="-33" width="10" height="5" fill="${col.tanD}"/>
   <path d="M-15,-28 h30 a2,2 0 0 1 2,2 v12 a14,14 0 0 1 -14,14 h-6 a14,14 0 0 1 -14,-14 v-12 a2,2 0 0 1 2,-2z" fill="${col.tan}"/>
   <rect x="-9" y="-22" width="18" height="7" rx="3" fill="${col.tanD}"/>
   <path d="M-15,-22 q-10,6 -8,16" fill="none" stroke="${col.tan}" stroke-width="5" stroke-linecap="round"/>
   <g class="${o.bob ? "work" : ""}"><path d="M15,-22 q9,2 13,-5" fill="none" stroke="${col.tan}" stroke-width="5" stroke-linecap="round"/>
   <g transform="translate(29,-29)">${o.hold}</g></g></g></g>`;
}

const props: Record<string, string> = {
  scout: `<circle cx="4" cy="-6" r="7" fill="none" stroke="${col.cream}" stroke-width="2.5"/><line x1="-1" y1="0" x2="-5" y2="5" stroke="${col.cream}" stroke-width="3" stroke-linecap="round"/>`,
  designer: `<line x1="-2" y1="4" x2="8" y2="-14" stroke="${col.paper}" stroke-width="3" stroke-linecap="round"/><line x1="7" y1="-12" x2="9" y2="-16" stroke="${col.tanD}" stroke-width="3" stroke-linecap="round"/>`,
  gameplay: `<line x1="-3" y1="4" x2="7" y2="-10" stroke="${col.cream}" stroke-width="3" stroke-linecap="round"/><circle cx="8" cy="-12" r="4.5" fill="none" stroke="${col.cream}" stroke-width="2.5"/>`,
  artist: `<line x1="-3" y1="4" x2="8" y2="-14" stroke="${col.tanD}" stroke-width="3" stroke-linecap="round"/><path d="M6,-12 l5,-7 l2,3z" fill="#d98c6a"/>`,
  ui: `<rect x="-2" y="-16" width="13" height="22" rx="3" fill="none" stroke="${col.cream}" stroke-width="2"/><rect x="1" y="-12" width="7" height="3" fill="${col.tan}"/>`,
  qa: `<rect x="-3" y="-15" width="15" height="19" rx="2" fill="${col.paper}"/><rect x="1" y="-17" width="7" height="4" rx="1" fill="${col.tanD}"/><path d="M0,-6 l3,3 l6,-7" fill="none" stroke="${col.tanD}" stroke-width="1.8"/>`,
  ship: `<rect x="-4" y="-14" width="17" height="15" rx="1" fill="${col.tan}" stroke="${col.tanD}" stroke-width="1.5"/><line x1="-4" y1="-8" x2="13" y2="-8" stroke="${col.tanD}" stroke-width="1.5"/>`,
};
const lines = (x: number, y: number, w: number, n: number, gap: number, c: string) =>
  Array.from({ length: n }, (_, i) => `<rect x="${x}" y="${y + i * gap}" width="${w * (i % 3 === 2 ? 0.6 : 1)}" height="2.2" fill="${c}"/>`).join("");
const frame = (x: number, y: number, w: number, h: number, inner = "") => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="#0d0f13" stroke="${col.lineHi}" stroke-width="1.2"/>${inner}`;
const SW = ["#d0614f", "#e2b84e", "#5b8a72", "#55688c", "#ece5d8", "#8c5a5a"];

// what hangs on each room's walls (left, right) and lies on its floor
const DECOR: Record<string, { left: string; right: string; floor?: string; boxes?: boolean; stacks?: boolean; podium?: boolean }> = {
  scout: {
    right: [0, 1, 2, 3].map((i) => { const x = 16 + i * 34, c = ["#55688c", "#8c5a5a", "#5b8a72", "#8c7a52"][i]; return frame(x, 12, 26, 40, `<rect x="${x + 3}" y="15" width="20" height="26" fill="${c}"/><circle cx="${x + 13}" cy="27" r="6" fill="${col.cream}" opacity=".8"/>` + lines(x + 3, 44, 20, 2, 4, col.dim)); }).join(""),
    left: frame(20, 14, 120, 44, [0, 1, 2, 3, 4, 5, 6].map((i) => `<rect x="${30 + i * 15}" y="${52 - (8 + i * 4.5)}" width="9" height="${8 + i * 4.5}" fill="${i > 4 ? col.tan : "#4a4f58"}"/>`).join("") + `<polyline points="34,40 49,38 64,33 79,30 94,24 109,17 124,12" fill="none" stroke="${col.cream}" stroke-width="1.5"/>`),
  },
  designer: {
    left: `<rect x="18" y="8" width="96" height="58" fill="${col.paper}"/>` + lines(26, 16, 78, 8, 6, "#a9a59c") + `<rect x="26" y="15" width="40" height="4" fill="${col.ink}"/>`,
    right: [0, 1, 2].map((i) => `<rect x="${24 + i * 44}" y="${18 + (i % 2) * 14}" width="28" height="22" fill="${i === 1 ? col.cream : col.tan}"/>` + lines(28 + i * 44, 24 + (i % 2) * 14, 20, 3, 5, col.tanD)).join("") + `<path d="M52,29 h16 M96,43 h16" stroke="${col.lineHi}" stroke-width="1.5"/><path d="M66,26 l4,3 l-4,3z M110,40 l4,3 l-4,3z" fill="${col.lineHi}"/>`,
    floor: `<rect x="18" y="96" width="34" height="46" fill="${col.paper}"/>` + lines(24, 104, 22, 5, 7, "#a9a59c"),
  },
  gameplay: {
    left: frame(18, 10, 118, 52, ([["#c7b192", 40], ["#7d8fb3", 62], ["#ece5d8", 30], ["#7da88f", 54], ["#c7b192", 70], ["#7d8fb3", 36], ["#ece5d8", 50]] as [string, number][]).map((l, i) => `<rect x="${26 + (i % 3) * 8}" y="${17 + i * 6}" width="${l[1]}" height="2.6" fill="${l[0]}"/>`).join("")),
    right: Array.from({ length: 15 }, (_, i) => { const r = Math.floor(i / 5), c = i % 5; return `<rect x="${22 + c * 24}" y="${14 + r * 18}" width="18" height="13" fill="${i < 11 ? col.tan : "none"}" stroke="${col.lineHi}" stroke-width="1"/>`; }).join(""),
  },
  artist: {
    right: frame(16, 10, 36, 46, `<circle cx="34" cy="28" r="10" fill="#d0614f"/><path d="M34,38 q-3,6 2,12" fill="none" stroke="${col.cream}" stroke-width="1.2"/>`) +
      frame(62, 10, 36, 46, `<rect x="72" y="18" width="16" height="30" rx="4" fill="#c33d3d"/><rect x="72" y="28" width="16" height="7" fill="${col.cream}"/>`) +
      frame(108, 10, 36, 46, `<polygon points="126,17 130,28 141,28 132,35 136,46 126,39 116,46 120,35 111,28 122,28" fill="#e2b84e"/>`),
    left: SW.map((c, i) => `<rect x="${24 + i * 19}" y="22" width="14" height="14" fill="${c}"/>`).join("") + `<rect x="24" y="42" width="109" height="3" fill="${col.dim}"/><rect x="24" y="42" width="72" height="3" fill="${col.tan}"/>`,
    floor: `<rect x="22" y="100" width="34" height="26" fill="${col.paper}"/><circle cx="39" cy="113" r="7" fill="#d0614f" opacity=".85"/>`,
  },
  ui: {
    right: [0, 1, 2].map((i) => { const x = 22 + i * 42; return `<rect x="${x}" y="8" width="28" height="52" rx="5" fill="#0d0f13" stroke="${col.lineHi}" stroke-width="1.2"/><rect x="${x + 5}" y="16" width="18" height="4" fill="${col.tan}"/><rect x="${x + 5}" y="${i === 1 ? 40 : 44}" width="18" height="7" rx="3" fill="${i === 0 ? col.cream : col.dim}"/>` + (i === 1 ? `<circle cx="${x + 14}" cy="31" r="5" fill="none" stroke="${col.cream}" stroke-width="1.2"/>` : ""); }).join(""),
    left: `<rect x="24" y="16" width="48" height="12" rx="6" fill="${col.tan}"/><rect x="24" y="34" width="48" height="12" rx="6" fill="none" stroke="${col.lineHi}"/><rect x="86" y="18" width="26" height="12" rx="6" fill="${col.dim}"/><circle cx="105" cy="24" r="5" fill="${col.cream}"/><rect x="86" y="36" width="40" height="3" fill="${col.dim}"/>`,
  },
  qa: {
    left: `<rect x="20" y="8" width="100" height="58" fill="${col.paper}"/>` + [0, 1, 2, 3, 4].map((i) => `<rect x="28" y="${15 + i * 10}" width="7" height="7" fill="none" stroke="#6b675f" stroke-width="1.2"/><rect x="41" y="${17 + i * 10}" width="${60 - (i % 2) * 18}" height="2.4" fill="#a9a59c"/>`).join(""),
    right: frame(26, 10, 42, 48, `<polygon points="41,24 41,44 57,34" fill="${col.tan}"/>`) + frame(80, 10, 42, 48, `<ellipse cx="101" cy="35" rx="7" ry="9" fill="none" stroke="${col.lineHi}" stroke-width="1.4"/><path d="M94,30 l-6,-3 M94,38 l-6,3 M108,30 l6,-3 M108,38 l6,3" stroke="${col.lineHi}" stroke-width="1.2"/>`),
  },
  ship: {
    right: `<rect x="14" y="40" width="132" height="3" fill="${col.lineHi}"/><rect x="14" y="62" width="132" height="3" fill="${col.lineHi}"/>` +
      ["#d0614f", "#e2b84e", "#5b8a72", "#55688c", "#c7b192", "#8c5a5a", "#7da88f", "#ece5d8"].map((c, i) => `<rect x="${20 + i * 16}" y="26" width="12" height="13" rx="3" fill="${c}" opacity=".9"/>`).join(""),
    left: frame(30, 12, 80, 40, `<rect x="40" y="22" width="16" height="22" rx="3" fill="none" stroke="${col.cream}" stroke-width="1.2"/><path d="M64,33 h22" stroke="${col.lineHi}" stroke-width="1.4"/><path d="M84,29 l5,4 l-5,4z" fill="${col.lineHi}"/><rect x="93" y="25" width="10" height="16" rx="2" fill="${col.tan}"/>`),
    boxes: true,
  },
};

// ---------- the Idea Lab (docs/ideas-spec.md): its code steps are machines, its Claude steps robots ----------
function machine(p: Pt, top: string, sleep: boolean, working: boolean) {
  return `<ellipse cx="${f(p[0])}" cy="${f(p[1])}" rx="26" ry="7" fill="#07080a" opacity="0.7"/>
  <g transform="translate(${f(p[0])},${f(p[1])})" opacity="${sleep ? 0.55 : 1}"><g class="${working ? "press" : ""}">${top}</g>
   <rect x="-24" y="-60" width="48" height="56" rx="6" fill="${col.tan}"/><rect x="-18" y="-54" width="36" height="20" rx="3" fill="${col.ink}"/>
   ${sleep ? `<rect x="-12" y="-45" width="24" height="2" fill="${col.dim}"/>` : `<g class="${working ? "scan" : ""}"><rect x="-14" y="-50" width="20" height="2" fill="#9fd08a"/><rect x="-14" y="-45" width="26" height="2" fill="${col.cream}"/><rect x="-14" y="-40" width="14" height="2" fill="${col.cream}"/></g>`}
   <circle cx="-12" cy="-24" r="3" fill="${sleep ? col.dim : "#9fd08a"}" class="${working ? "pulse" : ""}"/><circle cx="-3" cy="-24" r="3" fill="${col.tanD}"/>
   <rect x="6" y="-27" width="13" height="6" rx="1" fill="${col.ink}"/><rect x="-26" y="-6" width="52" height="6" rx="2" fill="${col.tanD}"/></g>`;
}
const DISH = `<path d="M-10,-60 l4,-8 M10,-60 l-4,-8" stroke="${col.tanD}" stroke-width="2"/><path d="M-16,-72 a16,10 0 0 0 32,0z" fill="${col.cream}"/><line x1="0" y1="-72" x2="0" y2="-82" stroke="${col.cream}" stroke-width="1.5"/><circle cx="0" cy="-83" r="2.4" fill="#9fd08a"/>`;
const STAMP = `<rect x="-4" y="-80" width="8" height="20" fill="${col.tanD}"/><rect x="-14" y="-88" width="28" height="9" rx="2" fill="${col.cream}"/>`;
/** Rooms drawn with a machine (string: what sits on top) or nothing (null) instead of a robot. */
const ACTORS: Record<string, string | null> = { collect: DISH, checks: STAMP, top5: null };
props.mechanics = `<circle cx="4" cy="-8" r="4" fill="#d0614f"/><line x1="4" y1="-4" x2="2" y2="4" stroke="${col.cream}" stroke-width="2"/>`;
props.ideas = props.designer;
const card = (x: number, y: number, w: number, h: number, c = col.cream) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${c}"/>` + lines(x + 3, y + 4, w - 6, Math.max(1, Math.floor((h - 6) / 5)), 5, "#a9a59c");
const BARS = [86, 79, 78, 77, 73];
Object.assign(DECOR, {
  collect: {
    left: frame(16, 12, 124, 46, [0, 1, 2, 3, 4, 5, 6, 7].map((i) => { const h = 8 + i * 4.6; return `<rect x="${26 + i * 13}" y="${54 - h}" width="8" height="${h}" fill="${i > 5 ? col.tan : "#4a4f58"}"/>`; }).join("")),
    right: [0, 1, 2, 3].map((i) => { const x = 14 + i * 35; return frame(x, 12, 28, 40, i === 1
      ? `<rect x="${x + 3}" y="16" width="22" height="16" fill="#8c3a3a"/><polygon points="${x + 11},20 ${x + 11},28 ${x + 18},24" fill="${col.cream}"/>` + lines(x + 3, 36, 22, 3, 5, col.dim)
      : `<rect x="${x + 3}" y="15" width="22" height="22" fill="${["#55688c", "#8c5a5a", "#5b8a72", "#8c7a52"][i]}"/><circle cx="${x + 14}" cy="26" r="6" fill="${col.cream}" opacity=".8"/>` + lines(x + 3, 40, 22, 2, 5, col.dim)); }).join(""),
    floor: `<rect x="14" y="100" width="22" height="54" fill="#0d0f13" stroke="${col.lineHi}" stroke-width="1"/>` + [0, 1, 2, 3].map((i) => `<rect x="18" y="${105 + i * 12}" width="14" height="8" fill="${col.cream}"/>`).join(""),
  },
  mechanics: {
    left: `<rect x="14" y="8" width="128" height="58" fill="#5e4f3d"/>` + [[20, 14], [58, 12], [98, 16], [30, 40], [72, 38], [110, 42]].map(([x, y]) => card(x, y, 24, 18)).join("") +
      `<polyline points="32,15 70,13 110,17 84,39 42,41 32,15" fill="none" stroke="#d0614f" stroke-width="1"/>` +
      [[32, 15], [70, 13], [110, 17], [42, 41], [84, 39], [122, 43]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="2" fill="#d0614f"/>`).join(""),
    right: [0, 1, 2].map((i) => frame(20 + i * 44, 14, 34, 42, `<circle cx="${37 + i * 44}" cy="30" r="8" fill="none" stroke="${col.tan}" stroke-width="2"/>` + lines(25 + i * 44, 44, 24, 2, 5, col.dim))).join(""),
  },
  ideas: {
    left: `<rect x="18" y="8" width="96" height="58" fill="${col.paper}"/>` + lines(26, 16, 78, 8, 6, "#a9a59c") + `<rect x="26" y="15" width="44" height="4" fill="${col.ink}"/>`,
    right: Array.from({ length: 8 }, (_, i) => card(16 + (i % 4) * 33, 10 + Math.floor(i / 4) * 30, 26, 24, i === 2 ? col.tan : col.cream)).join(""),
    stacks: true,
  },
  checks: {
    left: `<rect x="20" y="8" width="100" height="58" fill="${col.paper}"/>` + [0, 1, 2, 3, 4].map((i) => `<rect x="28" y="${15 + i * 10}" width="7" height="7" fill="none" stroke="#6b675f" stroke-width="1.2"/>` +
      (i === 2 ? `<path d="M29,${16 + i * 10} l5,5 M34,${16 + i * 10} l-5,5" stroke="#d0614f" stroke-width="1.6"/>` : `<path d="M29,${19 + i * 10} l2,2 l4,-5" fill="none" stroke="#5b8a72" stroke-width="1.6"/>`) +
      `<rect x="41" y="${17 + i * 10}" width="${60 - (i % 2) * 18}" height="2.4" fill="#a9a59c"/>`).join(""),
    right: frame(18, 10, 56, 48, `<path d="M38,32 l6,6 l12,-14" fill="none" stroke="#9fd08a" stroke-width="3"/>`) + frame(84, 10, 56, 48, `<path d="M104,24 l16,16 M120,24 l-16,16" stroke="#e59384" stroke-width="3"/>`),
    floor: `<polygon points="18,104 52,104 48,142 22,142" fill="#2a2e36" stroke="${col.lineHi}" stroke-width="1"/>` + [0, 1, 2].map((i) => `<rect x="${24 + i * 8}" y="${108 + i * 3}" width="10" height="8" fill="${col.cream}"/>`).join(""),
  },
  top5: {
    right: `<rect x="12" y="8" width="136" height="58" fill="#0d0f13" stroke="${col.lineHi}" stroke-width="1.2"/>` +
      BARS.map((s, i) => `<rect x="18" y="${13 + i * 10.4}" width="${s * 1.1}" height="7" fill="${i === 0 ? col.tan : "#6b5d4b"}"/>`).join(""),
    left: [0, 1, 2, 3, 4].map((i) => `<circle cx="${30 + i * 24}" cy="32" r="8" fill="${i === 0 ? "#e2b84e" : col.dim}"/><text x="${30 + i * 24}" y="35" text-anchor="middle" font-size="8" font-weight="800" fill="${i === 0 ? col.ink : col.cream}">${i + 1}</text>`).join(""),
    podium: true,
  },
});

// room origins (the back corner of each floor). Studio: the seven rooms in a ring (a circle seen at an angle) with the
// lead's room in the middle, since the agents work side by side and the lead talks to all of them. Idea Lab: five rooms
// in one zigzag row.
const RING = { cx: 700, cy: 401, rx: 560, ry: 265, lift: 66 };  // wide and flat: fits a wide screen, no wasted margin
const ring = (n: number): Pt[] =>
  Array.from({ length: n }, (_, i) => { const t = -Math.PI / 2 + (i * 2 * Math.PI) / n; return [RING.cx + RING.rx * Math.cos(t), RING.cy + RING.ry * Math.sin(t) - RING.lift] as Pt; });
export const LAYOUTS = {
  studio: { origins: ring(7), x: 20, w: 1360, h: 748, titleY: null as number | null, center: [RING.cx, RING.cy - RING.lift] as Pt | null },
  lab: { origins: [[150, 92], [380, 192], [610, 92], [840, 192], [1070, 92]] as Pt[], x: 0, w: 1220, h: 420, titleY: 402 as number | null, center: null as Pt | null },
};
export const VIEW = LAYOUTS.studio;

/** The lead's room in the middle of the Studio floor. */
export type Lead = { state: RoomState; line: string; step: string; talking: string[]; minutes: number | null };

/** The status card above a room's robot: what it is doing now, or what it made. */
function tag(t: Pt, state: RoomState, text: string) {
  const label = text.length > 40 ? text.slice(0, 39) + "…" : text;
  const w = 28 + label.length * 5.6;
  const edge = state === "working" ? col.warm : state === "failed" ? col.bad : state === "done" ? col.line : col.dim;
  const mark = state === "done"
    ? `<path d="M6.5,7.6 l2,2 l4,-4.6" fill="none" stroke="${col.tan}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>`
    : `<circle cx="10" cy="7.5" r="2.6" fill="${state === "working" ? "#9fd08a" : state === "failed" ? col.bad : col.dim}" class="${state === "working" ? "pulse" : ""}"/>`;
  return `<g transform="translate(${f(t[0] - w / 2)},${f(t[1] - 118)})" opacity="${state === "waiting" ? 0.6 : 1}"><rect y="-3" width="${f(w)}" height="18" rx="2" fill="${col.bg}" stroke="${edge}" stroke-width="0.8"/>${mark}<text x="19" y="10.4" font-size="10" fill="${state === "failed" ? "#e59384" : col.cream}" font-weight="600">${esc(label)}</text></g>`;
}

function shell(o: Pt, ln: string) {
  return poly([P(o, 0, W, 0), P(o, W, W, 0), P(o, W, W, -7), P(o, 0, W, -7)], `fill="${col.slabL}" stroke="${ln}" stroke-width="0.8"`) +
    poly([P(o, W, W, 0), P(o, W, 0, 0), P(o, W, 0, -7), P(o, W, W, -7)], `fill="${col.slabR}" stroke="${ln}" stroke-width="0.8"`) +
    poly([P(o, 0, 0, 0), P(o, W, 0, 0), P(o, W, W, 0), P(o, 0, W, 0)], `fill="${col.floor}" stroke="${ln}" stroke-width="1"`) +
    poly([P(o, 0, 0, 0), P(o, 0, W, 0), P(o, 0, W, H), P(o, 0, 0, H)], `fill="${col.wall}" stroke="${ln}" stroke-width="0.9"`) +
    poly([P(o, 0, 0, 0), P(o, W, 0, 0), P(o, W, 0, H), P(o, 0, 0, H)], `fill="#121419" stroke="${ln}" stroke-width="0.9"`);
}

function leadRoom(o: Pt, lead: Lead, rooms: Room[]) {
  const working = lead.state === "working";
  const ln = working ? col.warm : lead.state === "failed" ? col.bad : col.line;
  const board = rooms.slice(0, 7).map((r, i) => {
    const fill = r.state === "done" ? col.tan : r.state === "working" ? "#2e2a22" : r.state === "failed" ? "#4a2622" : "none";
    const stroke = r.state === "working" ? col.warm : r.state === "failed" ? col.bad : col.lineHi;
    return `<rect x="${12 + i * 19}" y="12" width="14" height="14" rx="2" fill="${fill}" stroke="${stroke}" stroke-width="0.9"/><text x="${19 + i * 19}" y="22.5" text-anchor="middle" font-size="8" font-weight="800" fill="${r.state === "done" ? col.ink : r.state === "working" ? col.warm : col.lineHi}">${i + 1}</text>`;
  }).join("");
  const now = [lead.step, lead.minutes != null ? `${lead.minutes} MIN` : ""].filter(Boolean).join(" · ").toUpperCase();
  const right = board + `<rect x="12" y="36" width="128" height="18" rx="2" fill="#0d0f13" stroke="${col.lineHi}" stroke-width="0.8"/>` +
    `<circle cx="21" cy="45" r="2.8" fill="${working ? "#9fd08a" : lead.state === "failed" ? col.bad : col.dim}" class="${working ? "pulse" : ""}"/>` +
    `<text x="29" y="48.5" font-size="8.5" fill="${col.cream}" font-weight="600" letter-spacing="0.6">${esc(now.length > 24 ? now.slice(0, 23) + "…" : now || "—")}</text>`;
  const n = lead.talking.length;
  const left = frame(22, 12, 112, 44, `<text x="78" y="30" text-anchor="middle" font-size="9" fill="${col.cream}" font-weight="700" letter-spacing="1">TALKING TO</text>` +
    `<text x="78" y="46" text-anchor="middle" font-size="9" fill="${col.warm}" font-weight="700" letter-spacing="1">${n ? `${n} ROOM${n > 1 ? "S" : ""}` : "NO ONE"}</text>`);
  let g = shell(o, ln) + LW(o, left) + RW(o, right) + box(o, 16, 98, 26, 14, "#3a3e46") + box(o, 16, 124, 26, 14, "#3a3e46");
  g += LBL(o, W - 22, W - 10, `<text x="0" y="-25" font-size="7.5" letter-spacing="2.6" fill="${col.warm}" font-weight="600">RUNS THE BUILD</text>` +
    `<text x="-1" y="0" font-size="22" font-weight="800" letter-spacing="0.6" fill="#f4f4f4">LEAD</text>`);
  const at = P(o, 72, 66, 0);
  g += robot(at, { sleep: lead.state === "waiting", hold: props.qa, headphones: true, bob: working })
    .replace(`<rect x="-9" y="-22" width="18" height="7" rx="3" fill="${col.tanD}"/>`, `<rect x="-9" y="-22" width="18" height="7" rx="3" fill="#e2b84e"/>`);
  return g + tag(at, lead.state, lead.line);
}

export function floorSvg(rooms: Room[], title = "THE GAME STUDIO", layout: keyof typeof LAYOUTS = "studio", lead?: Lead | null): string {
  const L = LAYOUTS[layout];
  const rs = rooms.slice(0, L.origins.length).map((r, i) => ({ ...r, o: L.origins[i] }));
  let out = `<style>
  .bob{animation:bob 2.4s ease-in-out infinite}.work{animation:work .9s ease-in-out infinite;transform-origin:15px -22px}
  .blink{animation:blink 4s infinite;transform-origin:0 -47px}.pulse{animation:pulse 1.4s ease-in-out infinite}
  @keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-4px)}}
  @keyframes work{0%,100%{transform:rotate(0)}50%{transform:rotate(-14deg)}}
  @keyframes blink{0%,94%,100%{transform:scaleY(1)}97%{transform:scaleY(.1)}}
  @keyframes pulse{0%,100%{opacity:1}50%{opacity:.25}}.scan{animation:scan 1.2s steps(3) infinite}.press{animation:press 1.1s ease-in-out infinite}
  @keyframes scan{0%{opacity:1}50%{opacity:.35}}@keyframes press{0%,100%{transform:translateY(0)}50%{transform:translateY(6px)}}
  @media (prefers-reduced-motion:reduce){.bob,.work,.blink,.pulse,.scan,.press{animation:none}}
  </style>`;
  const mid = (o: Pt) => P(o, W / 2, W / 2, 0);
  const center = L.center && lead ? L.center : null;
  if (center) {  // spokes: the lead to every room, bright to the rooms working now
    const a = mid(center);
    for (const r of rs) {
      const b = mid(r.o), on = r.state === "working";
      out += `<line x1="${f(a[0])}" y1="${f(a[1])}" x2="${f(b[0])}" y2="${f(b[1])}" stroke="${on ? "#b9a786" : "#2c3038"}" stroke-width="${on ? 1.6 : 1.2}" stroke-dasharray="5 5"/>`;
    }
  }
  let tris = "";  // the build's order, step to step
  for (let i = 0; i < rs.length - 1; i++) {
    const a = mid(rs[i].o), b = mid(rs[i + 1].o);
    const lit = rs[i].state === "done" && rs[i + 1].state !== "waiting";
    out += `<line x1="${f(a[0])}" y1="${f(a[1])}" x2="${f(b[0])}" y2="${f(b[1])}" stroke="${lit ? "#4a4436" : "#2a2e36"}" stroke-width="2"/>`;
    const m: Pt = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], ang = (Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI;
    tris += `<g transform="translate(${f(m[0])},${f(m[1])}) rotate(${f(ang)})"><polygon points="-5,-5 6,0 -5,5" fill="${lit ? col.warm : col.lineHi}"/></g>`;
  }
  type Item = { o: Pt; draw: () => string };
  const items: Item[] = rs.map((r) => ({ o: r.o, draw: () => {
    const o = r.o, d = DECOR[r.key] ?? { left: "", right: "" };
    const ln = r.state === "working" ? col.warm : r.state === "failed" ? col.bad : col.line;
    let g = shell(o, ln);
    g += `<g opacity="${r.state === "waiting" ? 0.45 : 1}">` + LW(o, d.left) + RW(o, d.right) + FL(o, d.floor ?? "") +
      (d.boxes ? box(o, 20, 96, 26, 20) + box(o, 24, 124, 22, 16) + box(o, 22, 98, 22, 16, "#d3bf9f") : "") +
      (d.stacks ? box(o, 20, 100, 24, 12, col.cream) + box(o, 52, 120, 22, 18, col.cream) + box(o, 22, 130, 20, 6, col.paper) : "") +
      (d.podium ? box(o, 40, 70, 30, 10, "#b9bdc4") + box(o, 72, 70, 30, 22, "#e2b84e") + box(o, 104, 70, 30, 6, "#9a8468") : "") + `</g>`;
    const name = r.name.toUpperCase();
    g += LBL(o, W - 22, W - 10,
      `<text x="0" y="-25" font-size="7.5" letter-spacing="2.6" fill="#8b9099" font-weight="600">STEP ${r.step}</text>` +
      `<text x="-1" y="0" font-size="${name.length > 6 ? 20 : 22}" font-weight="800" letter-spacing="0.6" fill="${r.state === "waiting" ? "#b9bdc4" : "#f4f4f4"}">${esc(name)}</text>`);
    const at = P(o, 72, 66, 0);
    const actor = ACTORS[r.key];
    if (actor === undefined) g += robot(at, { sleep: r.state === "waiting", hold: props[r.key] ?? "", headphones: r.key === "ui", bob: r.state === "working" });
    else if (actor) g += machine(at, actor, r.state === "waiting", r.state === "working");
    return g + tag(at, r.state, r.line);
  } }));
  if (center && lead) items.push({ o: center, draw: () => leadRoom(center, lead, rooms) });
  for (const it of items.sort((a, b) => a.o[1] - b.o[1] || a.o[0] - b.o[0])) out += it.draw();
  out += tris;
  if (L.titleY != null) out += `<text x="${L.x + L.w / 2}" y="${L.titleY}" text-anchor="middle" font-size="15" letter-spacing="6" fill="#d7d9dd" font-weight="500">${esc(title)}</text>`;
  return out;
}
