@echo off
echo ============================================================
echo  Xier Auto Click - Build EXE
echo ============================================================

echo [1/3] Installing dependencies...
python -m pip install -r requirements.txt

echo.
echo [2/3] Building EXE with PyInstaller...
python -m PyInstaller ^
  --onefile ^
  --windowed ^
  --name "Xier-Auto-Click" ^
  --hidden-import=cv2 ^
  --hidden-import=mss ^
  --hidden-import=mss.windows ^
  --hidden-import=pydirectinput ^
  --hidden-import=keyboard ^
  --hidden-import=PIL ^
  --hidden-import=PIL.Image ^
  --hidden-import=PIL.ImageTk ^
  --hidden-import=numpy ^
  xier_auto_click.py

echo.
echo [3/3] Done!
echo.
if exist "dist\Xier-Auto-Click.exe" (
    echo SUCCESS: dist\Xier-Auto-Click.exe is ready to share!
) else (
    echo ERROR: Build failed. Check the output above for errors.
)
echo.
pause
