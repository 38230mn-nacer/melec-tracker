@echo off
chcp 65001 >nul
rem Synchronisation manuelle + diagnostic lisible (console). Usage avancé : SYNCHRONISER_PLANNING.cmd etat ^| diagnostic ^| intitules ^| accepter
set "CLI=%~dp0scripts\nacer-planning\planning.py"
set "CMD=%~1"
if "%CMD%"=="" set "CMD=sync"
where py >nul 2>nul && (py -3 "%CLI%" %CMD% %2 %3) || (python "%CLI%" %CMD% %2 %3)
echo.
pause
