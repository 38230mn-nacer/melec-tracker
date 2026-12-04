"""Protection du lien iCal privé.

Windows : DPAPI (CryptProtectData, portée « utilisateur courant ») — le fichier n'est déchiffrable que par
ton compte Windows sur ce PC ; copié ailleurs, il est inutilisable. Aucun droit administrateur requis.
Autres systèmes (tests, développement) : fichier en mode 0600, signalé comme protection faible.
Variable NACER_PLANNING_URL : prioritaire (tests automatisés uniquement).
"""
import base64, os, sys
from . import store

ENTROPY = b"NACER-OS/planning/v1"


class SecretError(Exception):
    pass


def _dpapi(data, protect):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def blob(b):
        buf = ctypes.create_string_buffer(b, len(b))
        return BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    src, _k1 = blob(data)
    ent, _k2 = blob(ENTROPY)
    out = BLOB()
    flags = 0x1  # CRYPTPROTECT_UI_FORBIDDEN
    if protect:
        ok = crypt32.CryptProtectData(ctypes.byref(src), "NACER OS planning", ctypes.byref(ent), None, None, flags, ctypes.byref(out))
    else:
        ok = crypt32.CryptUnprotectData(ctypes.byref(src), None, ctypes.byref(ent), None, None, flags, ctypes.byref(out))
    if not ok:
        raise SecretError(f"DPAPI a refusé l'opération (code {ctypes.GetLastError()}) : autre compte Windows ou profil réinitialisé ?")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def path():
    return store.config_dir() / "lien.protege"


def protection_level():
    return "DPAPI (compte Windows courant)" if sys.platform == "win32" else "fichier 0600 (hors Windows : protection faible)"


def save(url):
    store.config_dir().mkdir(parents=True, exist_ok=True)
    raw = url.encode("utf-8")
    payload = b"DPAPI1:" + base64.b64encode(_dpapi(raw, True)) if sys.platform == "win32" else b"PLAIN1:" + base64.b64encode(raw)
    store.write_atomic(path(), payload)
    if sys.platform != "win32":
        os.chmod(path(), 0o600)


def load():
    if os.environ.get("NACER_PLANNING_URL"):
        return os.environ["NACER_PLANNING_URL"]
    p = path()
    if not p.exists():
        return None
    data = p.read_bytes()
    if data.startswith(b"DPAPI1:"):
        if sys.platform != "win32":
            raise SecretError("lien protégé par DPAPI : lisible seulement sous Windows, par le même compte")
        return _dpapi(base64.b64decode(data[7:]), False).decode("utf-8")
    if data.startswith(b"PLAIN1:"):
        return base64.b64decode(data[7:]).decode("utf-8")
    raise SecretError("fichier du lien illisible : relance l'assistant d'installation")


def delete():
    try:
        path().unlink()
    except FileNotFoundError:
        pass
