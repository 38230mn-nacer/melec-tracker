#!/usr/bin/env python3
"""NACER OS — planning : point d'entrée unique (tâche planifiée, raccourci, bouton du navigateur, console).

  planning.py sync                 synchroniser maintenant (console)
  planning.py auto                 tâche planifiée : silencieux, rattrapage, une seule réussite par jour
  planning.py fenetre              raccourci du Bureau : synchronise et affiche le résultat
  planning.py protocole <lien>     appelé par le navigateur (nacer-planning:sync)
  planning.py etat                 dernière synchronisation, prochains cours, anomalies
  planning.py diagnostic           vérifie configuration, réseau, tâche, protocole (lien masqué)
  planning.py intitules            intitulés reconnus / à valider
  planning.py importer FICHIER     import de secours (.ics ou .csv)
  planning.py accepter             accepter un planning signalé « chute anormale »
  planning.py reconstruire         retraiter le dernier planning valide (après corrections)
  planning.py rapprocher [--transcriptions DOSSIER] [--supports DOSSIER]
  planning.py desinstaller [--tout]
"""
import argparse, json, pathlib, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from nacer_planning import classify as C, paris_tz, rapprochement, secret, store, sync, windows  # noqa: E402


def summary(res):
    if res["statut"] == "erreur":
        return f"❌ {res['message']}\n→ {res['action']}"
    if res["statut"] == "deja_fait":
        return "✔ " + res["message"]
    if res["statut"] == "inchange":
        return f"✔ Planning inchangé ({res['nb']} créneaux)."
    ch = res.get("changements", [])
    kinds = {}
    for c in ch:
        kinds[c["type"]] = kinds.get(c["type"], 0) + 1
    detail = ", ".join(f"{n} {k}" for k, n in kinds.items()) or "aucun changement"
    return f"✔ Planning mis à jour : {res['nb']} créneaux ({detail})."


def notify(title, text, seconds=None):
    """Petite fenêtre (pythonw n'a pas de console). Repli : sortie standard."""
    try:
        import tkinter as tk
        from tkinter import ttk
        root = tk.Tk()
        root.title(title)
        root.attributes("-topmost", True)
        ttk.Label(root, text=text, padding=16, justify="left", wraplength=420).pack()
        ttk.Button(root, text="OK", command=root.destroy).pack(pady=(0, 12))
        if seconds:
            root.after(seconds * 1000, root.destroy)
        root.mainloop()
    except Exception:
        print(f"{title}\n{text}")


def cmd_etat(d):
    e = store.read_json(d / "etat.json", {}) or {}
    doc = store.read_json(d / "planning-officiel.json", {}) or {}
    print("Dernière réussite :", e.get("derniere_reussite", "jamais"), "| dernière tentative :", e.get("derniere_tentative", "-"))
    if e.get("statut") == "erreur":
        print("Dernier échec :", e.get("message"), "→", e.get("action"))
    now = paris_tz.now_paris().isoformat(timespec="minutes")
    nxt = [x for x in doc.get("evenements", []) if x["debut"] >= now and x["statut"] != "annule"][:8]
    print("\nProchains créneaux :")
    for x in nxt:
        print(f"  {x['debut'][:16].replace('T', ' ')}  {x.get('section_libelle') or '?':20} {C.MATIERES.get(x.get('matiere'), x['type']):18} {x['intitule'][:40]}")
    dec = (store.read_json(d / "decisions.json", {}) or {}).get("a_valider", [])
    if dec:
        print(f"\n{len(dec)} intitulé(s) à valider (Brief élève → Sections, ou l'assistant).")
    return 0


def cmd_intitules(d):
    doc = store.read_json(d / "planning-officiel.json", {}) or {}
    g = {}
    for x in doc.get("evenements", []):
        k = x["intitule"]
        n, h, r, s, m, t = g.get(k, (0, 0.0, x["reconnaissance"], x.get("section"), x.get("matiere"), x["type"]))
        g[k] = (n + 1, h + x["duree_h"], r, s, m, t)
    for k, (n, h, r, s, m, t) in sorted(g.items(), key=lambda i: -i[1][1]):
        print(f"{n:4d} × {h:6.1f} h  {r:9} {s or '-':9} {m or '-':18} {t:10} {k[:60]}")
    return 0


