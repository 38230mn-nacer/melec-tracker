@echo off
chcp 65001 >nul
rem NACER OS - installation guidée de la synchronisation du planning (sans droits administrateur)
setlocal
set "APP=%~dp0scripts\nacer-planning\assistant.py"
where pyw >nul 2>nul && (pyw -3 -c "import tkinter" >nul 2>nul) && (start "" pyw -3 "%APP%" & exit /b 0)
where pythonw >nul 2>nul && (python -c "import tkinter, sys; sys.exit(sys.version_info < (3, 8))" >nul 2>nul) && (start "" pythonw "%APP%" & exit /b 0)
echo.
echo  Python 3 (avec tkinter) est introuvable sur ce PC.
echo.
echo  1. Verifie d'abord que la charte informatique de l'etablissement autorise son installation.
echo  2. Installe Python depuis https://www.python.org/downloads/windows/
echo     - coche "Add python.exe to PATH" ;
echo     - choisis l'installation "pour moi seulement" : aucun droit administrateur n'est necessaire.
echo  3. Relance INSTALLER_PLANNING.cmd.
echo.
echo  Sans Python : importe le planning a la main dans Brief eleve (onglet Sections, fichier .ics ou .csv).
echo.
pause
