@echo off
chcp 65001 >nul
python -m pip install -r requirements.txt
if errorlevel 1 goto :err
python -m PyInstaller --noconfirm --clean --onefile --noconsole --name ClippingLab5 --collect-all customtkinter main.py
if errorlevel 1 goto :err
echo.
echo Готово: dist\ClippingLab5.exe
goto :eof
:err
echo.
echo Сборка не удалась
exit /b 1
