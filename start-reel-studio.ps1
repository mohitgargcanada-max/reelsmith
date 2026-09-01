$ErrorActionPreference = "Stop"
$Root = "C:\Users\Mohit\cloning"
$Log = Join-Path $Root "logs\reel-studio.log"
try {
  $distros = wsl --list --quiet
  if ($distros -notmatch "Ubuntu-22.04") { throw "Ubuntu-22.04 WSL distribution is not installed." }
  wsl -d Ubuntu-22.04 -u root -- test -d /root/voice-cloning-envs/chatterbox
  if ($LASTEXITCODE -ne 0) { throw "Missing Chatterbox environment: /root/voice-cloning-envs/chatterbox" }
  Write-Host "Starting Reel Studio at http://127.0.0.1:7870"
  Write-Host "First request loads the model (~4 min) - keep this window open, it stays warm for every reel after that."

  # WSL does not inherit Windows user env vars on its own - forward the cloud API keys
  # (set via setx on the Windows side) into the WSL bash session that actually runs the
  # server, so the GUI's cloud voice/hero/script buttons see them. Missing keys are just
  # omitted; the server treats them as "not set" and disables that cloud option.
  $cloudKeys = @("ELEVENLABS_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY")
  $cloudExports = ""
  foreach ($name in $cloudKeys) {
    $value = [System.Environment]::GetEnvironmentVariable($name, "User")
    if ($value) { $cloudExports += "export $name='$value'; " }
  }

  wsl -d Ubuntu-22.04 -u root -- bash -lc "source ~/voice-cloning-envs/chatterbox/bin/activate; export HF_HOME=/mnt/c/Users/Mohit/cloning/models/chatterbox; export TRANSFORMERS_CACHE=/mnt/c/Users/Mohit/cloning/models/chatterbox; export HF_HUB_DISABLE_XET=1; $cloudExports cd /mnt/c/Users/Mohit/cloning/app; python studio_app.py"
} catch {
  $_.Exception.Message | Tee-Object -FilePath $Log -Append
  Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
  Read-Host "Press Enter to close"
  exit 1
}
