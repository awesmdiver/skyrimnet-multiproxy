@echo off
rem MultiProxy "does it work on my card" check. Double-click this file. It installs nothing: it uses a Python you already have, or fetches a private copy into a temporary folder and deletes it.
setlocal
cd /d "%~dp0"
title MultiProxy card check
set "PYEXE="
where py >nul 2>nul && py -3 -c "import sys;sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>nul && set "PYEXE=py -3"
if not defined PYEXE (
  where python >nul 2>nul && python -c "import sys;sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>nul && set "PYEXE=python"
)
if not defined PYEXE (
  echo No Python 3.10 or newer was found. The check will fetch a private copy from python.org into a temporary folder, and delete it when it is done.
  set "PYDIR=%TEMP%\multiproxy-card-check-python"
  if not exist "%PYDIR%\python.exe" (
    powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $z=Join-Path $env:TEMP 'multiproxy-card-check-python.zip'; Invoke-WebRequest 'https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip' -OutFile $z; if ((Get-FileHash $z -Algorithm SHA256).Hash.ToLower() -ne '90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159') { Remove-Item $z; throw 'The download did not pass its safety check.' }; Expand-Archive $z -DestinationPath '%PYDIR%' -Force; Remove-Item $z"
  )
  if exist "%PYDIR%\python.exe" set "PYEXE=%PYDIR%\python.exe"
)
if not defined PYEXE (
  echo Sorry, the check could not find or fetch Python. Nothing was installed.
  pause
  exit /b 1
)
%PYEXE% "%~dp0card-check.py" %*
set "RC=%ERRORLEVEL%"
if exist "%TEMP%\multiproxy-card-check-python" rmdir /s /q "%TEMP%\multiproxy-card-check-python"
pause
exit /b %RC%
