// Close-ups and camera helpers shared by every story: import { face, grip, push, shade, cold, beat, shake } from "./lib/cast.js";
// push(t, seconds, x, y, zoom from, zoom to, draw): slow push-in. shade(colour, alpha): darken all. cold(alpha): blue night.
// beat(t, bpm): 0..1 pulse of a heart. shake(t, px): [dx, dy].
import { c, W, H, R, D, E, P, B, L, at, alpha, plain, io, lerp, noise2D, TAU } from "../kit.js";
const SMOCK = "#cfd3da";
export const push = (t, len, x, y, a, b, fn) => { const z = Math.exp(lerp(Math.log(a), Math.log(b), io(t, 0, Math.max(len, .1)))); c.save(); c.translate(x, y); c.scale(z, z); c.translate(-x, -y); fn(); c.restore(); };
export const shade = (col, a) => plain(() => alpha(a, () => R(-400, -400, W + 800, H + 800, col)));
export const cold = (a = .35) => { c.save(); c.globalCompositeOperation = "multiply"; c.globalAlpha = a; c.fillStyle = "#4a6ea8"; c.fillRect(-500, -500, W + 1000, H + 1000); c.restore(); };
export const beat = (t, bpm = 80) => { const p = (t * bpm / 60) % 1; return Math.exp(-p * 9) + .6 * Math.exp(-Math.abs(p - .24) * 16); };
export const shake = (t, a, k = 1) => [noise2D(t * 9, k) * a, noise2D(k, t * 9) * a];
// A face, about 500 tall. look -1..1, open 0..1.4, fear 0..1, side: which half is in the dark
export function face(x, y, s, o = {}) {
  const { look = 0, up = 0, open = 1, fear = .5, skin = "#d9ac8a", hair = "#1d1512", side = -1, coat = SMOCK, mus = 1, beard = 0, cap = 0, sweat = null, mouth = 0, laugh = 0, dark = .5, blink = 0 } = o;
  at(x, y, s, () => {
    B("M-120 250Q0 330 120 250Q330 300 470 760H-470Q-330 300-120 250Z", coat); L([[-120, 262], [0, 400], [120, 262]], 9, "rgba(40,48,70,.45)");
    P([[-92, 170], [92, 170], [104, 290], [0, 372], [-104, 290]], "#b98a6c");
    for (const k of [-1, 1]) { E(k * 212, 14, 32, 56, skin); plain(() => E(k * 214, 16, 15, 34, "rgba(110,50,30,.35)")); }
    B("M-212-30Q-214-262 0-262Q214-262 212-30Q214 130 118 226Q60 276 0 276Q-60 276-118 226Q-214 130-212-30Z", skin);
    if (beard) B("M-212 0Q-216 170-120 262Q0 372 120 262Q216 170 212 0Q176 108 92 104Q0 78-92 104Q-176 108-212 0Z", hair);
    if (cap) { B("M-236-108Q-250-330 0-344Q250-330 236-108Q0-176-236-108Z", "#51493f"); B("M-232-120Q0-190 232-120Q150-62 0-60Q-150-62-232-120Z", "#3a342d"); }
    else B("M-222 0Q-262-306 0-312Q262-306 222 0Q200-120 138-176Q20-128-96-186Q-196-130-222 0Z", hair);
    plain(() => {
      for (const k of [-1, 1]) {
        const ex = k * 88, w = 54, h = blink ? 3 : 27 * open;
        E(ex, 2, w + 12, 44, "rgba(96,44,34,.24)");
        c.save(); c.beginPath(); c.ellipse(ex, 0, w, h, 0, 0, TAU); c.clip(); D(ex, 0, 70, "#eef1f2"); const ix = ex + look * 25, iy = up * 13; D(ix, iy, 25, "#4b3524"); D(ix, iy, 13 - fear * 3, "#0b0807"); D(ix + 8, iy - 9, 6, "#fff"); R(ex - 70, -h - 8, 140, 18, "rgba(20,14,24,.35)"); c.restore();
        c.strokeStyle = "#2a1a18"; c.lineWidth = 7; c.beginPath(); c.ellipse(ex, 0, w, h, 0, Math.PI * 1.02, Math.PI * 1.98); c.stroke();
        L([[ex - 40, h + 17], [ex + 34, h + 21]], 4, "rgba(96,44,34,.4)");
      }
    });
    for (const k of [-1, 1]) L([[k * 36, -58 - fear * 26], [k * 92, -66 - fear * 6], [k * 148, -44 + fear * 12]], 17, hair);
    plain(() => { if (fear > .4) for (const q of [0, 1]) L([[-56, -122 - q * 28], [0, -128 - q * 28], [56, -122 - q * 28]], 4, `rgba(96,44,34,${(fear - .3) * .7})`); B("M-10 6Q-26 78-38 92Q-20 116 2 112Q26 116 38 92Q24 78 12 6Z", "rgba(140,80,56,.33)"); });
    if (mus) B("M0 130Q36 112 78 138Q104 154 124 142Q104 180 52 172Q20 166 0 154Q-20 166-52 172Q-104 180-124 142Q-104 154-78 138Q-36 112 0 130Z", hair);
    plain(() => { if (laugh > 0) { const g = 40 + laugh * 52; B(`M-96 172Q0 206 96 172Q92 ${172 + g} 0 ${184 + g}Q-92 ${172 + g} -96 172Z`, "#2c0f12"); B("M-84 180Q0 208 84 180L76 200Q0 226-76 200Z", "#f3efe4"); E(0, 172 + g * .8, 40, 12 * laugh + 4, "#9c4a48"); for (const k of [-1, 1]) L([[k * 118, 96], [k * 136, 140], [k * 122, 186]], 6, "rgba(96,44,34,.5)"); } else if (mouth > 0) E(0, 196, 34 + mouth * 14, 5 + mouth * 24, "#2c0f12"); else L([[-32, 196], [0, 192 + fear * 4], [32, 197]], 7, "#7c3e36"); });
    if (sweat !== null) plain(() => { for (const [sx, sy, d] of [[-168, -100, 0], [150, -70, 1.3]]) { const q = ((sweat * .45 + d) % 2) / 2; alpha(1 - q, () => { E(sx + Math.sin(q * 5) * 5, sy + q * 230, 7, 12, "rgba(225,240,255,.9)"); }); } });
    c.save(); c.beginPath(); c.ellipse(0, 0, 250, 345, 0, 0, TAU); c.clip(); const g = c.createLinearGradient(side * 250, 0, -side * 90, 0); g.addColorStop(0, `rgba(8,12,34,${dark + .3})`); g.addColorStop(1, "rgba(8,12,34,0)"); c.fillStyle = g; c.fillRect(-260, -350, 520, 720); c.restore();
  });
}
// A hand closed around an edge at (x, y), sleeve going off to `d`
export const grip = (x, y, s, d = 1, rot = 0, skin = "#d9ac8a", coat = SMOCK) => at(x, y, s, () => { c.scale(d, 1); P([[70, -86], [900, -60], [900, 260], [70, 96]], coat); R(44, -92, 58, 194, coat === SMOCK ? "#aeb4bf" : "#2a4562", 14); B("M-10-84Q70-104 96-70L98 80Q60 108-6 92Z", skin); for (let i = 0; i < 4; i++) { R(-66, -84 + i * 43, 118, 38, i % 2 ? skin : "#cfa181", 19); plain(() => R(-62, -76 + i * 43, 24, 22, "rgba(255,240,230,.5)", 9)); } }, rot);
// Thumbnail words: huge, black edge, left edge at x, middle at y. arrow: from (x, y), curving down to (tx, ty).
export const shout = (s, x, y, size, col = "#ffffff") => plain(() => { c.save(); c.font = `900 ${size}px 'Arial Black', Impact, sans-serif`; c.lineJoin = "round"; c.lineWidth = size * .17; c.strokeStyle = "#0b1020"; c.textAlign = "left"; c.textBaseline = "middle"; c.strokeText(s, x, y); c.fillStyle = col; c.fillText(s, x, y); c.restore(); });
export const arrow = (x, y, tx, ty, col = "#ffd23c") => plain(() => { c.save(); c.lineJoin = c.lineCap = "round"; const q = Math.atan2(ty - y, (tx - x) * 2), h = (a) => [tx - Math.cos(q + a) * 130, ty - Math.sin(q + a) * 130]; for (const [w, k] of [[70, "#0b1020"], [38, col]]) { c.strokeStyle = k; c.lineWidth = w; c.beginPath(); c.moveTo(x, y); c.quadraticCurveTo(x, ty - 60, tx, ty); c.moveTo(...h(.7)); c.lineTo(tx, ty); c.lineTo(...h(-.7)); c.stroke(); } c.restore(); });
