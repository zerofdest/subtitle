@echo off
setlocal
cd /d "%~dp0" || exit /b 1

if exist "%~dp0clean_info.py" (
    set "SCRIPT=%~dp0clean_info.py"
) else (
    echo ERROR: clean_info.py was not found in this folder.
    echo Place this BAT file next to the Python script.
    pause
    exit /b 1
)

py -3 "%SCRIPT%"
set "STATUS=%ERRORLEVEL%"
if not "%STATUS%"=="0" (
    echo ERROR: Python exited with code %STATUS%.
    goto :finish
)

git add -A
if errorlevel 1 goto :git_error

git commit -m "Update local files"
if errorlevel 1 goto :git_error

git push
if errorlevel 1 goto :git_error

set "STATUS=0"
goto :finish

:git_error
set "STATUS=%ERRORLEVEL%"
echo ERROR: Git exited with code %STATUS%.

:finish
echo.
pause
exit /b %STATUS%