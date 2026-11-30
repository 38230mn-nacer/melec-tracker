@echo off
rem Synchronisation manuelle du planning (double-clic).
where py >nul 2>nul && (py -3 "%~dp0sync_planning.py" %*) || (python "%~dp0sync_planning.py" %*)
pause
