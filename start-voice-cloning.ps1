$ErrorActionPreference = "Stop"
$Root = "C:\Users\Mohit\cloning"
$Log = Join-Path $Root "logs\startup.log"
try {
  $distros = wsl --list --quiet
  if ($distros -notmatch "Ubuntu-22.04") { throw "Ubuntu-22.04 WSL distribution is not installed." }
  wsl -d Ubuntu-22.04 -u root -- test -d /root/voice-cloning-envs/chatterbox
  if ($LASTEXITCODE -ne 0) { throw "Missing Chatterbox environment: /root/voice-cloning-envs/chatterbox" }
  Write-Host "Starting local UI at http://127.0.0.1:7860"
  wsl -d Ubuntu-22.04 -u root -- bash -lc "source ~/voice-cloning-envs/chatterbox/bin/activate; export HF_HOME=/mnt/c/Users/Mohit/cloning/models/chatterbox; export TRANSFORMERS_CACHE=/mnt/c/Users/Mohit/cloning/models/chatterbox; export HF_HUB_DISABLE_XET=1; cd /mnt/c/Users/Mohit/cloning/app; python web_app.py"
} catch {
  $_.Exception.Message | Tee-Object -FilePath $Log -Append
  Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
  Read-Host "Press Enter to close"
  exit 1
}
