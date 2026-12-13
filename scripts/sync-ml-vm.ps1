param(
    [string]$VmUser = "myserver",
    [string]$VmIp = "192.168.123.136",
    [string]$RemoteDir = "~/JobApply",
    [switch]$SkipPublish100,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$ExpectedSha = "b4331bdab886cc384a2acfd266b778175f0da4b3370bb819094cfc37d8879cab"

$Files = @(
    "compose.yaml",
    "scripts/deploy-vm.sh",
    "scripts/ordinal_multiview_ranker.py",
    "scripts/evaluate_ordinal_multiview.py",
    "scripts/production_ranker.py",
    "services/matching/main.py",
    "frontend/nginx.conf",
    "frontend/src/jobSections.js",
    "frontend/src/jobSections.test.js",
    "frontend/src/main.jsx",
    "frontend/src/styles.css",
    "data/matching/ranking-order/ordinal-multiview.joblib"
)

Push-Location $RepoRoot
$TarPath = Join-Path $env:TEMP ("jobapply-ml-sync-" + [guid]::NewGuid().ToString("N") + ".tar")
try {
    foreach ($rel in $Files) {
        if (-not (Test-Path -LiteralPath $rel)) {
            throw "Thiếu tệp bắt buộc trước khi đồng bộ: $rel"
        }
    }

    $ActualSha = (Get-FileHash -Algorithm SHA256 -LiteralPath "data/matching/ranking-order/ordinal-multiview.joblib").Hash.ToLowerInvariant()
    if ($ActualSha -ne $ExpectedSha) {
        throw "SHA-256 của ordinal-multiview.joblib không khớp ($ActualSha != $ExpectedSha)."
    }

    & "$env:SystemRoot\System32\tar.exe" -cf $TarPath @Files
    if ($LASTEXITCODE -ne 0) {
        throw "Đóng gói tar thất bại (mã lỗi $LASTEXITCODE)."
    }

    $RemoteCmd = "set -eu; cd $RemoteDir; mkdir -p data/matching/ranking-order; tar -xf -; echo '$ExpectedSha  data/matching/ranking-order/ordinal-multiview.joblib' | sha256sum -c -; docker compose --profile ml up -d --build --wait matching frontend; docker compose ps"

    if ($DryRun) {
        Write-Host "DryRun OK. Các tệp trong gói đồng bộ:" -ForegroundColor Green
        & "$env:SystemRoot\System32\tar.exe" -tf $TarPath
        return
    }

    $KeyPath = Join-Path $RepoRoot ".tools\ssh\jobapply_vm"
    $SshArgs = ""
    if (Test-Path -LiteralPath $KeyPath) {
        $SshArgs = "-i `"$KeyPath`" "
        Write-Host "Đang đồng bộ mô hình ordinal-multiview.joblib và mã nguồn lên $VmUser@$VmIp ($RemoteDir) bằng SSH key dự án..." -ForegroundColor Cyan
    }
    else {
        Write-Host "Đang đồng bộ mô hình ordinal-multiview.joblib và mã nguồn lên $VmUser@$VmIp ($RemoteDir)..." -ForegroundColor Cyan
        Write-Host "Nhập mật khẩu SSH của VM khi được hỏi (chỉ nhập 1 lần, giữ nguyên toàn bộ DB và CV đã tải)." -ForegroundColor Yellow
    }

    $Proc = Start-Process -NoNewWindow -Wait -PassThru -FilePath "ssh" -ArgumentList "${SshArgs}$VmUser@$VmIp `"$RemoteCmd`"" -RedirectStandardInput $TarPath
    if ($Proc.ExitCode -ne 0) {
        throw "Đồng bộ hoặc khởi động lại container trên VM thất bại (mã lỗi $($Proc.ExitCode))."
    }

    Write-Host "Hoàn tất cập nhật Matching Service và Frontend trên http://${VmIp}:8080" -ForegroundColor Green

    if (-not $SkipPublish100) {
        $PyExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
        if (Test-Path -LiteralPath $PyExe) {
            Write-Host "Đang bổ sung JD đa ngành từ dataset để danh mục đạt đủ 100 JD đang tuyển..." -ForegroundColor Cyan
            & $PyExe "scripts/publish_dataset_100.py" --base-url "http://${VmIp}:8080/api" --target-total 100
            if ($LASTEXITCODE -ne 0) {
                throw "Đăng bổ sung JD lên danh mục 100 JD thất bại (mã lỗi $LASTEXITCODE)."
            }
        }
    }
}
finally {
    if (Test-Path -LiteralPath $TarPath) {
        Remove-Item -LiteralPath $TarPath -Force -ErrorAction SilentlyContinue
    }
    Pop-Location
}
