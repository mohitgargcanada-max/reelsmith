# Rebuild `cloning` (Reelsmith) after the laptop copy is deleted

Written 2026-12-13, before the folder `C:\Users\mohit\cloning` was removed to free disk.
The project has three parts, and each comes back from a different place.

| Part | Where it is now | How to get it back |
|---|---|---|
| Code, docs, photos tracked in git ("candle pics", "rachna pic", etc.) | GitHub `mohitgargcanada-max/reelsmith`, branch `main`. Checked 2026-12-13: 0 unpushed commits, no uncommitted changes. | `git clone https://github.com/mohitgargcanada-max/reelsmith.git cloning` |
| Generated content that is NOT in git: `output\` (345 MB), `render_jobs\` (73 MB), `ready_to_post\` (39 MB), `jobs\` (~28 MB), `input\` (15 MB), `logs\`, `Bouquet_candle_with_light_202607271903.mp4`, `.crisp\` | Encrypted restic backup on Google Drive. Repo `rclone:aurora_gdrive:aurora-restic`, tag `laptop-cloning-20261213`, **snapshot `079752d0`**: 637 files, 507 MB. Verified 2026-12-13: the mp4 restored and its SHA256 matched the original. | See "Restore the content" below |
| AI models: `models\chatterbox\` (3.0 GB, ResembleAI Chatterbox from Hugging Face) | Not backed up on purpose; downloaded again automatically | See "Get the models back" below |

Left out of the backup: `models\`, `__pycache__`, `.venv`, `node_modules`, `.env*`, `*.pem`, `*.key`, `*credential*`.
API keys such as OpenRouter or the cloud-video key must be entered again by hand. They live in your vault, never in the backup.

## 1. Code
```powershell
git clone https://github.com/mohitgargcanada-max/reelsmith.git C:\Users\mohit\cloning
cd C:\Users\mohit\cloning
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
You also need ffmpeg on PATH and about 8 GB of RAM. Chatterbox has been run inside Ubuntu-22.04 under WSL2; see the repo README, "Requirements".

## 2. Get the models back (no backup needed)
`app\clone_voice_chatterbox.py` calls `ChatterboxTTS.from_pretrained(device="cpu")`, which downloads the model from Hugging Face into `models\chatterbox` (`MODEL_CACHE`) on first use.
Start the studio once and let the first request finish loading. That takes a few minutes and about 3 GB of download:
```powershell
python app\studio_app.py
```
`models\openvoice-v2` was empty, so there's nothing to restore there.

## 3. Restore the content (videos, jobs, ready-to-post reels)
On a machine with restic, rclone and the `aurora_gdrive` remote, plus the password file `~\.aurora-backup\restic-password.txt`:
```powershell
$env:RESTIC_REPOSITORY = "rclone:aurora_gdrive:aurora-restic"
$env:RESTIC_PASSWORD_FILE = "$HOME\.aurora-backup\restic-password.txt"
restic snapshots --tag laptop-cloning-20261213
restic restore <snapshot-id> --target C:\restore-cloning
```
Then copy `output`, `render_jobs`, `ready_to_post`, `jobs`, `input` and the `.mp4` from `C:\restore-cloning\C\Users\mohit\cloning\` into the cloned folder.
In Git Bash, set `MSYS_NO_PATHCONV=1` first so the `/C/...` paths aren't rewritten.