def cmd_diagnostic(d):
    print("Version :", sync.ENGINE, "| Python", sys.version.split()[0])
    print("Dossier partagé :", d, "(accessible)" if d.exists() else "(absent)")
    print("Protection du lien :", secret.protection_level())
    try:
        url = secret.load()
        print("Lien :", store.mask(url) if url else "non configuré")
    except secret.SecretError as e:
        print("Lien : illisible —", e)
        url = None
    if url:
        try:
            data = sync.download(url, attempts=1)
            print(f"Test réseau : OK, calendrier valide ({data.count(b'BEGIN:VEVENT')} événements bruts)")
        except sync.SyncError as e:
            print(f"Test réseau : {e.code} — {sync.DIAG[e.code][0]} → {sync.DIAG[e.code][1]}")
    print("Tâche planifiée :", "présente" if windows.task_status() else "absente (ou hors Windows)")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="NACER OS — synchronisation du planning")
    ap.add_argument("commande", choices=["sync", "auto", "fenetre", "protocole", "etat", "diagnostic", "intitules", "importer",
                                         "accepter", "reconstruire", "rapprocher", "desinstaller"])
    ap.add_argument("valeur", nargs="?")
    ap.add_argument("--transcriptions")
    ap.add_argument("--supports")
    ap.add_argument("--tout", action="store_true", help="désinstaller : supprimer aussi les données du planning")
    a = ap.parse_args(argv)
    d = store.ensure_layout()
    c = a.commande

    if c == "auto":
        for _ in sync.import_folder(d):
            pass
        corr, off = d / "corrections.json", d / "planning-officiel.json"
        if corr.exists() and off.exists() and corr.stat().st_mtime > off.stat().st_mtime and (d / "ical" / "dernier-valide.ics").exists():
            sync.run("dernier", d=d)  # décisions prises dans Brief élève : appliquées sans attendre, sans réseau
        res = sync.run("url", auto=True, d=d)
        return 0 if res["statut"] != "erreur" else 2
    if c in ("sync", "fenetre", "protocole"):
        if c == "protocole":
            arg = (a.valeur or "").lower().rstrip("/")
            if arg not in ("nacer-planning:sync", "nacer-planning://sync"):  # liste blanche : aucun autre paramètre accepté
                return 1
            last = (store.read_json(d / "etat.json", {}) or {}).get("derniere_tentative", "")
            if last and (paris_tz.now_paris() - paris_tz.localize(__import__("datetime").datetime.fromisoformat(last[:16]))).total_seconds() < 60:
                notify("Planning", "Synchronisation déjà lancée il y a moins d'une minute.", 4)
                return 0
        imported = sync.import_folder(d)
        res = sync.run("url", d=d)
        text = summary(res) + "".join(f"\nImport {n} : {summary(r)}" for n, r in imported)
        if c == "sync":
            print(text)
        else:
            notify("Planning NACER OS", text, 8 if res["statut"] != "erreur" else None)
        return 0 if res["statut"] != "erreur" else 2
    if c == "etat":
        return cmd_etat(d)
    if c == "diagnostic":
        return cmd_diagnostic(d)
    if c == "intitules":
        return cmd_intitules(d)
    if c == "importer":
        if not a.valeur:
            print("Indique le fichier .ics ou .csv à importer.")
            return 1
        res = sync.run("fichier", a.valeur, d=d)
        print(summary(res))
        return 0 if res["statut"] != "erreur" else 2
    if c == "accepter":
        if not (d / "ical" / "suspect.bin").exists():
            print("Aucun planning en attente de validation.")
            return 0
        print(summary(sync.run("suspect", d=d)))
        return 0
    if c == "reconstruire":
        if not (d / "ical" / "dernier-valide.ics").exists():
            print("Aucun planning valide à retraiter.")
            return 1
        print(summary(sync.run("dernier", d=d)))
        return 0
    if c == "rapprocher":
        if not (a.transcriptions or a.supports):
            print("Indique --transcriptions DOSSIER et/ou --supports DOSSIER.")
            return 1
        r = rapprochement.run(a.transcriptions, a.supports, d=d)
        n = {}
        for i in r["elements"]:
            n[i["confiance"]] = n.get(i["confiance"], 0) + 1
        print(f"{len(r['elements'])} fichier(s) : " + ", ".join(f"{v} {k}" for k, v in n.items()) + " → couches/rapprochements.json")
        return 0
    if c == "desinstaller":
        for f in (windows.remove_task, windows.remove_protocol, windows.remove_shortcut):
            print(f()[1])
        secret.delete()
        print("Lien protégé supprimé.")
        if a.tout:
            import shutil
            shutil.rmtree(d, ignore_errors=True)
            print("Données du planning supprimées :", d)
        else:
            print("Données conservées :", d, "(supprimer ce dossier à la main si besoin, ou relancer avec --tout)")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
