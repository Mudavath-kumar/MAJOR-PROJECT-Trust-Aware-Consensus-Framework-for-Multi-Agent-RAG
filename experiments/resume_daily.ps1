<#
Daily resume for the Groq free-tier six-variant exploratory run.

Run from anywhere:
    powershell -ExecutionPolicy Bypass -File experiments\resume_daily.ps1

The sampler checkpoints every query. When Groq's 200,000 tokens-per-day cap is
hit, it stops cleanly; run this script again after the quota resets. Output is
appended to <OutputDir>\daily-resume.log.
#>
param(
    [string]$OutputDir = "experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4"
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

$python = Join-Path $repoRoot "ai-service\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Python venv not found at $python"
}
if (-not (Test-Path $OutputDir)) {
    throw "Output directory not found: $OutputDir (this script only resumes an existing run)"
}

# Same-model, no-fallback, offline-embedding settings the experiment contract requires.
$env:LLM_PROVIDER = "groq_free"
$env:USE_TF = "0"
$env:TRANSFORMERS_NO_TF = "1"
$env:HF_HUB_OFFLINE = "1"
$env:GROQ_TIMEOUT_RETRIES = "3"
$env:PYTHONUNBUFFERED = "1"

$log = Join-Path $OutputDir "daily-resume.log"
$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $log -Value "=== $stamp : resume started ==="

Write-Host "--- Status before this run ---"
& $python -m experiments.run_status --output-dir $OutputDir 2>&1 | Tee-Object -FilePath $log -Append

Write-Host "--- Resuming (stops by itself when the Groq daily quota is used up) ---"
& $python -m experiments.run_sampled_matrix `
    --dataset experiments/datasets/trustrag-v4-reviewed-paper.jsonl `
    --manifest experiments/datasets/trustrag-public-candidate-v4/trustrag-v1.manifest.json `
    --output-dir $OutputDir `
    --resume 2>&1 | Tee-Object -FilePath $log -Append

Write-Host "--- Status after this run ---"
& $python -m experiments.run_status --output-dir $OutputDir 2>&1 | Tee-Object -FilePath $log -Append

$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $log -Value "=== $stamp : resume finished ==="
