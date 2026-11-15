@echo off
setlocal
title ORVYN Studio Offline Update
set "ORVYN_APP="
for /f "tokens=2,*" %%A in ('reg.exe query "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\ORVYN Studio" /v InstallLocation /reg:64 2^>nul') do if /I "%%A"=="REG_SZ" set "ORVYN_APP=%%~B"
if not defined ORVYN_APP goto missing
if not exist "%ORVYN_APP%\engine\python\python.exe" goto missing
if not exist "%~dp0update.zip" goto extract
if not exist "%~dp0apply.py" goto extract
echo Updating ORVYN Studio...
"%ORVYN_APP%\engine\python\python.exe" -IB "%~dp0apply.py" "%ORVYN_APP%" "%~dp0update.zip"
set "UPDATE_RESULT=%ERRORLEVEL%"
goto done

:missing
echo Install ORVYN Studio with the complete offline kit first.
set "UPDATE_RESULT=1"
goto done

:extract
echo Extract the whole ORVYN update ZIP to a folder first.
set "UPDATE_RESULT=1"

:done
if /I not "%~1"=="/S" pause
exit /b %UPDATE_RESULT%
