# Deploy the Vietnamese ranker (service matching-vi) to the JobApply VM and publish the Vietnamese demo JDs.
# Run only after the user has started MyServer in VMware Workstation (see AGENTS.md).
#   powershell -File scripts/sync-vn-vm.ps1 -DryRun      # check files and checksums, send nothing
#   powershell -File scripts/sync-vn-vm.ps1              # deploy + switch account to matching-vi + publish JDs
#   powershell -File scripts/sync-vn-vm.ps1 -Revert      # switch account back to the English ranker
param(
    [string]$VmUser = "myserver",
    [string]$VmIp = "192.168.123.136",
    [string]$RemoteDir = "~/JobApply",
    [switch]$SkipPublish,
    [switch]$Revert,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$Serving = "data/vietnam-jobs/serving"
$Checksums = [ordered]@{
    "$Serving/ranker.joblib"  = "9f8b53f76a67fcce207a8893b6648d184cf74601647b83ba9903ff58fcc62242"
    "$Serving/e5-small.onnx"  = "36df9fd20807acd49e676009a17691cdde3a04581be2fdd63a506a5e19f4bdcc"
    "$Serving/tokenizer.json" = "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"
}
$Files = @(
    "compose.yaml",
    ".env.example",
    "services/matching/main.py",
    "services/matching/Dockerfile.vi",
    "scripts/vn-serving-requirements.txt",
    "scripts/professional_cv.py",
    "scripts/vn_cv_scrub.py",
    "scripts/vn_jobs_prepare.py",
    "scripts/vn_matching_eval.py",
    "scripts/vn_occupations.py",
    "scripts/vn_occupations.tsv",
    "scripts/vn_production_ranker.py"
) + @($Checksums.Keys)

$KeyPath = Join-Path $RepoRoot ".tools\ssh\jobapply_vm"
$SshArgs = ""
if (Test-Path -LiteralPath $KeyPath) { $SshArgs = "-i `"$KeyPath`" " }

Push-Location $RepoRoot
$TarPath = Join-Path $env:TEMP ("jobapply-vn-sync-" + [guid]::NewGuid().ToString("N") + ".tar")
try {
    if ($Revert) {
        $RemoteCmd = "set -eu; cd $RemoteDir; sed -i 's#^MATCHING_SERVICE_URL=.*#MATCHING_SERVICE_URL=http://matching:8000#' .env; docker compose up -d --wait account; docker compose ps"
        if ($DryRun) { Write-Host "DryRun: $RemoteCmd"; return }
        $Proc = Start-Process -NoNewWindow -Wait -PassThru -FilePath "ssh" -ArgumentList "${SshArgs}$VmUser@$VmIp `"$RemoteCmd`""
        if ($Proc.ExitCode -ne 0) { throw "Chuyển về mô hình tiếng Anh thất bại (mã lỗi $($Proc.ExitCode))." }
        Write-Host "Account đã dùng lại matching tiếng Anh." -ForegroundColor Green
        return
    }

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
        Write-Host "DryRun OK. Các tệp trong gói đồng bộ:" -ForegroundColor Green
        & "$env:SystemRoot\System32\tar.exe" -tf $TarPath
        return
    }

    $SetUrl = "if grep -q '^MATCHING_SERVICE_URL=' .env; then sed -i 's#^MATCHING_SERVICE_URL=.*#MATCHING_SERVICE_URL=http://matching-vi:8000#' .env; else echo 'MATCHING_SERVICE_URL=http://matching-vi:8000' >> .env; fi"
    $RemoteCmd = "set -eu; cd $RemoteDir; mkdir -p $Serving; tar -xf -; printf '%s\n' '$($Verify -join "' '")' | sha256sum -c -; $SetUrl; docker compose --profile vi up -d --build --wait matching-vi account; docker compose ps"
    Write-Host "Đang đồng bộ mô hình tiếng Việt (~470 MB) lên $VmUser@$VmIp ($RemoteDir)..." -ForegroundColor Cyan
    $Proc = Start-Process -NoNewWindow -Wait -PassThru -FilePath "ssh" -ArgumentList "${SshArgs}$VmUser@$VmIp `"$RemoteCmd`"" -RedirectStandardInput $TarPath
    if ($Proc.ExitCode -ne 0) { throw "Đồng bộ hoặc khởi động matching-vi trên VM thất bại (mã lỗi $($Proc.ExitCode))." }
    Write-Host "matching-vi đang chạy; account đã chuyển sang mô hình tiếng Việt." -ForegroundColor Green

    if (-not $SkipPublish) {
        $PyExe = Join-Path $RepoRoot ".tools\vn-env\Scripts\python.exe"
        & $PyExe -X utf8 -m scripts.vn_publish_jobs publish --base-url "http://${VmIp}:8080/api"
        if ($LASTEXITCODE -ne 0) { throw "Đăng JD tiếng Việt thất bại (mã lỗi $LASTEXITCODE)." }
    }
}
finally {
    if (Test-Path -LiteralPath $TarPath) { Remove-Item -LiteralPath $TarPath -Force -ErrorAction SilentlyContinue }
    Pop-Location
}
