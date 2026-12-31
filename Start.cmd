@echo off
setlocal
cd /d "%~dp0"
title PulseDesk - Setup and launch
if defined CONDA_PREFIX if exist "%CONDA_PREFIX%\python.exe" (
  set "PYHOME=%CONDA_PREFIX%"
  goto conda
)
if exist "%USERPROFILE%\anaconda3\python.exe" (
  set "PYHOME=%USERPROFILE%\anaconda3"
  goto conda
)
if exist "%USERPROFILE%\miniconda3\python.exe" (
  set "PYHOME=%USERPROFILE%\miniconda3"
  goto conda
)
py -3 -c "import tkinter" >nul 2>&1
if not errorlevel 1 (
  py -3 launch.py %*
  goto done
)
python -c "import tkinter" >nul 2>&1
if not errorlevel 1 (
  python launch.py %*
  goto done
)
echo Install 64-bit Python 3.11 to 3.13 with Tcl/Tk, or use an Anaconda Prompt.
pause
exit /b 1
:conda
set "PATH=%PYHOME%;%PYHOME%\Library\bin;%PYHOME%\Scripts;%PATH%"
"%PYHOME%\python.exe" launch.py %*
:done
if errorlevel 1 (
  echo.
  echo PulseDesk could not start. Review the message above and README.md.
  pause
  exit /b 1
)
endlocal
