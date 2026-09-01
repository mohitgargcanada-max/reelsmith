$ErrorActionPreference = "Stop"
$Root = "C:\Users\Mohit\cloning"
$Ref = Join-Path $Root "input\wife_reference.wav"
if (!(Test-Path $Ref)) { throw "Missing reference file: $Ref" }
wsl -d Ubuntu-22.04 -u root -- bash -lc "source ~/voice-cloning-envs/chatterbox/bin/activate; export HF_HOME=/mnt/c/Users/Mohit/cloning/models/chatterbox; export TRANSFORMERS_CACHE=/mnt/c/Users/Mohit/cloning/models/chatterbox; export HF_HUB_DISABLE_XET=1; python /mnt/c/Users/Mohit/cloning/app/clone_voice_chatterbox.py --reference /mnt/c/Users/Mohit/cloning/input/wife_reference.wav --text 'This is a local voice-cloning test for our Instagram content workflow.' --output /mnt/c/Users/Mohit/cloning/output/sample.wav --overwrite"
Write-Host "Generated: C:\Users\Mohit\cloning\output\sample.wav"
