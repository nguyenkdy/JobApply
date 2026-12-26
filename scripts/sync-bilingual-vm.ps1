# Deploy the Unified Bilingual Ordinal Ranker (EN + VI + Cross-Lingual) to MyServer and publish 80 real Vietnamese JDs.
# Run only after the user has confirmed MyServer is open in VMware Workstation (see AGENTS.md).
param(
    [string]$VmUser = "myserver",
    [string]$VmIp = "192.168.123.136",
    [string]$RemoteDir = "~/JobApply",
    [switch]$SkipPublish,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$Checksums = [ordered]@{
    "data/bilingual/bilingual-ordinal-multiview.joblib" = "6508455f0ac8b139179dd665948246fe15a55897b6f9be36d6e6d227e1982ef0"
    "data/bilingual/e5-small/e5-small.onnx"             = "36df9fd20807acd49e676009a17691cdde3a04581be2fdd63a506a5e19f4bdcc"
    "data/bilingual/e5-small/tokenizer.json"            = "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"
}
$Files = @(
    "compose.yaml",
    ".env.example",
    "services/matching/main.py",
    "services/account/main.py",
    "scripts/bilingual_terms.tsv",
    "scripts/bilingual_text.py",
    "scripts/e5_onnx.py",
    "scripts/bilingual_ranker.py",
    "scripts/professional_cv.py",
    "frontend/nginx.conf",
    "frontend/Dockerfile",
    "frontend/index.html",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/vite.config.js",
    "frontend/src"
) + @($Checksums.Keys)

$KeyPath = Join-Path $RepoRoot ".tools\ssh\jobapply_vm"
$SshArgs = ""
if (Test-Path -LiteralPath $KeyPath) { $SshArgs = "-i `"$KeyPath`" " }

Push-Location $RepoRoot
$TarPath = Join-Path $env:TEMP ("jobapply-bilingual-sync-" + [guid]::NewGuid().ToString("N") + ".tar")
try {
    foreach ($rel in $Files) {
        if (-not (Test-Path -LiteralPath $rel)) { throw "Thiếu tệp bắt buộc trước khi đồng bộ: $rel" }
    }
    $Verify = @()
    foreach ($entry in $Checksums.GetEnumerator()) {
        $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $entry.Key).Hash.ToLowerInvariant()
        if ($actual -ne $entry.Value) { throw "SHA-256 của $($entry.Key) không khớp ($actual != $($entry.Value))." }
        $Verify += "$($entry.Value)  $($entry.Key)"
    }

    & "$env:SystemRoot\System32\tar.exe" -cf $TarPath @Files
    if ($LASTEXITCODE -ne 0) { throw "Đóng gói tar thất bại (mã lỗi $LASTEXITCODE)." }
    if ($DryRun) {
        Write-Host "DryRun OK. Đã xác thực SHA-256 và đóng gói đầy đủ các tệp:" -ForegroundColor Green
        & "$env:SystemRoot\System32\tar.exe" -tf $TarPath
        return
    }

    $SetUrl = "if grep -q '^MATCHING_SERVICE_URL=' .env; then sed -i 's#^MATCHING_SERVICE_URL=.*#MATCHING_SERVICE_URL=http://matching:8000#' .env; else echo 'MATCHING_SERVICE_URL=http://matching:8000' >> .env; fi"
    $RemoteCmd = "set -eu; cd $RemoteDir; mkdir -p data/bilingual/e5-small; tar -xf -; printf '%s\n' '$($Verify -join "' '")' | sha256sum -c -; $SetUrl; docker compose --profile ml up -d --build --wait matching account frontend; docker compose ps"
    Write-Host "Đang đồng bộ mô hình song ngữ lên $VmUser@$VmIp ($RemoteDir)..." -ForegroundColor Cyan
    $Proc = Start-Process -NoNewWindow -Wait -PassThru -FilePath "ssh" -ArgumentList "${SshArgs}$VmUser@$VmIp `"$RemoteCmd`"" -RedirectStandardInput $TarPath
    if ($Proc.ExitCode -ne 0) { throw "Đồng bộ hoặc khởi động matching/account trên VM thất bại (mã lỗi $($Proc.ExitCode))." }
    Write-Host "Service matching song ngữ & account đã cập nhật và sẵn sàng!" -ForegroundColor Green

    if (-not $SkipPublish) {
        $PyExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
        & $PyExe -X utf8 scripts/publish_bilingual_vi_jobs.py --base-url "http://${VmIp}:8080/api"
        if ($LASTEXITCODE -ne 0) { throw "Đăng 80 JD tiếng Việt thất bại (mã lỗi $LASTEXITCODE)." }
    }
}
finally {
    if (Test-Path -LiteralPath $TarPath) { Remove-Item -LiteralPath $TarPath -Force -ErrorAction SilentlyContinue }
    Pop-Location
}
