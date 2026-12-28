@echo off
REM ============================================================
REM  打包 shottrim 为单文件 Windows 可执行程序
REM  用法：双击或在命令行运行 build.bat
REM  产物：dist\Shottrim.exe
REM
REM  注意：numpy/scipy 预编译包可能使用较新 CPU 指令集，
REM  需在老 CPU 上运行时，请在打包前用与目标机一致的 Python
REM  环境安装依赖（例如 cp 版本 / 无 AVX 的 wheel）。
REM ============================================================
setlocal

where python >nul 2>nul
if errorlevel 1 (
    echo 未找到 python，请先安装 Python 3.9+ 并加入 PATH
    pause
    exit /b 1
)

echo [1/3] 安装依赖与 PyInstaller ...
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
    echo 依赖安装失败
    pause
    exit /b 1
)

echo [2/3] 打包 ...
python -m PyInstaller --noconfirm --onefile --windowed --name Shottrim shottrim.py
if errorlevel 1 (
    echo 打包失败
    pause
    exit /b 1
)

echo [3/3] 完成
echo 输出: dist\Shottrim.exe
pause
