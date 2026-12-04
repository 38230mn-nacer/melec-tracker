"""Intégration Windows SANS droits administrateur : tâche planifiée (schtasks + XML), protocole « nacer-planning: »
(HKCU uniquement), raccourci sur le Bureau. Chaque fonction renvoie (succès, message) et ne lève pas d'exception :
une restriction de l'établissement (GPO, AppLocker) est signalée, jamais contournée.
"""
import datetime, os, pathlib, subprocess, sys
from xml.sax.saxutils import escape

TASK = "NACER OS - Planning"
PROTO = "nacer-planning"
HERE = pathlib.Path(__file__).resolve().parent.parent
CLI = HERE / "planning.py"


def pythonw():
    exe = pathlib.Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return str(w if w.exists() else exe)


def task_xml(hour="06:45", user=None, python=None, script=None):
    user = user or f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}".strip("\\")
    start = f"{datetime.date.today().isoformat()}T{hour}:00"
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Synchronise le planning (lien iCal, lecture seule) pour Brief élève et NACER OS. Rattrapage toutes les 2 h jusqu'à 20 h 45 si la synchro du matin a échoué.</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{start}</StartBoundary>
      <Repetition><Interval>PT2H</Interval><Duration>PT14H</Duration><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals><Principal id="Author"><UserId>{escape(user)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <ExecutionTimeLimit>PT10M</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(python or pythonw())}</Command><Arguments>"{escape(str(script or CLI))}" auto</Arguments><WorkingDirectory>{escape(str(HERE))}</WorkingDirectory></Exec></Actions>
</Task>
"""


def _run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)


def install_task(hour="06:45"):
    if sys.platform != "win32":
        return False, "tâche planifiée : Windows uniquement (ailleurs : cron, voir la documentation)"
    from . import store
    xml = store.config_dir() / "tache.xml"
    xml.parent.mkdir(parents=True, exist_ok=True)
    xml.write_text(task_xml(hour), encoding="utf-16")
    ok, out = _run(["schtasks", "/Create", "/TN", TASK, "/XML", str(xml), "/F"])
    return ok, f"Tâche « {TASK} » créée : chaque jour à {hour}, rattrapage toutes les 2 h." if ok else f"Création de la tâche refusée ({out}). Restriction possible de l'établissement : utilise le raccourci « Synchroniser le planning »."


def remove_task():
    if sys.platform != "win32":
        return True, "rien à supprimer"
    ok, out = _run(["schtasks", "/Delete", "/TN", TASK, "/F"])
    return True, "Tâche supprimée." if ok else "Tâche absente."


def task_status():
    if sys.platform != "win32":
        return None
    ok, out = _run(["schtasks", "/Query", "/TN", TASK, "/FO", "LIST"])
    return out if ok else None


def install_protocol():
    """nacer-planning:sync → lance une synchro depuis un bouton du navigateur. HKCU seulement (pas d'administrateur)."""
    if sys.platform != "win32":
        return False, "protocole navigateur : Windows uniquement"
    try:
        import winreg
        base = rf"Software\Classes\{PROTO}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:NACER OS Planning")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'"{pythonw()}" "{CLI}" protocole "%1"')
        return True, "Bouton « Synchroniser maintenant » du navigateur activé (le navigateur demandera une confirmation la première fois)."
    except OSError as e:
        return False, f"Protocole non enregistré ({e}) : le bouton du navigateur ne fonctionnera pas, le raccourci reste disponible."


def remove_protocol():
    if sys.platform != "win32":
        return True, "rien à supprimer"
    try:
        import winreg
        for sub in (r"\shell\open\command", r"\shell\open", r"\shell", ""):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{PROTO}{sub}")
            except FileNotFoundError:
                pass
        return True, "Protocole supprimé."
    except OSError as e:
        return False, str(e)


def desktop():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return pathlib.Path(os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0]))
    except (OSError, ImportError):
        return pathlib.Path.home() / "Desktop"


def install_shortcut():
    if sys.platform != "win32":
        return False, "raccourci : Windows uniquement"
    lnk = desktop() / "Synchroniser le planning.lnk"
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:NACER_LNK);"
          "$s.TargetPath=$env:NACER_PY;$s.Arguments=$env:NACER_ARGS;$s.WorkingDirectory=$env:NACER_WD;"
          "$s.Description='Synchroniser le planning (NACER OS)';$s.IconLocation='shell32.dll,238';$s.Save()")
    env = dict(os.environ, NACER_LNK=str(lnk), NACER_PY=pythonw(), NACER_ARGS=f'"{CLI}" fenetre', NACER_WD=str(HERE))
    try:  # -Command (pas un fichier .ps1) : non concerné par la stratégie d'exécution des scripts
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env, capture_output=True, text=True, timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0 and lnk.exists():
            return True, f"Raccourci créé sur le Bureau : {lnk.name}"
    except (OSError, subprocess.SubprocessError):
        pass
    cmd = desktop() / "Synchroniser le planning.cmd"  # repli si PowerShell/COM est bloqué
    cmd.write_text(f'@echo off\r\nstart "" "{pythonw()}" "{CLI}" fenetre\r\n', encoding="utf-8")
    return True, f"Raccourci de secours créé sur le Bureau : {cmd.name}"


def remove_shortcut():
    for name in ("Synchroniser le planning.lnk", "Synchroniser le planning.cmd"):
        try:
            (desktop() / name).unlink()
        except (FileNotFoundError, OSError):
            pass
    return True, "Raccourci supprimé."
