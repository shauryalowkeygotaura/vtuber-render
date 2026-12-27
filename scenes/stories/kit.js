// Drawing kit for story scenes, 1920 x 1080. The same shapes look different in each `style`; `post` turns the finished
// frame into a print. Scenes keep their subject above y = 900: captions sit below.
import { clamp, lerp, Easing, createRng, noise2D, TAU } from "/core/runtime/motion.js";
export { clamp, lerp, createRng, noise2D, TAU };
export const out = (t, a, d) => Easing.easeOutCubic(clamp((t - a) / d)), io = (t, a, d) => Easing.easeInOutCubic(clamp((t - a) / d));
export const back = (t, a, d) => { const u = clamp((t - a) / d) - 1; return Math.max(0, 1 + 2.7 * u * u * u + 1.7 * u * u); };
export const W = 1920, H = 1080;
export let c = null;                                    // the canvas being drawn on
let K = "flat", BG = "#123", INK = "#fff";
const mk = (w, h) => { const k = document.createElement("canvas"); k.width = w; k.height = h; return k; };

export function fill(path, col) {
  path();
  if (K === "line") { c.fillStyle = BG; c.fill(); c.strokeStyle = INK; c.lineWidth = 4; c.lineJoin = "round"; c.stroke(); return; }
  if (K === "paper") { c.save(); c.shadowColor = "rgba(0,0,0,.38)"; c.shadowBlur = 14; c.shadowOffsetX = 6; c.shadowOffsetY = 10; c.fillStyle = col; c.fill(); c.restore(); return; }
  c.fillStyle = col; c.fill();
  if (K === "comic") { c.strokeStyle = "#1b1420"; c.lineWidth = 6; c.lineJoin = "round"; c.stroke(); }
}
export const R = (x, y, w, h, col, r = 0) => fill(() => { c.beginPath(); c.roundRect(x, y, w, h, r); }, col);
export const D = (x, y, r, col) => fill(() => { c.beginPath(); c.arc(x, y, Math.max(0, r), 0, TAU); }, col);
export const E = (x, y, a, b, col, rot = 0, f = 0, g = TAU) => fill(() => { c.beginPath(); c.ellipse(x, y, Math.max(0, a), Math.max(0, b), rot, f, g); }, col);
export const P = (pts, col) => fill(() => { c.beginPath(); pts.forEach((p, i) => i ? c.lineTo(...p) : c.moveTo(...p)); c.closePath(); }, col);
export const B = (d, col) => { const p = new Path2D(d); if (K === "line") { c.fillStyle = BG; c.fill(p); c.strokeStyle = INK; c.lineWidth = 4; c.stroke(p); } else { c.fillStyle = col; c.fill(p); if (K === "comic") { c.strokeStyle = "#1b1420"; c.lineWidth = 6; c.stroke(p); } } };
export const L = (pts, w, col) => { c.beginPath(); pts.forEach((p, i) => i ? c.lineTo(...p) : c.moveTo(...p)); c.lineCap = c.lineJoin = "round"; if (K === "comic") { c.strokeStyle = "#1b1420"; c.lineWidth = w + 11; c.stroke(); } c.strokeStyle = K === "line" ? INK : col; c.lineWidth = K === "line" ? Math.min(w, 5) : w; c.stroke(); };
export const bg = (...cols) => { const g = c.createLinearGradient(0, 0, 0, H); cols.forEach((k, i) => g.addColorStop(cols.length > 1 ? i / (cols.length - 1) : 0, k)); c.fillStyle = K === "line" ? BG : g; c.fillRect(-3000, -3000, W + 6000, H + 6000); };
export const at = (x, y, s, fn, rot = 0) => { c.save(); c.translate(x, y); c.rotate(rot); c.scale(s, Math.abs(s)); fn(); c.restore(); };
export const alpha = (a, fn) => { c.save(); c.globalAlpha *= clamp(a); fn(); c.restore(); };
export const plain = (fn, col = "#fff") => { const k = K; K = "flat"; fn(); K = k; };         // no outline, no shadow
export const text = (s, x, y, size, col, { font = "Georgia, serif", w = 700, align = "center", rot = 0 } = {}) => { c.save(); c.translate(x, y); c.rotate(rot); c.font = `${w} ${size}px ${font}`; c.textAlign = align; c.textBaseline = "middle"; c.fillStyle = K === "line" ? INK : col; c.fillText(s, 0, 0); c.restore(); };
export const beam = (pts, col, a) => { c.save(); c.globalAlpha = a; c.globalCompositeOperation = "screen"; c.fillStyle = col; c.beginPath(); pts.forEach((p, i) => i ? c.lineTo(...p) : c.moveTo(...p)); c.fill(); c.restore(); };
export const glow = (x, y, r, col, a = 1) => { c.save(); c.globalAlpha = a; c.globalCompositeOperation = "screen"; const g = c.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, col); g.addColorStop(1, "rgba(0,0,0,0)"); c.fillStyle = g; c.fillRect(x - r, y - r, r * 2, r * 2); c.restore(); };

