<#
.SYNOPSIS
    Builds SkyrimNetMultiProxyActivity.dll with its licence file, and optionally adds both to the mod zip.

.PARAMETER BuildDir
    Where to build (not inside the repository).

.PARAMETER AddTo
    The mod zip to add the two files to (the one build-mod-package.ps1 made in the public repo). Never publishes anything.
#>
param([Parameter(Mandatory)][string]$BuildDir, [string]$AddTo)

$ErrorActionPreference = "Stop"
foreach ($need in "COMMONLIB_SSE_FOLDER", "VCPKG_ROOT") {
    if (-not (Test-Path "env:$need")) { throw "Set $need first." }
}
if (-not (Get-Command cl -ErrorAction SilentlyContinue)) { throw "Run this from an x64 Visual Studio developer prompt (cl is not on PATH)." }

cmake -S $PSScriptRoot -B $BuildDir -G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_TOOLCHAIN_FILE=$env:VCPKG_ROOT\scripts\buildsystems\vcpkg.cmake" -DVCPKG_TARGET_TRIPLET=x64-windows-static-md
if ($LASTEXITCODE -ne 0) { throw "cmake configure failed" }
cmake --build $BuildDir --target SkyrimNetMultiProxyActivity
if ($LASTEXITCODE -ne 0) { throw "build failed" }
$dll = Join-Path $BuildDir "SkyrimNetMultiProxyActivity.dll"

# The licence of everything built into the DLL travels with it.
$parts = [ordered]@{ "CommonLibSSE-NG" = Join-Path $env:COMMONLIB_SSE_FOLDER "LICENSE"; "OpenVR" = Join-Path $env:COMMONLIB_SSE_FOLDER "extern\openvr\LICENSE" }
Get-ChildItem (Join-Path $BuildDir "vcpkg_installed\x64-windows-static-md\share") -Directory | Where-Object Name -NotLike "vcpkg-*" | ForEach-Object {
    $file = Join-Path $_.FullName "copyright"
    if (Test-Path $file) { $parts[$_.Name] = $file }
}
$text = "SkyrimNetMultiProxyActivity.dll is MIT licensed, like the rest of MultiProxy. It is built with the following, under their own licences.`r`n"
foreach ($name in $parts.Keys) {
    if (-not (Test-Path $parts[$name])) { throw "No licence file for $name at $($parts[$name])" }
    $text += "`r`n==== $name ====`r`n`r`n" + (Get-Content $parts[$name] -Raw)
}
$notices = Join-Path $BuildDir "SkyrimNetMultiProxyActivity-licenses.txt"
Set-Content -Path $notices -Value $text -Encoding utf8
Write-Host "Built $dll"

if ($AddTo) {
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::Open((Resolve-Path $AddTo).Path, "Update")
    try {
        foreach ($file in $dll, $notices) {
            $entry = "SKSE/Plugins/" + (Split-Path $file -Leaf)
            $old = $zip.GetEntry($entry)
            if ($old) { $old.Delete() }
            [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $file, $entry, "Optimal") | Out-Null
        }
    } finally { $zip.Dispose() }
    Write-Host "Added to $AddTo"
    Write-Host ("SHA-256: " + (Get-FileHash $AddTo -Algorithm SHA256).Hash)
}
