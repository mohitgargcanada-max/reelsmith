# Batch Reel Jobs

One folder per reel. Copy `_template/` to a new folder (e.g. `jobs/spring_launch/`) and fill it in.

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
  `caption_position` (`top-hook` / `center` / `lower-third`), `fps`.

## 3. AI scripting (optional, OpenRouter)

If `script.txt` is missing, `batch_reel.py` drafts one via OpenRouter and writes it into the caption file.

Set your key once per shell session (never commit it, never paste it into chat):

```powershell
$env:OPENROUTER_API_KEY = "sk-or-..."
```

- Draft pass uses a **free** OpenRouter model by default (auto-picked from the live `:free` model list) -
  pass `--draft-model <id>` to pin one.
- Optional **reviewer** pass: pass `--reviewer-model <id>` (a stronger paid model, e.g.
  `anthropic/claude-3.5-haiku`) to have it tighten the free draft for emotional pull and a stronger CTA before
  it goes to voice generation. Skip this flag to stay fully free.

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
