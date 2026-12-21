@echo off
chcp 65001 >nul
cd /d "%~dp0"

python -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>nul && (python start.py & goto :end)
py -3 -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>nul && (py -3 start.py & goto :end)

for %%V in (314 313 312 311 310) do (
    if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
        "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" start.py
        goto :end
    )
)

echo Python 3.10+ не найден. Установите Python с python.org и отметьте "Add to PATH".
:end
pause
