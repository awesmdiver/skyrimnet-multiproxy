<#
.SYNOPSIS
    Builds and runs the SkyrimNet link tests (plain cl.exe via vcvars, no game needed).

.DESCRIPTION
    Compiles the REAL ../../src/skyrimnet_events.cpp, skyrimnet_link.cpp and multiproxy_channel.cpp
    with a stand-in SkyrimNet and a stand-in MultiProxy, so it tests the source the mod ships.
    Edit $vcvars if your Visual Studio lives somewhere else.
#>

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$vcvars = "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat"
if (-not (Test-Path $vcvars)) {
    Write-Host "Couldn't find vcvars64.bat at the expected path -- edit `$vcvars in this script." -ForegroundColor Red
    exit 1
}
New-Item -ItemType Directory -Force -Path bin | Out-Null

$src = "..\..\src"
cmd /c "`"$vcvars`" >nul && cl /nologo /EHsc /std:c++20 /utf-8 /W4 /WX /I `"$src`" test_skyrimnet_link.cpp $src\skyrimnet_events.cpp $src\skyrimnet_link.cpp $src\multiproxy_channel.cpp /Fo:bin\ /Fe:bin\test_skyrimnet_link.exe /link ws2_32.lib mswsock.lib shell32.lib ole32.lib oleaut32.lib uuid.lib"
if ($LASTEXITCODE -ne 0) { Write-Host "Build failed" -ForegroundColor Red; exit 1 }

& .\bin\test_skyrimnet_link.exe
exit $LASTEXITCODE
