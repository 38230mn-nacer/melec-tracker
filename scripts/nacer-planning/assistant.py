#!/usr/bin/env python3
"""Assistant d'installation NACER OS — planning (Windows, sans droits administrateur). Lancé par INSTALLER_PLANNING.cmd.

Étapes : prérequis → lien iCal (saisie masquée, test réel, protection DPAPI, premier téléchargement)
→ intitulés détectés et rattachements proposés (validation des seuls cas ambigus) → installation
(tâche 6 h 45, raccourci, bouton du navigateur) → autorisation du navigateur.
"""
import os, pathlib, shutil, sys, threading, webbrowser

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from nacer_planning import classify as C, secret, store, sync, windows  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[2]
NONE = "— aucune (pas un de mes cours)"


def prerequisites():
    """[(libellé, ok, conseil)] — aucune vérification ne demande de droits administrateur."""
    out = [("Python 3.8 ou plus récent", sys.version_info >= (3, 8), "Installer Python depuis python.org (« pour moi seulement »)."),
           ("Windows", sys.platform == "win32", "Hors Windows : synchro possible, mais ni tâche planifiée ni raccourci (utiliser cron).")]
    try:
        d = store.ensure_layout()
        probe = d / ".test-ecriture"
        probe.write_text("ok")
        probe.unlink()
        out.append((f"Dossier partagé accessible : {d}", True, ""))
    except OSError as e:
        out.append(("Dossier partagé accessible", False, f"Écriture impossible dans Documents ({e}). Choisir un autre dossier avec la variable NACER_PLANNING_DIR."))
    out.append(("Planificateur de tâches (schtasks)", bool(shutil.which("schtasks")) or sys.platform != "win32",
                "Planificateur indisponible (restriction de l'établissement ?) : la synchro restera manuelle via le raccourci."))
    browsers = [pathlib.Path(os.environ.get(v, "")) / p for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
                for p in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")]
    out.append(("Chrome ou Edge (lecture automatique du dossier)", any(b.exists() for b in browsers) or sys.platform != "win32",
                "Firefox/Safari : l'import du planning restera manuel dans Brief élève."))
    out.append(("Droits administrateur", True, "Non requis : tout est installé pour ton seul compte."))
    return out


def group_titles(doc):
    g = {}
    for e in doc.get("evenements", []):
        k = e["cle_intitule"]
        x = g.setdefault(k, {"cle": k, "exemple": e["intitule"], "n": 0, "h": 0.0, "section": e["section"], "matiere": e["matiere"],
                             "type": e["type"], "etat": e["reconnaissance"], "candidats": e.get("candidats", {})})
        x["n"] += 1
        x["h"] += e["duree_h"]
    return sorted(g.values(), key=lambda x: (x["etat"] != "ambigue", -x["h"]))


def save_corrections(new):
    d = store.data_dir()
    doc = store.read_json(d / "corrections.json", {}) or {}
    doc.setdefault("corrections", {}).update(new)
    doc.update(schema="nacer-os/corrections@1", producteur="assistant")
    store.write_json(d / "corrections.json", doc)


def main():
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title("NACER OS — Installation du planning")
    root.geometry("820x600")
    style = ttk.Style(root)
    style.configure("Title.TLabel", font=("Segoe UI", 15, "bold"))
    style.configure("Ok.TLabel", foreground="#1f8a4c")
    style.configure("Ko.TLabel", foreground="#c0392b")
    body = ttk.Frame(root, padding=18)
    body.pack(fill="both", expand=True)
    nav = ttk.Frame(root, padding=(18, 0, 18, 14))
    nav.pack(fill="x")
    state = {"step": 0, "url": None, "corr": {}}
    prev_btn = ttk.Button(nav, text="◀ Précédent")
    next_btn = ttk.Button(nav, text="Suivant ▶")
    prev_btn.pack(side="left")
    next_btn.pack(side="right")

    def clear(title, intro=""):
        for w in body.winfo_children():
            w.destroy()
        ttk.Label(body, text=title, style="Title.TLabel").pack(anchor="w")
        if intro:
            ttk.Label(body, text=intro, wraplength=760, justify="left").pack(anchor="w", pady=(6, 12))

    def background(fn, done):
        """Opération réseau hors du fil de l'interface (la fenêtre ne se fige pas).
        Le fil de travail ne touche JAMAIS Tk : il dépose son résultat, l'interface le relève toutes les 100 ms."""
        box = []

        def work():
            try:
                r = fn()
            except sync.SyncError as e:
                r = {"statut": "erreur", "code": e.code, "message": sync.DIAG[e.code][0], "action": sync.DIAG[e.code][1]}
            except Exception as e:  # message toujours compréhensible, jamais de trace brute
                r = {"statut": "erreur", "code": "INTERNE", "message": store.mask(str(e)), "action": sync.DIAG["INTERNE"][1]}
            box.append(r)

        def poll():
            if box:
                done(box.pop())
            else:
                root.after(100, poll)
        threading.Thread(target=work, daemon=True).start()
        root.after(100, poll)

    # ---------------------------------------------------------------- 1. prérequis
    def step_prereq():
        clear("1. Vérification", "Rien n'est installé à cette étape. Aucun droit administrateur n'est demandé ; si l'établissement bloque une fonction, l'assistant le signale et propose une solution, sans contourner la restriction.")
        blocking = False
        for label, ok, advice in prerequisites():
            ttk.Label(body, text=("✔ " if ok else "✖ ") + label, style="Ok.TLabel" if ok else "Ko.TLabel").pack(anchor="w")
            if not ok and advice:
                ttk.Label(body, text="   " + advice, wraplength=740).pack(anchor="w")
            blocking |= (not ok and label.startswith(("Python", "Dossier")))
        next_btn.state(["disabled"] if blocking else ["!disabled"])

    # ---------------------------------------------------------------- 2. lien
    def step_link():
        clear("2. Lien de ton planning", "Sur le portail, page planning : copie le lien d'abonnement iCal (« iCal », « S'abonner », « Synchroniser avec mon agenda »). "
              "Il ne s'affiche pas ici. Il sera chiffré avec DPAPI : seul ton compte Windows, sur ce PC, pourra le relire.")
        var = tk.StringVar()
        try:
            if secret.load():
                ttk.Label(body, text="✔ Un lien est déjà enregistré. Colle un nouveau lien seulement pour le remplacer.", style="Ok.TLabel").pack(anchor="w")
        except secret.SecretError:
            pass
        row = ttk.Frame(body)
        row.pack(fill="x", pady=6)
        entry = ttk.Entry(row, textvariable=var, show="•", width=80)
        entry.pack(side="left", fill="x", expand=True)
        entry.focus()
        show = tk.BooleanVar()
        ttk.Checkbutton(row, text="afficher", variable=show, command=lambda: entry.config(show="" if show.get() else "•")).pack(side="left", padx=6)
        out = ttk.Label(body, text="", wraplength=760, justify="left")
        btn = ttk.Button(body, text="Tester la connexion et télécharger le planning")
        btn.pack(anchor="w", pady=6)
        out.pack(anchor="w", pady=8)

        def done(r):
            btn.state(["!disabled"])
            if r["statut"] != "erreur":
                var.set("")  # le lien ne reste pas affiché ni en mémoire de l'interface
            if r["statut"] == "erreur":
                out.config(text=f"✖ {r['message']}\n→ {r['action']}", style="Ko.TLabel")
                next_btn.state(["disabled"]) if not _has_link() else None
                return
            doc = store.read_json(store.data_dir() / "planning-officiel.json", {}) or {}
            p = doc.get("plage", {})
            out.config(text=f"✔ Connexion réussie. Calendrier valide : {doc.get('nb_evenements', 0)} créneaux du {p.get('debut', '?')[:10]} au {p.get('fin', '?')[:10]}.\n"
                            f"✔ Lien protégé : {secret.protection_level()}.", style="Ok.TLabel")
            next_btn.state(["!disabled"])

        def test():
            raw = var.get().strip()
            if not raw and _has_link():
                btn.state(["disabled"])
                out.config(text="Test du lien enregistré…", style="TLabel")
                background(lambda: sync.run("url"), done)
                return
            try:
                url = sync.check_url(raw)
            except sync.SyncError as e:
                out.config(text=f"✖ {sync.DIAG[e.code][0]} {sync.DIAG[e.code][1]}", style="Ko.TLabel")
                return
            btn.state(["disabled"])
            out.config(text="Connexion au portail en cours (lecture seule)…", style="TLabel")

            def work():
                sync.download(url, attempts=1)     # test réel AVANT d'enregistrer quoi que ce soit
                secret.save(url)
                return sync.run("url")
            background(work, done)
        btn.config(command=test)
        next_btn.state(["!disabled"] if _has_link() else ["disabled"])

    def _has_link():
        try:
            return bool(secret.load())
        except secret.SecretError:
            return False

    # ---------------------------------------------------------------- 3. intitulés
    def step_titles():
        doc = store.read_json(store.data_dir() / "planning-officiel.json", {}) or {}
        rows = group_titles(doc)
        amb = [r for r in rows if r["etat"] == "ambigue"]
        clear("3. Intitulés de cours détectés", f"{len(rows)} intitulés. Les rattachements sûrs sont appliqués automatiquement. "
              + (f"{len(amb)} intitulé(s) ambigu(s) demandent ta décision (en orange) : une seule fois, elle est mémorisée." if amb else "Aucune décision nécessaire."))
        cols = ("n", "h", "section", "matiere", "type", "etat")
        tree = ttk.Treeview(body, columns=cols, height=12)
        tree.heading("#0", text="Intitulé")
        for c, t, w in zip(cols, ("Nb", "Heures", "Section", "Matière", "Type", "Reconnaissance"), (40, 60, 140, 130, 80, 100)):
            tree.heading(c, text=t)
            tree.column(c, width=w, anchor="w")
        tree.column("#0", width=250)
        tree.tag_configure("amb", background="#fde6cf")
        tree.pack(fill="both", expand=True)
        by = {}
        for r in rows:
            corr = state["corr"].get(r["cle"])
            sec = (corr or {}).get("section", r["section"])
            mat = (corr or {}).get("matiere", r["matiere"])
            etat = "à enregistrer" if corr else r["etat"]
            iid = tree.insert("", "end", text=r["exemple"][:60], values=(r["n"], f"{r['h']:.1f}", C.SECTIONS.get(sec, "—"), C.MATIERES.get(mat, "—"),
                                                                         (corr or {}).get("type", r["type"]), etat), tags=("amb",) if r["etat"] == "ambigue" and not corr else ())
            by[iid] = r
        edit = ttk.Frame(body)
        edit.pack(fill="x", pady=8)
        sec_v, mat_v, typ_v = tk.StringVar(), tk.StringVar(), tk.StringVar()
        ttk.Label(edit, text="Section").grid(row=0, column=0, sticky="w")
        ttk.Combobox(edit, textvariable=sec_v, values=[NONE] + list(C.SECTIONS.values()), state="readonly", width=26).grid(row=1, column=0, padx=(0, 8))
        ttk.Label(edit, text="Matière").grid(row=0, column=1, sticky="w")
        ttk.Combobox(edit, textvariable=mat_v, values=["—"] + list(C.MATIERES.values()), state="readonly", width=20).grid(row=1, column=1, padx=(0, 8))
        ttk.Label(edit, text="Type").grid(row=0, column=2, sticky="w")
        ttk.Combobox(edit, textvariable=typ_v, values=list(C.TYPES), state="readonly", width=12).grid(row=1, column=2, padx=(0, 8))

        def pick(_=None):
            sel = tree.selection()
            if not sel:
                return
            r = by[sel[0]]
            c = state["corr"].get(r["cle"], {})
            sec_v.set(C.SECTIONS.get(c.get("section", r["section"]), NONE))
            mat_v.set(C.MATIERES.get(c.get("matiere", r["matiere"]), "—"))
            typ_v.set(c.get("type", r["type"]))
        tree.bind("<<TreeviewSelect>>", pick)

        def keep():
            sel = tree.selection()
            if not sel:
                return
            r = by[sel[0]]
            inv_s = {v: k for k, v in C.SECTIONS.items()}
            inv_m = {v: k for k, v in C.MATIERES.items()}
            if sec_v.get() == NONE:
                state["corr"][r["cle"]] = {"ignorer": True}
            else:
                state["corr"][r["cle"]] = {"section": inv_s.get(sec_v.get()), "matiere": inv_m.get(mat_v.get()), "type": typ_v.get() or "cours"}
            step_titles()

        ttk.Button(edit, text="Retenir ce rattachement", command=keep).grid(row=1, column=3)
        info = ttk.Label(body, text="")
        info.pack(anchor="w")

        def save():
            if not state["corr"]:
                info.config(text="Rien à enregistrer.")
                return
            save_corrections(state["corr"])
            info.config(text="Enregistrement et reclassement…")
            background(lambda: sync.run("dernier"), lambda r: (state["corr"].clear(), step_titles()))
        ttk.Button(body, text=f"Enregistrer les décisions ({len(state['corr'])})", command=save).pack(anchor="e")

    # ---------------------------------------------------------------- 4. installation
    def step_install():
        clear("4. Installation automatique", "Tout est installé pour ton seul compte Windows (aucun droit administrateur). Désinstallation : DESINSTALLER_PLANNING.cmd.")
        v_task, v_lnk, v_proto, hour = tk.BooleanVar(value=True), tk.BooleanVar(value=True), tk.BooleanVar(value=True), tk.StringVar(value="06:45")
        r1 = ttk.Frame(body)
        r1.pack(anchor="w")
        ttk.Checkbutton(r1, text="Synchroniser chaque jour à", variable=v_task).pack(side="left")
        ttk.Entry(r1, textvariable=hour, width=6).pack(side="left", padx=4)
        ttk.Label(r1, text="(rattrapage toutes les 2 h si le PC était éteint ou hors réseau)").pack(side="left")
        ttk.Checkbutton(body, text="Raccourci « Synchroniser le planning » sur le Bureau", variable=v_lnk).pack(anchor="w")
        ttk.Checkbutton(body, text="Bouton « Synchroniser maintenant » dans Brief élève (lien nacer-planning:)", variable=v_proto).pack(anchor="w")
        log = tk.Text(body, height=10, width=95)
        log.pack(pady=10)

        def go():
            log.delete("1.0", "end")
            for on, fn in ((v_task, lambda: windows.install_task(hour.get().strip() or "06:45")), (v_lnk, windows.install_shortcut), (v_proto, windows.install_protocol)):
                if on.get():
                    ok, msg = fn()
                    log.insert("end", ("✔ " if ok else "✖ ") + msg + "\n")
            log.insert("end", "\nTerminé. Tu peux passer à l'étape suivante.\n")
        ttk.Button(body, text="Installer", command=go).pack(anchor="w")

    # ---------------------------------------------------------------- 5. navigateur
    def step_browser():
        d = store.data_dir()
        clear("5. Autoriser le navigateur (une fois)",
              "Brief élève lit le dossier du planning grâce à une autorisation de Chrome ou Edge, limitée à ce dossier et en lecture :\n\n"
              "1. Clique « Ouvrir Brief élève ».\n2. Onglet Sections → « Lier le dossier du planning… ».\n"
              f"3. Choisis le dossier :  {d}\n4. Quand Chrome le propose, choisis « Autoriser à chaque visite » : plus aucun clic ensuite.\n\n"
              "Le bouton « Synchroniser maintenant » de Brief élève lancera la synchro ; la première fois, le navigateur demande de confirmer l'ouverture de « NACER OS Planning ».")
        ttk.Button(body, text="Ouvrir Brief élève", command=lambda: webbrowser.open((REPO / "brief-eleve.html").as_uri())).pack(anchor="w", pady=3)
        ttk.Button(body, text="Ouvrir le dossier du planning", command=lambda: os.startfile(d) if sys.platform == "win32" else webbrowser.open(d.as_uri())).pack(anchor="w", pady=3)

        def cp():
            root.clipboard_clear()
            root.clipboard_append(str(d))
        ttk.Button(body, text="Copier le chemin du dossier", command=cp).pack(anchor="w", pady=3)

    def step_end():
        clear("C'est prêt.", "Le planning se synchronise tout seul. Tu ne seras sollicité que pour une vraie décision : intitulé ambigu, "
              "chute anormale du nombre de cours, ou lien révoqué. Diagnostic à tout moment : raccourci du Bureau, ou "
              "SYNCHRONISER_PLANNING.cmd à la racine du dépôt.")

    steps = [step_prereq, step_link, step_titles, step_install, step_browser, step_end]

    def show(i):
        state["step"] = i
        prev_btn.state(["disabled"] if i == 0 else ["!disabled"])
        next_btn.config(text="Terminer" if i == len(steps) - 1 else "Suivant ▶")
        next_btn.state(["!disabled"])
        steps[i]()

    def go_next():
        if state["step"] == 2 and any(r["etat"] == "ambigue" for r in group_titles(store.read_json(store.data_dir() / "planning-officiel.json", {}) or {})) and not state["corr"]:
            if not messagebox.askyesno("Décisions en attente", "Des intitulés restent ambigus. Continuer quand même ? (ils resteront à valider dans Brief élève)"):
                return
        if state["step"] == len(steps) - 1:
            root.destroy()
        else:
            show(state["step"] + 1)

    prev_btn.config(command=lambda: show(max(0, state["step"] - 1)))
    next_btn.config(command=go_next)
    show(0)
    root.mainloop()


if __name__ == "__main__":
    main()
