// node scripts/story_sheet.mjs <story> <out dir> <t,t,t> <scene ...>: small stills of story scenes, with the page's errors.
import { pathToFileURL } from "node:url"; import path from "node:path"; import fs from "node:fs";
const core = path.resolve("vendor/skill-repos/doorlessai_explainer-video/core/render"), load = (f) => import(pathToFileURL(path.join(core, f)));
const { startStaticServer, REPO_ROOT } = await load("server.mjs"), { launchHeadlessBrowser, resolveTargetUrl } = await load("browser.mjs");
const [story, dir, ts, ...scenes] = process.argv.slice(2), r = resolveTargetUrl(path.resolve("scenes/story.html"), "", REPO_ROOT), srv = await startStaticServer({ rootDir: REPO_ROOT, extraMount: r.extraMount }), br = await launchHeadlessBrowser();
fs.mkdirSync(dir, { recursive: true }); let bad = 0;
const one = async (s) => { const pg = await br.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: .4 }), err = []; pg.on("pageerror", (e) => err.push(e.message)); pg.on("console", (m) => m.type() === "error" && !m.location().url.endsWith("favicon.ico") && err.push(m.text()));
  await pg.goto(`${srv.baseUrl}${r.urlPath}?aspect=16:9&capture=1&story=${story}&scene=${s}&dur=8`); await pg.waitForFunction(() => window.READY === true, null, { timeout: 15000 }).catch(() => err.push("never ready"));
  if (!err.length) for (const t of ts.split(",")) { await pg.evaluate((x) => window.seekTo(x), +t); await pg.screenshot({ path: `${dir}/${s}_${t}.jpg`, type: "jpeg", quality: 82 }); }
  if (err.length) { bad++; console.log("FAILED", s, err.join(" | ")); } await pg.close(); };
// "joins": each item is "scene|query|seconds|next query"; nine stills through the camera move out of that scene, from both clips
const join = async (s) => { const [n, qa, sec, qb] = s.split("|"), err = [];
  for (const [query, at, from] of [[qa, [-.42, -.3, -.2, -.1], +sec], [qb, [0, .1, .2, .3, .41], 0]]) { const pg = await br.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: .2 }); pg.on("pageerror", (e) => err.push(e.message));
    await pg.goto(`${srv.baseUrl}${r.urlPath}?aspect=16:9&capture=1&${query}`); await pg.waitForFunction(() => window.READY === true, null, { timeout: 15000 }).catch(() => err.push("never ready"));
    if (!err.length) for (const [i, d] of at.entries()) { await pg.evaluate((x) => window.seekTo(x), from + d); await pg.screenshot({ path: `${dir}/${n}_${from ? i : i + 4}.jpg`, type: "jpeg", quality: 85 }); } await pg.close(); }
  if (err.length) { bad++; console.log("FAILED", n, err.join(" | ")); } };
const q = [...scenes]; await Promise.all([1, 2, 3, 4].map(async () => { while (q.length) await (ts === "joins" ? join : one)(q.shift()); }));
console.log(scenes.length - bad, "ok"); process.exit(bad ? 1 : 0);
