@echo off
chcp 65001 >nul
rem Supprime : tâche planifiée, raccourci du Bureau, bouton du navigateur, lien protégé.
rem Les données du planning (Documents\NACER_OS\planning) sont CONSERVÉES, sauf réponse O ci-dessous.
set "CLI=%~dp0scripts\nacer-planning\planning.py"
set "ALL="
set /p "R=Supprimer aussi les donnees du planning (versions, historique, corrections) ? [o/N] "
if /i "%R%"=="o" set "ALL=--tout"
where py >nul 2>nul && (py -3 "%CLI%" desinstaller %ALL%) || (python "%CLI%" desinstaller %ALL%)
echo.
echo Brief eleve : onglet Sections, "Delier" pour retirer l'autorisation du dossier.
pause