const limb = (x0, y0, x1, y1, len, bend, w, col) => { const dx = x1 - x0, dy = y1 - y0, d = Math.min(Math.hypot(dx, dy), len * 2 - 1), h = Math.sqrt(Math.max(0, len * len - d * d / 4)), a = Math.atan2(dy, dx), ex = x0 + dx / 2 - Math.sin(a) * h * bend, ey = y0 + dy / 2 + Math.cos(a) * h * bend; L([[x0, y0], [ex, ey], [x1, y1]], w, col); };
// A person, feet at (x, y), about 430 tall. `l` and `r` are hand positions from the feet; `walk` is a phase in steps.
export function man(x, y, o = {}) {
  const { s = 1, d = 1, top = "#46536b", leg = "#2b2f3e", skin = "#eebf98", hair = "#2a1c17", hat = "", smock = 0, walk = null, mus = 0, beard = 0, look = 0, lean = 0, shut = 0, mouth = 0, back: rear = 0, hold = null, tie = 0, shoe = "#17141a" } = o;
  const sw = walk === null ? 0 : Math.sin(walk * Math.PI), bob = walk === null ? 0 : -Math.abs(Math.cos(walk * Math.PI)) * 9;
  const r = o.r || [66 + sw * 46, -196 + Math.abs(sw) * -10], l = o.l || [-66 - sw * 46, -196 + Math.abs(sw) * -10];
  at(x, y + bob * s, s, () => {
    c.scale(d, 1);
    const foot = (px, k) => { const f = walk === null ? 0 : Math.max(0, k * Math.cos(walk * Math.PI)) * 26; limb(px, -170, px + k * sw * 64, -14 - f - bob, 82, -1, 40, leg); R(px + k * sw * 64 - 24, -24 - f - bob, 66, 24, shoe, 12); };
    foot(-26, -1); foot(26, 1);
    c.save(); c.rotate(lean);
    limb(-50, -322, l[0], l[1], 80, l[1] < -285 ? -1 : 1, 36, top); D(l[0], l[1], 19, skin);
    B(smock ? "M-62-336Q0-368 62-336L88-92Q0-72-88-92Z" : "M-62-336Q0-368 62-336L68-160Q0-146-68-160Z", top);
    if (smock) { L([[0, -340], [4, -96]], 4, "rgba(60,60,80,.35)"); for (let i = 0; i < 4; i++) plain(() => D(12, -300 + i * 52, 5, "rgba(60,60,80,.5)")); }
    if (tie) { P([[-22, -350], [22, -350], [0, -296]], "#f3eee2"); P([[-7, -340], [7, -340], [10, -268], [0, -254], [-10, -268]], tie); }
    R(-17, -366, 34, 34, skin, 8);
    E(0, -406, 47, 53, skin); E(rear ? 0 : -45, -402, 10, 14, skin);
    if (rear) E(0, -412, 50, 54, hair);
    else { B("M-49-402Q-58-470 0-466Q58-466 48-414Q30-440-10-438Q-36-436-38-398Z", hair);
      plain(() => { for (const k of [2, 30]) { if (shut) { c.strokeStyle = "#241a1c"; c.lineWidth = 4; c.beginPath(); c.arc(k, -408, 7, .2, Math.PI - .2); c.stroke(); } else D(k + look * 4, -408, 5.5, K === "line" ? INK : "#241a1c"); L([[k - 9, -424], [k + 9, -426]], 4, hair); } });
      plain(() => { P([[15, -404], [31, -385], [13, -385]], "rgba(120,60,30,.28)"); });
      if (mus) B("M-8-378Q10-392 18-382Q28-392 44-376Q30-368 18-374Q6-368-8-378Z", hair);
      if (beard) B("M-42-398Q-40-340 8-334Q50-344 46-392Q30-372 16-376Q0-372-42-398Z", hair);
      if (!mus && !beard || mouth) plain(() => { if (mouth > 0) E(18, -368, 10, 4 + 9 * mouth, "#5a1f24"); else L([[8, -370], [30, -372]], 4, "#8c4b3f"); }); }
    if (hat === "bowler") { E(0, -446, 66, 11, "#1a1820"); B("M-44-448Q-44-506 0-506Q44-506 44-448Z", "#25222e"); }
    if (hat === "top") { E(0, -448, 68, 11, "#15131a"); R(-42, -548, 84, 100, "#211e29", 6); R(-42, -468, 84, 16, "#7d2433"); }
    if (hat === "kepi") { B("M-48-440L-42-492Q0-506 44-492L48-440Z", "#1f2f5c"); R(-48, -452, 98, 14, "#c8a24a", 4); B("M20-442Q70-442 74-428L22-430Z", "#11131c"); }
    if (hat === "cap") { B("M-54-438Q-50-494 6-490Q58-488 56-442Z", "#6b5a45"); B("M30-446Q82-446 86-430L30-434Z", "#54452f"); }
    if (hat === "bicorne") { B("M-86-438Q-30-540 0-534Q30-540 86-438Q0-468-86-438Z", "#16151d"); D(10, -492, 10, "#c33b3b"); }
    if (hat === "beret") { E(-6, -452, 60, 20, "#23222d", -.12); D(-10, -474, 6, "#23222d"); }
    if (hat === "crown") P([[-46, -444], [-54, -506], [-26, -478], [0, -520], [26, -478], [54, -506], [46, -444]], "#e9b93e");
    if (hold) hold(l, r);
    limb(50, -322, r[0], r[1], 80, r[1] < -285 ? 1 : -1, 36, top); D(r[0], r[1], 19, skin);
    c.restore();
  });
}
// The painting, centre (x, y), h tall. gaze -1..1, smile 0..1
export function mona(x, y, h, { frame = 1, gaze = 0, smile = .4, blink = 0, rot = 0, shine = 0 } = {}) {
  at(x, y, h / 770, () => {
    if (frame) { R(-345, -465, 690, 930, "#8b5e1f", 10); R(-330, -450, 660, 900, "#d9a441", 8); R(-300, -420, 600, 840, "#a8742a", 4); R(-282, -402, 564, 804, "#f0c765", 4); }
    c.save(); c.beginPath(); c.rect(-265, -385, 530, 770); c.clip();
    const k = K; if (K === "paper" || K === "comic") K = "flat";
    const g = c.createLinearGradient(0, -385, 0, 385); g.addColorStop(0, "#9fb08d"); g.addColorStop(.4, "#c0b67c"); g.addColorStop(.62, "#7c6a3c"); g.addColorStop(1, "#33271a"); c.fillStyle = K === "line" ? BG : g; c.fillRect(-265, -385, 530, 770);
    B("M-265-120L-225-215L-190-150L-150-250L-110-140L-60-190L-60 60L-265 60Z", "#6f8470"); B("M265-90L230-190L190-130L150-235L95-120L95 60L265 60Z", "#64796a");
    B("M-265-20Q-190-60-120-10T-40 30V90H-265Z", "#8d7a45"); B("M265 0Q200-40 140 0T60 40V90H265Z", "#8a7340"); L([[-250, 40], [-205, 14], [-222, -24], [-178, -52]], 11, "#d1c08a"); L([[258, -20], [210, -8], [226, 22], [170, 40]], 10, "#a7b59a");
    B("M-265 385V262Q-262 130-128 96L128 96Q262 136 265 262V385Z", "#2f2a1c"); B("M-118-140Q-128-318 0-318Q128-318 118-140Q132 20 154 118L-154 118Q-130 20-118-140Z", "#2b1b12");
    B("M-88 96Q-60 44-52 10H52Q60 44 88 96Q60 176 0 180Q-60 176-88 96Z", "#e0b878"); B("M-94 96Q0 214 94 96L118 128Q0 256-118 128Z", "#5a4a26");
    E(0, -122, 88, 122, "#e9c587"); B("M-90-140Q-86-268 0-262Q86-268 90-140Q74-226 0-236Q-74-226-90-140Z", "#2b1b12"); E(26, -100, 58, 96, "rgba(150,96,44,.16)");
    for (const e of [-34, 36]) { E(e, -142, 19, blink ? 2 : 8.5, "#f6e8c6"); if (!blink) D(e + 4 + gaze * 8, -142, 7.5, "#3a2415"); L([[e - 20, -148], [e, -154], [e + 20, -147]], 4, "#6d4422"); L([[e - 18, -127], [e + 16, -127]], 2.5, "rgba(120,76,36,.6)"); }
    L([[4, -140], [12, -96], [-2, -88]], 4, "#b98549"); c.strokeStyle = K === "line" ? INK : "#8c3f2c"; c.lineWidth = 6; c.beginPath(); c.moveTo(-26, -58 - smile * 5); c.quadraticCurveTo(2, -50 + smile * 14, 32, -61 - smile * 9); c.stroke();
    B("M-190 385Q-196 262-70 262L88 268Q200 290 198 385Z", "#4a3c1e"); B("M-120 300Q-30 246 70 278Q108 290 92 316Q0 330-120 322Z", "#e3bb7b"); B("M-30 286Q60 240 128 284Q140 306 108 314Q40 300-30 316Z", "#edc98a"); for (let i = 0; i < 4; i++) L([[-24 + i * 9, 296 + i * 5], [40 + i * 9, 282 + i * 6]], 2.5, "rgba(130,84,40,.55)");
    if (shine) { c.globalAlpha = .28; c.fillStyle = "#fff"; const q = shine * 1500 - 750; c.beginPath(); c.moveTo(q, -385); c.lineTo(q + 120, -385); c.lineTo(q - 160, 385); c.lineTo(q - 280, 385); c.fill(); }
    K = k; c.restore();
  }, rot);
}
// The space she left: a paler patch and four iron pegs
export const gap = (x, y, h, a = 1) => alpha(a, () => { const w = h * .74; plain(() => { R(x - w / 2, y - h / 2, w, h, "rgba(255,235,205,.17)", 4); }); for (const [i, j] of [[-.3, -.36], [.3, -.36], [-.3, .38], [.3, .38]]) { D(x + i * w, y + j * h, h * .022, "#15100e"); plain(() => D(x + i * w - 2, y + j * h - 2, h * .008, "#a8a29a")); } });
export function gallery({ wall = ["#7d2f33", "#64232a"], floor = "#8a5a35", y = 860, frames = [] } = {}) {
  bg(...wall); plain(() => { R(-300, y - 150, W + 600, 10, "rgba(255,220,170,.22)"); }); R(-300, y - 26, W + 600, 30, "#3d1c1a"); R(-300, y, W + 600, 600, floor);
  plain(() => { for (let i = -12; i < 30; i++) { c.strokeStyle = "rgba(40,18,8,.35)"; c.lineWidth = 3; c.beginPath(); c.moveTo(960 + (i - 9) * 100, y); c.lineTo(960 + (i - 9) * 300, y + 500); c.stroke(); } });
  frames.forEach(([x, fy, w, h, k]) => pic(x, fy, w, h, k));
}
export function pic(x, y, w, h, k = 0) {                  // some other painting
  R(x - w / 2 - 16, y - h / 2 - 16, w + 32, h + 32, "#b98631", 4); R(x - w / 2, y - h / 2, w, h, ["#7d93a3", "#54402f", "#a7b48f", "#35424d", "#c79f77"][k % 5]);
  c.save(); c.beginPath(); c.rect(x - w / 2, y - h / 2, w, h); c.clip(); plain(() => { if (k % 2 === 0) { E(x - w * .2, y + h * .5, w * .7, h * .35, ["#4f6b4a", "", "#61794f", "", "#7a4c36"][k % 5]); D(x + w * .24, y - h * .2, h * .09, "#f3e3b0"); } else { E(x, y + h * .5, w * .38, h * .34, "#1d1a22"); E(x, y - h * .02, w * .15, h * .16, "#dcae84"); E(x, y - h * .12, w * .17, h * .09, "#241a18"); } }); c.restore();
}
export const crowd = (n, y, s, cols, t, seed = 3, f = () => ({})) => { const g = createRng(seed); for (let i = 0; i < n; i++) { const x = (i + .5) / n * W * 1.1 - 96 + g() * 40, k = cols[Math.floor(g() * cols.length)], h = g(); man(x, y + g() * 30 + Math.sin(t * (1.5 + h) + i) * 5, { s: s * (.92 + h * .16), top: k, leg: "#1c1a22", back: 1, hair: ["#2a1c17", "#5a3b22", "#1a1518", "#8a6a45"][Math.floor(h * 4)], ...f(i, h, x) }); } };
export const curtain = (x, w, col) => { for (let i = 0; i < 6; i++) R(x + i * w / 6, -40, w / 6 + 2, H + 80, i % 2 ? col : "rgba(0,0,0,.28)"); };

