param(
    [switch]$Gpu,
    [switch]$All,
    [string]$Iscc = "D:\Other\Inno Setup Compiler\ISCC.exe"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Dist = Join-Path $Root "dist\StarHuanOCR"
$InstallerDir = Join-Path $Root "dist\installer"

if (-not (Test-Path $Python)) {
    throw "找不到虚拟环境：$Python"
}

$issText = Get-Content (Join-Path $Root "build\StarHuanOCR.iss") -Raw
if ($issText -match '#define MyAppVersion "([^"]+)"') {
    $Version = $Matches[1]
} else {
    throw "无法从 build\StarHuanOCR.iss 读取版本号"
}

function Use-Runtime([bool]$UseGpu) {
    # 两个包共用 onnxruntime 目录：先全部卸载再装目标版本，避免残留文件互相破坏
    foreach ($pkg in @("onnxruntime", "onnxruntime-directml")) {
        & $Python -m pip uninstall -y --quiet $pkg | Out-Null
    }
    if ($UseGpu) {
        Write-Host "==> 切换到 onnxruntime-directml（GPU 版）"
        & $Python -m pip install --quiet --upgrade onnxruntime-directml
    } else {
        Write-Host "==> 切换到 onnxruntime（CPU 版）"
        & $Python -m pip install --quiet onnxruntime==1.31.1
    }
    if ($LASTEXITCODE -ne 0) { throw "pip 安装运行库失败" }
}

function Build-Variant([bool]$UseGpu) {
    Use-Runtime $UseGpu

    if (Test-Path $Dist) {
        Write-Host "==> 清理旧产物 $Dist"
        try {
            Remove-Item $Dist -Recurse -Force -ErrorAction Stop
        } catch {
            Write-Host "==> 删除失败（可能有进程占用），尝试结束同名进程后重试" -ForegroundColor Yellow
            Get-Process StarHuanOCR -ErrorAction SilentlyContinue | Stop-Process -Force
            Start-Sleep -Seconds 2
            Remove-Item $Dist -Recurse -Force -ErrorAction Stop
        }
    }

    Write-Host "==> PyInstaller"
    & $Python -m PyInstaller `
        --noconfirm --clean `
        --distpath (Join-Path $Root "dist") `
        --workpath (Join-Path $Root "build\work") `
        (Join-Path $Root "build\StarHuanOCR.spec")
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 失败" }

    if ($UseGpu) {
        $Dml = Join-Path $Root ".venv\Lib\site-packages\onnxruntime\capi\DirectML.dll"
        $Target = Join-Path $Root "dist\StarHuanOCR\_internal\onnxruntime\capi"
        if ((Test-Path $Dml) -and (Test-Path $Target)) {
            Copy-Item $Dml $Target -Force
            Write-Host "==> 已补拷 DirectML.dll"
        }
    }

    if (-not (Test-Path $Iscc)) {
        Write-Host "==> 未找到 ISCC：$Iscc，跳过安装包编译" -ForegroundColor Yellow
        return
    }

    Write-Host "==> Inno Setup"
    $setup = Join-Path $InstallerDir "StarHuanOCR_Setup_v${Version}.exe"
    $gpuSetup = Join-Path $InstallerDir "StarHuanOCR_Setup_v${Version}_gpu.exe"
    $cpuBackup = Join-Path $InstallerDir "StarHuanOCR_Setup_v${Version}_cpu_tmp.exe"
    # ISCC 输出名固定为 CPU 包文件名：编译 GPU 包前先把 CPU 包挪开，编译完再挪回来
    if ($UseGpu -and (Test-Path $setup)) {
        Move-Item $setup $cpuBackup -Force
    }
    & $Iscc (Join-Path $Root "build\StarHuanOCR.iss") | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "ISCC 失败" }
    if ($UseGpu) {
        Move-Item $setup $gpuSetup -Force
        if (Test-Path $cpuBackup) {
            Move-Item $cpuBackup $setup -Force
        }
    }
    Write-Host "==> 安装包完成"
}

$variants = @($false)
if ($All) {
    $variants = @($false, $true)
} elseif ($Gpu) {
    $variants = @($true)
}

try {
    foreach ($variant in $variants) {
        Build-Variant $variant
    }
} finally {
    if ($Gpu -or $All) {
        # 结束时恢复 CPU 运行库，保持开发环境默认可跑、可测试
        Use-Runtime $false
    }
}

Write-Host "==> 完成：$(Join-Path $Dist 'StarHuanOCR.exe')"
