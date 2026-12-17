@echo off
rem Сборка RasterLab4.exe (Windows). Нужен Python 3.8+ с tkinter.
chcp 65001 >nul
python -m pip install -r requirements.txt
if errorlevel 1 goto :err

rem --collect-all customtkinter: библиотека хранит темы и шрифты в своих файлах данных
python -m PyInstaller --noconfirm --clean --onefile --noconsole ^
    --name RasterLab4 ^
    --collect-all customtkinter ^
    main.py
if errorlevel 1 goto :err

echo.
echo Готово: dist\RasterLab4.exe
goto :eof

:err
echo.
echo Сборка не удалась, см. сообщения выше.
exit /b 1
