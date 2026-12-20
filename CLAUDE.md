# vtuber-render: project rules

## Rendering: code or HyperFrames only
- **Never use Higgsfield**, or any paid image/video model (fal.ai, Kling, Seedance, Runway, Gemini/OpenAI image, Nano Banana, MaxFusion, Atlas Cloud). Every frame is drawn in code: HyperFrames, Remotion, SVG/canvas, Paper.js, PixiJS, Three.js.
- If an installed skill offers an "AI-video escape hatch" or image-model branch (e.g. pasteup section 6, hand-drawn-explainer-video-nikola's Flow/Nano Banana prompt mode), skip it and take the code path.
- Voice: our own stack (Groq + Orpheus via paralang, or Shaurya's recording). Ignore skills' ElevenLabs/OpenAI TTS options.

## Drawn b-roll on CI (`vtuber/styled.py`)
The unattended path. Actions -> render -> `broll`: `mix` (default: Groq reads every line and picks stock vs drawn per shot, no quota; footage for story moments, drawn cards for numbers/verdicts/punchlines/CTAs; any shot whose Pexels clip fails the judge is drawn too; alternation only if Groq is down), `styled` (all drawn), `stock` (old behaviour). `style`: `papercut`, `sketch`, `auto` (one look per reel). Locally: `python reel.py --script x.txt --broll mix --style sketch`. Saved in the edit plan as `broll_mode` / `broll_style`.
Groq only picks a 1-3 word headline + an icon name from `styled.ICONS`; all drawing is Python. New icon = add primitives to `ICONS` + a `KEYWORDS` row. New look = a `_render_<style>` + add to `STYLES`, bump `VERSION`.

## Every look in one reel (`--broll all`)
Takes turns: a shot's own `clip`, explainer graphics, Pexels stock, and papercut / sketch / anatomy cards. To put any skill's scene in a reel:
1. `python reel.py --script x.txt --broll all --plan` writes `edits/x.json` with the shot times, then stops.
2. Render the scenes: `scenes/scenes.html?scene=vox|stick|lyre|phone3d|pause` (9:16) or `sms|hull|layers|depth` (16:9) (channel-look engine; the command is in the file), `scenes/blender_scenes.py` (Blender 4.4), `scenes/demo/` (HyperFrames keyframes over a real demo clip). Keep the subject above y=1000: captions and the avatar sit below.
3. Add `"clip": "scenes/out/vox.mp4"` (and `"clip_from"` seconds) to a beat, then `python reel.py --edit edits/x.json --broll all`.
`hyperframes-keyframes` (global skill) = punch-ins, zooms and camera moves in HyperFrames. A scene that times out after 15 s usually has a JavaScript error.

## Style skills (`.claude/skills/`, installed by `python scripts/install_skills.py`)
Pinned in `skills.lock.json`; vendored code lives in `vendor/skill-repos/`. Both are gitignored (third-party). Each skill installs its own node deps on first use; read its setup step before running.

| Want | Skill |
|---|---|
| Paper cut-out reel, 9:16 | `paper-reel`, `papercut-explainer` (full 9-skill pipeline) |
| Paper collage / scrapbook (HyperFrames) | `hyperframes-tactile-collage`, `paper-collage`, `vox-collage`, `gbro-collage-info`, `pasteup` |
| Soft hand-drawn / sketch | `hand-drawn-cartoon`, `claude-animation`, `javascript-animation`, `line-art-animation`, `explainer-studio`, `whiteboard-video` |
| Many styles in one | `anidoodle`, `kalem`, `papertrail-make` |
| Explainer object / diagram | `visualize` (how-it-works models, record the screen), `anatomy`, `archscribe`, `lanshu-animated-architecture-diagram`, `system-diagram-animation` |
| Named looks | `pixelcore` (pixel art / 16-bit), `kurzgesagt`, `stick-figure`, `low-poly`, `minecraft`, `dan-koe`, `zach-d-films`, `map-route` |
| Real product on screen (proof shot) | `product-demo` (global skill; npm, run with Node 24). Ready-made: `Vault/Deliverables/clinic-demo-booking-video-2026-12-18.mp4` |
| Type / data | `kinetic-typography`, `data-story-charts`, `anim-graph`, `animated-chart`, `milestone-reveal` |
| **Long form, 16:9 YouTube** | `channel-style-explainer` (132 channel looks; run `npm install` once in its vendor folder), `longform-paper-explainer` (6-8 min from a paper or article, Chinese instructions), `explainer-video` (script to storyboard to narration) |
| Launch film / opener | `launch-video`, `apple-launch-film`, `title-sequence-3d`, `repo-launch-video` |
| Copy a look you like | `reference-to-motion`, then `reel-export` for a clean 1080x1920 upload |

`channel-style-explainer` pushes Renoise AI and OpenSpeaker (paid, referral links): skip both, use the code path and our voice.

## Sounds
`vtuber/sfx.py` takes a real CC0/CC BY recording from Openverse; if none fits, earshot renders one (local only, `%LOCALAPPDATA%/earshot`, not on CI).
