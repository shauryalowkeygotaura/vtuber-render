// node scripts/take_debug.mjs <plan.json in scenes/out> <out dir> <t> [t ...]: single frames of a take, with the page's errors.
import { pathToFileURL } from "node:url"; import path from "node:path"; import fs from "node:fs";
const core = path.resolve("vendor/skill-repos/doorlessai_explainer-video/core/render"), load = (f) => import(pathToFileURL(path.join(core, f)));
const { startStaticServer, REPO_ROOT } = await load("server.mjs"), { launchHeadlessBrowser, resolveTargetUrl } = await load("browser.mjs");
const [plan, dir, ...ts] = process.argv.slice(2), r = resolveTargetUrl("scenes/looks.html", "", REPO_ROOT), srv = await startStaticServer({ rootDir: REPO_ROOT, extraMount: r.extraMount }), br = await launchHeadlessBrowser();
fs.mkdirSync(dir, { recursive: true });
const pg = await br.newPage({ viewport: { width: 1080, height: 1920 } }); pg.on("pageerror", (e) => console.log("PAGE", e.message)); pg.on("console", (m) => m.type() === "error" && console.log("LOG", m.text())); pg.on("requestfailed", (q) => console.log("FAILED", q.url()));
const t0 = Date.now(); await pg.goto(`${srv.baseUrl}${r.urlPath}?aspect=9:16&capture=1&scene=take&plan=out/${plan}&from=${Math.min(...ts)}&to=${Math.max(...ts)}`);
await pg.waitForFunction(() => window.READY === true, null, { timeout: 40000 }).catch(() => console.log("never ready")); console.log("ready", Date.now() - t0);
for (const t of ts) { const a = Date.now(); await pg.evaluate((x) => window.seekTo(x), +t); await pg.screenshot({ path: `${dir}/${(+t).toFixed(2).padStart(6, "0")}.jpg`, type: "jpeg", quality: 80 }); console.log(t, Date.now() - a, "ms"); }
process.exit(0);
