@echo off
setlocal
pushd "%~dp0"
if exist "%~dp0GameplayClipper.exe" goto packaged
goto source

:packaged
set "PATH=%~dp0ffmpeg\bin;%PATH%"
if "%~1"=="" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0select_videos.ps1"
  set "RESULT=%ERRORLEVEL%"
) else (
  "%~dp0GameplayClipper.exe" %*
  set "RESULT=%ERRORLEVEL%"
)
echo.
pause
popd
exit /b %RESULT%

:source
where ffmpeg >nul 2>nul || (echo ERROR: Install FFmpeg and add ffmpeg.exe to PATH.& popd & exit /b 1)
where ffprobe >nul 2>nul || (echo ERROR: Install FFprobe and add ffprobe.exe to PATH.& popd & exit /b 1)
where python >nul 2>nul || (echo ERROR: Python 3 is required on PATH.& popd & exit /b 1)
if "%~1"=="" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0select_videos.ps1"
  set "RESULT=%ERRORLEVEL%"
  echo.
  pause
  popd
  exit /b %RESULT%
)
python clip.py %*
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
