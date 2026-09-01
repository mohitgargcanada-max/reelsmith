# Batch Reel Jobs

One folder per reel. Copy `_template/` to a new folder (e.g. `jobs/spring_launch/`) and fill it in.

## Project rule: every reel tells one continuous story

No visible breaks, no jump cuts, no repeats. Concretely, enforced in `studio_app.py`:

- A video source shorter than its allotted scene time is never looped back to frame 0 to fill the
  gap - that reads as a jump/restart mid-story. It freezes on its last frame instead.
- Every scene-to-scene change is a crossfade, never a hard cut.

If you're adding new scene-building logic, keep both of these - a "quick fix" that loops or hard-cuts
will look broken even if the render succeeds without errors.

## 1. Start the studio (once per session)

```powershell
.\start-reel-studio.ps1
```

Leave that window open. First request loads the Chatterbox model (~4 min on this
machine); every reel after that reuses the already-loaded model, so keep the
window running instead of restarting it per reel.

## 2. Fill in the job folder

- `brief.txt` - 1-2 sentences describing the product (name, materials/scent, what makes it special).
- `mood.txt` - one of `neutral`, `warm`, `energetic`, `calm`, `story`, `urgent`.
- `reference.txt` - the exact voice reference filename from `input/`, e.g. `YourName - Warm Introduction.m4a`.
- `script.txt` (optional) - write the narration yourself to skip AI scripting entirely (free, deterministic).
  Delete this file (or leave it empty) to have OpenRouter draft it instead.
- `images/` - 3-8 product photos (`.jpg`/`.jpeg`/`.png`/`.webp`) or clips (`.mp4`/`.mov`/`.m4v`), named in the
  order they should appear (`01_...`, `02_...`).
- `config.json` (optional) - overrides for `mood_preset` (Chatterbox tone knobs), `exaggeration`, `cfg_weight`,
  `template` (`product_launch` / `testimonial` / `story` / `offer`), `caption_style` (`clean` / `bold` / `premium`),
  `caption_position` (`top-hook` / `center` / `lower-third`), `fps`, and the cloud engine options below.

## 3. AI scripting (optional, OpenRouter)

If `script.txt` is missing, `batch_reel.py` drafts one via OpenRouter and writes it into the caption file.

**Using the Studio GUI directly?** Click **Settings** (top of the page) and paste your OpenRouter,
ElevenLabs, and/or Veo/Gemini keys there instead - each has an Edit/Save/Test button, keys are
masked once saved, stored locally in `config/api_keys.json` (gitignored, never committed), and take
effect immediately with no restart. This only covers the GUI's own buttons (Generate with AI, the
cloud voice engine, the AI hero clip panel) - `batch_reel.py` is a separate CLI process and still
needs the environment variable set as below.

Set your key once per shell session (never commit it, never paste it into chat). `$env:` is fine if
you're running `batch_reel.py` yourself in that same terminal window right after:

```powershell
$env:OPENROUTER_API_KEY = "sk-or-..."
```

If Claude is the one running the pipeline in a separate session, `$env:` won't be visible to it -
use `setx OPENROUTER_API_KEY "sk-or-..."` instead (persists to your Windows user environment; needs
one terminal/session restart to take effect, and the key stays saved there afterward - a real
tradeoff against the session-scoped `$env:` above).

- Draft pass uses a **free** OpenRouter model by default (auto-picked from the live `:free` model list) -
  pass `--draft-model <id>` to pin one.
- Optional **reviewer** pass: pass `--reviewer-model <id>` (a stronger paid model, e.g.
  `anthropic/claude-3.5-haiku`) to have it tighten the free draft for emotional pull and a stronger CTA before
  it goes to voice generation. Skip this flag to stay fully free.

## 3b. Cloud engines (optional, per job - costs real money)

Both default to local/manual (free, private, slower). Set these in `config.json` to opt a specific job into
the cloud path instead - nothing changes unless you set them.

**`"voice_engine": "cloud"`** - uses ElevenLabs instead of local Chatterbox. Seconds instead of minutes, but
Rachna's reference clip gets uploaded to ElevenLabs' servers to create the clone (one-time per named voice -
the resulting `voice_id` is cached in `input/.elevenlabs_voice_ids.json` so it isn't recreated every run).
Requires `ELEVENLABS_API_KEY` set the same way as `OPENROUTER_API_KEY` above (`setx` if Claude is
running the pipeline, `$env:` if you're running it yourself in the same window).

**`"hero_engine": "cloud"`** - generates the hero clip via Veo (`veo-3.1-lite-generate-preview`, ~$0.08/sec at
1080p) instead of you manually using Flow. Also set `"hero_prompt"` (required) describing the motion/scene,
optionally `"hero_source_image"` (defaults to the first image in `images/`) and `"hero_duration"` (default 6).
For a likeness/avatar shot, set `"avatar_image"` to a second reference photo (e.g. of Rachna) in `images/` -
this rides along as a Veo reference image for consistency, best-effort (less thoroughly tested than the
single-image path - check the output before trusting it). Requires the `GEMINI_API_KEY` you already have set.

The generated clip is saved as `images/00_ai_hero.mp4` and becomes the first scene automatically.

## 4. Run it

```powershell
python app/batch_reel.py jobs/spring_launch --reviewer-model anthropic/claude-3.5-haiku
```

Output lands in `ready_to_post/<job_name>/`: `reel.mp4` (1080x1920, captioned, voiced) and `caption.txt`
(script + hashtags) - ready to drop into Meta Business Suite's scheduler.

## Notes

- Re-running the same job reuses any voice clip already generated for that exact reference + text + mood +
  settings (content-hash cache in `output/chunk_cache/`) - editing only the images costs no extra CPU time on
  the voice.
- `_smoketest/` is a pipeline sanity check, not a real product job - ignore it for real content.
