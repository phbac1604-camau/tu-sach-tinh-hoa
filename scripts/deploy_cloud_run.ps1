# Script trien khai Google Cloud Run Jobs + FastAPI Service cho Tu Sach Tinh Hoa
param(
  [string]$ProjectId = $env:GCP_PROJECT_ID,
  [string]$Region = "asia-southeast1",
  [string]$ImageName = "tusach-tinhhoa-prod"
)

$ErrorActionPreference = "Stop"
if (-not $ProjectId) {
  throw "Vui long truyen -ProjectId hoac thiet lap bien moi truong GCP_PROJECT_ID."
}

$RepoRoot = Resolve-Path "$PSScriptRoot\.."
$ImageUri = "gcr.io/$ProjectId/${ImageName}:latest"

Write-Host "[1/4] Build container image tu backend/Dockerfile..."
gcloud builds submit "$RepoRoot" --tag $ImageUri --config=- @"
steps:
- name: 'gcr.io/cloud-builders/docker'
  args: ['build', '-f', 'backend/Dockerfile', '-t', '$ImageUri', '.']
images: ['$ImageUri']
"@

Write-Host "[2/4] Tao / Cap nhat Cloud Run Job (tusach-pipeline-job)..."
gcloud run jobs deploy tusach-pipeline-job `
  --project $ProjectId `
  --region $Region `
  --image $ImageUri `
  --command "python","-m","backend.app.workers.cli_runner","--migrate" `
  --memory "2Gi" `
  --cpu "2" `
  --task-timeout "3600s" `
  --max-retries 1

Write-Host "[3/4] Trien khai Backend API & Authenticated Audio Proxy (tusach-api-service)..."
gcloud run deploy tusach-api-service `
  --project $ProjectId `
  --region $Region `
  --image $ImageUri `
  --memory "1Gi" `
  --cpu "1" `
  --port 8000

Write-Host "[4/4] Hoan tat! Cau hinh bien moi truong DATABASE_URL, GEMINI_API_KEY va Secrets tren Cloud Run Console."
