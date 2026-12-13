@echo off
setlocal
where py.exe >nul 2>&1
if errorlevel 1 goto use_python
py -3 -X utf8 -B "%~dp0install.py" %*
goto done
:use_python
python -X utf8 -B "%~dp0install.py" %*
:done
set "result=%errorlevel%"
if not "%result%"=="0" echo Check the messages above. Python 3.10+ is required.
if "%~1"=="" pause
exit /b %result%
