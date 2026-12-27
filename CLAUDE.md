# vtuber-render: project rules

## Rendering: code or HyperFrames only
- **Never use Higgsfield**, or any paid image/video model (fal.ai, Kling, Seedance, Runway, Gemini/OpenAI image, Nano Banana, MaxFusion, Atlas Cloud). Every frame is drawn in code: HyperFrames, Remotion, SVG/canvas, Paper.js, PixiJS, Three.js.
- If an installed skill offers an "AI-video escape hatch" or image-model branch (e.g. pasteup section 6, hand-drawn-explainer-video-nikola's Flow/Nano Banana prompt mode), skip it and take the code path.
- Voice: our own stack (Groq + Orpheus via paralang, or Shaurya's recording). Ignore skills' ElevenLabs/OpenAI TTS options.

## One take, no b-roll, no word cards, no Blender (Shaurya, 2026-12-26)
The whole reel is ONE shot. A ball leaves the circle one world ends on (sun, dial, eye, door) and becomes the circle the next world starts with; the camera follows it. Never a cut, never a fade. Never stock footage, never a word or icon as the background, never Blender scenes (rejected as unremarkable). Bar: the pixel-art `pause` and paper-collage `vox` scenes: every world a different drawing style.
`python reel.py --script x.txt --background`:
- `take` (default): `vtuber/take.py` plans it, `scenes/looks.html?scene=take` draws it (about 4 minutes for 30 s). Needs node and `vendor/`; without them it falls back to `scenes`.
- `scenes`: one clip per line from `assets/scenes/`, with cuts. `explain`: word graphics, only when asked for. `none`: avatar only.
Fix a line's world by hand: `"scene": "ink_ear"` on its beat in `edits/x.json`.
Add a world: a scene in `scenes/looks.html`, its ball positions in `CARRY` (`in` and `out`: x, y, radius, colour, in reel pixels), one line in `assets/scenes/looks.json`. Look at it with `python scripts/build_looks.py --sheet <name>`; check handovers with `node scripts/take_debug.mjs`.
The one-take idea was studied from github.com/feitangyuan/onetake (noncommercial licence: never copy its code) and the `zahran-ui-motion` skill (hand over at matching shape and size, camera never stops, real shutter blur).

## Long-form story scenes (for format-render)
`scenes/stories/<story>.js` on `scenes/stories/kit.js`: one 16:9 scene per spoken line, never reused, same cast of characters, drawing style changes per shot.
**One take here too (Shaurya, 2026-12-26): no cuts.** `LINKS` in the story file says how the camera leaves each scene: `in` (fly into a window, door, screen, painting), `out` (pull back: we were inside one), `with` (follow one thing both scenes have: her face, him, a circle). Coordinates are screen pixels at the join. Every scene except the last needs a link; pick an object that makes sense for the line.
Look at every join: `python scripts/build_story.py <story> --joins DIR --take take.json`. Stills: `--sheet DIR`. Render: `--out ... --take take.json` (format-render writes take.json; the clips are slices of one move, so only changed scenes and their neighbours are redrawn).
**End properly:** the last beat answers the hook's question out loud, then one short last line, then `outro` seconds of picture and music that finish the story (scenes get the shot's length as `draw(t, seconds)`). How the pieces fit: `format-render/README.md`.

## Cinematic 3D in C++ (`code-to-video-cpp` skill, 630 looks, MIT)
From github.com/petergpt/cpp-3d-styles (Shaurya's pick, 2026-12-27). Use it for hero shots in either renderer; it draws 9:16 and 16:9.
`python .claude/skills/code-to-video-cpp/scripts/styles.py find "rain neon"` (run in the skill folder), then `python scripts/cpp_scene.py --get 503 scenes/cpp/tram`, edit the C++ so it shows OUR line, `--still N` to look, `--out clip.mp4` (add `--size 1920x1080` for format-render), then `"clip": "..."` on the beat.
Never ship the sample scene unchanged. Skip the skill's paid review step (an outside AI model). Keep the repo's MIT notice with any copied code.

## Music follows the story
`vtuber/score.py`: a different recognisable track for the price part, the technical part and the answer. L's theme: put your own copy at `assets/music/themes/think.mp3` and every technical section uses it; until then a free track stands in. Free tracks are CC BY: the line from `score.credit()` must be in the caption. No old rock, no old classical.

## Say the stack right
Copy it from `Vault/Resources/voice-stack.md`: Pipecat + Silero + Groq Whisper + Groq LLM + Deepgram Andromeda, edge-tts for Hindi and as the fallback. (Orpheus is the voice of our videos, not of the phone agent.) Never read it off the public voicezero README.

## Finished reels and the daily folder
`Vault/Deliverables/today/` has five folders: `revengine.notes`, `facebook`, `snapchat` (one reel, three captions), `football`, `long-form`. New content every day; yesterday's files move to `Deliverables/earlier/<date>/`. **Shaurya watches and uploads by hand, 2 to 4 pm. Never auto-post.**
- `scripts/batch.py` fills it (Windows task "Reels to upload", 1:45 and 2:45 pm). GitHub renders; the PC only downloads the finished run artifacts, because GitHub cannot write here.
- Reel: GitHub does it all. `scripts/topics/*.txt` (question, true facts, CTA) + the **hook bank** -> `vtuber/hookbank.py --pick` takes the best saved clip and topic -> script -> one-take render -> `ship.py --auto` writes captions with the clip's credit. No topics left means no new reel: add some.
- Hook bank: `hooks/` in the PRIVATE repo `vtuber-render-memes`, stocked daily by its `stock.yml` (`hookbank --stock`, Tapline credits, ends 2027-01-30). Never put the clips in this public repo. `scripts/hunt_local.py` (YouTube, on the PC) is only the backup.
- Hand-made videos go first: `python scripts/ship.py output/x.mp4 --account revengine.notes --caption "..." --ready`; long ones in `Deliverables/long-form/ready/<name>/` (video, `manifest.json`, `thumbnail.jpg`).
- GitHub starts timers 3 to 7 hours late: schedule for the night before.

## The hook: clip asks, answer comes last
Order: a real clip (`--stitch`) is the question -> the avatar reacts to it and says the answer comes at the end -> what it normally costs (a real number, so the answer has something to beat) -> proof -> the answer, last thing before the CTA -> CTA. The clip keeps playing muted behind the avatar's first line. No question bar, no answer card. `hookwriter.answer_problems` and `review` enforce the order.

## Your own scene or recording in a reel
1. `python reel.py --script x.txt --plan` writes `edits/x.json` with the shot times, then stops.
2. Render the scenes: `scenes/scenes.html?scene=vox|stick|lyre|phone3d|pause` (9:16) or `sms|hull|layers|depth` (16:9) (channel-look engine; the command is in the file), `scenes/demo/` (HyperFrames keyframes over a real demo clip). Keep the subject between y=220 and y=1000 (captions and avatar).
3. Add `"clip": "scenes/out/vox.mp4"` (and `"clip_from"` seconds) to a beat, then `python reel.py --edit edits/x.json`.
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

## Stakes (2026-12-27)
Order: clip, question, promise, the normal way as one person's loss, proof, WORST MOMENT (one what-if line: Picture / Imagine / Think of, no "I", no number), answer, CTA.
`talk.synth_script` holds 0.8 s of silence before the answer (about 0.5 s after the speed-up). `score.py` plays a tense track under the worst line, stops dead in the pause, and starts the win track on the answer.
`hookwriter.label` reads the answer and worst line off the script when the model miscopies them; `in_facts` stops the judge from calling a fact an invention.
The worst line always gets a dark scene (`scenes.DARK`: last_light, rain_call, let_go), whose light dies when the voice stops; the director marks that pause as `held` and keeps joke sounds and waving off it. Scenes marked ONLY are never a random fallback.

## Topics (2026-12-27)
The owner called a reel about not losing a game save "really dumb": every game does that. A topic must make a stranger say "wait, it can do THAT?". Topics carry a handwritten `SCRIPT:` line, spoken word for word (the machine writer only runs without one). After adding topics run `doppler run -p philosopher-pipeline -c dev -- python scripts/vet_topics.py`; anything marked SO WHAT goes to `scripts/topics/retired/` unless the owner asked for it. The final reviewer also rejects ordinary boasts.
Every handwritten sentence also has a hand-picked picture: add the topic to `PICKS` in `scripts/pick_pictures.py`, run it, commit `assets/scenes/pictures.json`. A test fails when a sentence has none.

## It runs without us (2026-12-27)
The daily job renders twice at most, and `scripts/check_reel.py` refuses a reel with missing music, no silence before the answer, a black or frozen picture or a cut-off end. A second run at 04:23 IST tries again when the first left nothing. Only then does an issue "No reel today" appear. "Reel topics are running out" appears at 5 left. When a new kind of fault ships, add it to `check_reel.py` with a test, do not just fix that reel. Test renders must be named `test-...`: `batch.py` keeps those out of the upload folder. Music comes from `themes/` in the private clips repo.
