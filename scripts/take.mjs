// node scripts/take.mjs <looks.html?scene=take&plan=...> <from s> <to s> <out.mp4>: one slice of the take.
import { pathToFileURL } from "node:url"; import path from "node:path";
const eng = path.resolve("vendor/skill-repos/doorlessai_explainer-video/core/render/render-video.mjs");
const { renderExplainer } = await import(pathToFileURL(eng));
const [target, from, to, out] = process.argv.slice(2);
await renderExplainer({ target, aspect: "9:16", startTime: +from, duration: +to - +from, outMp4: out });
process.exit(0);