const tile = (() => { const g = mk(256, 256), x = g.getContext("2d"), d = x.createImageData(256, 256), r = createRng(7); for (let i = 0; i < d.data.length; i += 4) { d.data[i] = d.data[i + 1] = d.data[i + 2] = r() * 255; d.data[i + 3] = 255; } x.putImageData(d, 0, 0); return g; })();
const bytes = tile.getContext("2d").getImageData(0, 0, 256, 256).data, tileAt = (x, y) => bytes[((y & 255) * 256 + (x & 255)) * 4] / 255;
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
// Tones: how light becomes ink. duo = two inks, chalk = dusty, noir = three hard steps, wash = soft pools of colour.
const tone = {
  duo: (l) => clamp(l * 1.25),
  chalk: (l, r, g, b, x, y) => clamp(l * 1.3) * (.72 + .28 * tileAt(x, y)),
  noir: (l, r, g, b, x, y) => l < .3 ? 0 : l < .55 ? ((x + y) % 7 < 3 ? .62 : .1) : l < .8 ? .72 : 1,
  wash: (l, r, g, b, x, y) => clamp(Math.round((l + (tileAt(x >> 3, y >> 3) - .5) * .05) * 6) / 6 * .8 + l * .3),
};
// Prints: [kind, ink, paper, spot]. dots = newspaper, cut = linocut, hatch = engraving. Strong reds become `spot`.
function print(ctx, [kind, ink, paper, spot, gain = 1]) {
  const im = ctx.getImageData(0, 0, W, H), d = im.data, I = rgb(ink), A = rgb(paper), S = spot && rgb(spot);
  for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i += 4) {
    const r = d[i], g = d[i + 1], b = d[i + 2], l = Math.min(1, (r * .3 + g * .59 + b * .11) / 255 * gain); let q;
    if (tone[kind]) { const v = tone[kind](l, r, g, b, x, y), o = S && r > g * 1.7 && r > b * 1.5 && r * gain > 90 ? S : null; for (let k = 0; k < 3; k++) { const p = o ? I[k] + (o[k] - I[k]) * Math.min(1, .35 + v) : I[k] + (A[k] - I[k]) * v; d[i + k] = kind === "wash" ? p * .45 + Math.min(255, [r, g, b][k] * gain * .8 + 48) * .55 : p; } continue; }
    if (kind === "dots") q = .5 + .46 * Math.cos((x + y) * .56) * Math.cos((x - y) * .56);
    else if (kind === "cut") q = .3 + .2 * Math.sin(y * .5 + Math.sin(x * .013) * 5 + Math.sin(x * .05) * .8);
    else q = .47 + .4 * Math.sin((x * .5 + y) * .8 + Math.sin(y * .02) * 2);
    const u = clamp((l - q) * 7 + .5), o = S && r > g * 1.7 && r > b * 1.5 && r > 90 ? S : I;
    d[i] = o[0] + (A[0] - o[0]) * u; d[i + 1] = o[1] + (A[1] - o[1]) * u; d[i + 2] = o[2] + (A[2] - o[2]) * u;
  }
  ctx.putImageData(im, 0, 0);
}
// One take: the scenes of a story are one camera move. A link carries the view from scene A to scene B, in screen pixels:
//   { way: "in", a: [x, y, w, h] | [x, y, r] }    fly into an opening in A (window, door, sun, screen); B is on the other side
//   { way: "out", b: [...] }                      the reverse: pull back, and A was inside an opening of B
//   { way: "with", a: [x, y, size], b: [...] }    follow one thing both scenes have (her face, him, a circle); the world changes around it
// {style, post, cam: [x, y, zoom from, zoom to], dim, draw(t, seconds)}
export const LINK = .84;                                  // seconds, half before the cut and half after
const layers = {};
// One look for a whole video: it replaces the style of every scene (story.html?look=...). Prints get the frame brightened first.
export const LOOKS = {
  papercut: { style: "paper", post: null, dim: .5 },
  comic: { style: "comic", post: null, dim: .45 },
  pixel: { style: "pixel", post: null, dim: .5 },
  blueprint: { style: "line", bg: "#12335c", ink: "#eaf4ff", post: ["duo", "#0c2444", "#d9ecff", null, 1], dim: .45 },
  chalk: { style: "line", bg: "#22282a", ink: "#f1ede2", post: ["chalk", "#1f2527", "#f4efe2", "#ff7d6b", 1.7], dim: .35, grain: .3 },
  newspaper: { style: "flat", post: ["dots", "#1b1a1e", "#efe6d2", "#c22f2a", 1.8], dim: .3, grain: .1 },
  linocut: { style: "flat", post: ["cut", "#16130f", "#eadfc4", "#b7281f", 1.35], dim: .25, grain: .1 },
  engraving: { style: "flat", post: ["hatch", "#1d2b24", "#dfe6cf", null, 1.8], dim: .25, grain: .1 },
  noir: { style: "flat", post: ["noir", "#08080b", "#f2efe8", null, 1.9], dim: .35, grain: .22 },
  watercolour: { style: "flat", post: ["wash", "#2a3350", "#f7f0e0", null, 1.5], dim: .12, grain: .2 },
};
let LOOK = null;
export function dress(name) { if (!name) return; if (!LOOKS[name]) throw new Error("no look " + name); LOOK = LOOKS[name]; }
function layer(id, S0, t, dur, v) {
  const S = LOOK ? { ...S0, ...LOOK } : S0;                        // the scene as seen by the travelling camera v = {s, x, y}
  const cv = layers[id] ||= mk(W, H), real = cv.getContext("2d", { willReadFrequently: !!S.post });
  K = S.style || "flat"; const pix = K === "pixel"; if (pix) K = "flat"; BG = S.bg || "#12335c"; INK = S.ink || "#eaf4ff";
  const low = pix ? layers[id + "low"] ||= mk(320, 180) : null; c = low ? low.getContext("2d") : real;
  c.save(); if (low) c.scale(1 / 6, 1 / 6); c.fillStyle = "#000"; c.fillRect(0, 0, W, H);
  const [x, y, a, b] = S.cam || [960, 500, 1, 1.07], z = lerp(a, b, clamp(t / 9)), q = S.style === "paper" ? Math.floor(t * 15) / 15 : t;
  c.translate(v.x, v.y); c.scale(v.s, v.s); c.translate(x, y); c.scale(z, z); c.translate(-x, -y); S.draw(q, dur); c.restore();
  if (low) { real.imageSmoothingEnabled = false; real.drawImage(low, 0, 0, W, H); real.imageSmoothingEnabled = true; }
  if (S.post) print(real, S.post);
  return cv;
}
const HOME = { s: 1, x: 0, y: 0 }, ease = (u) => Easing.easeInOutCubic(clamp(u));
function dive(p, u) {                                     // outer view, inner view, opening
  const round = p.length === 3, [x, y] = p, w = round ? p[2] * 2 : p[2], h = round ? p[2] * 2 : p[3], s0 = Math.max(w / W, h / H);
  const s = Math.exp(lerp(Math.log(s0), 0, ease(u))), z = s / s0, k = (1 - s) / (1 - s0), cx = W / 2 + (x - W / 2) * k, cy = H / 2 + (y - H / 2) * k;
  const full = (round ? Math.hypot(W, H) / Math.min(w, h) : Math.max(W / w, H / h)) * s0 * 1.04, q = Easing.easeOutCubic(clamp(u / .3)) * lerp(1, full, clamp((ease(u) - .5) / .5) ** 2);
  return { outer: { s: z, x: cx - x * z, y: cy - y * z }, inner: { s, x: cx - W / 2 * s, y: cy - H / 2 * s }, focus: [cx, cy], zoom: z,
    hole: (g) => { g.beginPath(); if (round) g.arc(cx, cy, w / 2 * z * q, 0, TAU); else { const a = w * z * q, b = h * z * q; g.roundRect(cx - a / 2, cy - b / 2, a, b, Math.min(a, b) * (p[4] || 0)); } } };
}
function follow(a, b, u) {
  const e = ease(u), top = Math.max(0, Math.log(1.25 * Math.max(a[2], b[2]) / Math.sqrt(a[2] * b[2])));
  const size = Math.exp(lerp(Math.log(a[2]), Math.log(b[2]), e) + top * Math.sin(Math.PI * e)), x = lerp(a[0], b[0], e), y = lerp(a[1], b[1], e);
  const v = (o) => ({ s: size / o[2], x: x - o[0] * size / o[2], y: y - o[1] * size / o[2] });
  return { outer: v(a), inner: v(b), focus: [x, y], zoom: size, hole: (g) => { const r = 2600 * clamp((u - .18) / .57) ** 2; g.beginPath();      // the new world spreads like wet paint
    for (let i = 0; i <= 120; i++) { const an = i / 120 * TAU, k = r * (1 + .3 * noise2D(Math.cos(an) * 1.6 + 5, Math.sin(an) * 1.6 + r / 900, 11) + .05 * noise2D(Math.cos(an) * 7, Math.sin(an) * 7, 4)); g.lineTo(x + Math.cos(an) * k, y + Math.sin(an) * k); } } };
}
export function move(link, u) {
  if (link.way === "with") return { ...follow(link.a, link.b, u), over: "b" };
  if (link.way === "in") return { ...dive(link.a, u), over: "b" };
  if (link.way === "out") return { ...dive(link.b, 1 - u), over: "a" };
  throw new Error("bad link " + link.way);
}
function finish(real, dim, grain, t) {
  const g = real.createRadialGradient(960, 470, 500, 960, 500, 1250); g.addColorStop(0, "rgba(0,0,0,0)"); g.addColorStop(1, `rgba(0,0,0,${dim})`); real.fillStyle = g; real.fillRect(0, 0, W, H);
  if (grain) { real.save(); real.globalAlpha = grain; real.globalCompositeOperation = "overlay"; const o = Math.floor(t * 4) * 37 % 256; real.translate(-o, -o); real.fillStyle = real.createPattern(tile, "repeat"); real.fillRect(0, 0, W + 256, H + 256); real.restore(); }
}
const dimOf = (S) => (LOOK || S).dim ?? .42, grainOf = (S0) => ((S) => S.style === "pixel" ? 0 : S.grain ?? .13)(LOOK || S0);
// The scene S for its `dur` seconds, with the camera arriving from `prev` and leaving for `next`: {S, dur, link}.
export function play(S, dur, prev, next) {
  const pair = (real, A, ta, da, B, tb, dbb, link, u, t) => {
    const m = move(link, u), [Out, to, dO, In, ti, dI] = m.over === "b" ? [A, ta, da, B, tb, dbb] : [B, tb, dbb, A, ta, da];
    const f = (layers.mix ||= mk(W, H)).getContext("2d");
    f.drawImage(layer("outer", Out, Math.max(0, to), dO, m.outer), 0, 0);
    f.save(); m.hole(f); f.clip(); f.drawImage(layer("inner", In, Math.max(0, ti), dI, m.inner), 0, 0); f.restore();
    // shutter: the frame smeared along the zoom, half a frame's worth
    const near = move(link, clamp(u + .5 / 30 / LINK)), z = near.zoom / m.zoom, n = 5, big = Math.abs(z - 1) > .004;
    for (let i = 0; i < (big ? n : 1); i++) { const q = big ? z ** (i / (n - 1) * (z < 1 ? -1 : 1)) : 1, [x, y] = m.focus; real.globalAlpha = 1 / (i + 1); real.drawImage(layers.mix, x - x * q, y - y * q, W * q, H * q); }
    real.globalAlpha = 1; finish(real, lerp(dimOf(A), dimOf(B), u), lerp(grainOf(A), grainOf(B), u), t);
  };
  return (t, st) => {
    const real = st.ctx, h = LINK / 2;
    if (prev && t < h) return pair(real, prev.S, prev.dur + t, prev.dur, S, t, dur, prev.link, .5 + t / LINK, t);
    if (next && t > dur - h) return pair(real, S, t, dur, next.S, t - dur, next.dur, next.link, .5 + (t - dur) / LINK, t);
    real.drawImage(layer("outer", S, t, dur, HOME), 0, 0); finish(real, dimOf(S), grainOf(S), t);
  };
}
