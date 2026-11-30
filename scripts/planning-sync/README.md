# Synchronisation automatique du planning → Brief élève

Chaîne entièrement locale, en lecture seule :

```
Portail (lien d'abonnement iCal)  ──GET quotidien──▶  sync_planning.py  ──▶  Documents\BriefEleve\planning\planning-latest.ics
                                                                                          │
                                         Brief élève (Chrome/Edge) relit ce dossier à l'ouverture ◀┘
```

- **Aucun identifiant** : le script utilise uniquement le lien d'abonnement iCal que le portail fournit pour les agendas (Outlook, Google Agenda…).
- **Lecture seule** : une requête GET par jour, rien n'est jamais envoyé ni modifié côté serveur.
- Le script écrit un nouveau fichier **seulement si le planning a changé** et garde les 8 dernières versions.

## Installation (Windows, 5 minutes, une fois)
1. **Récupérer le lien iCal** sur le portail : page planning → icône ou menu « iCal », « S'abonner », « Synchroniser avec mon agenda » ou « Exporter vers Outlook / Google ». Copier le lien (il commence par `https://` ou `webcal://`).
   - Si l'adresse copiée est celle de la page planning (`…/planning/courant/?semaineDebut=…`), ce n'est **pas** le bon lien : elle exige d'être connecté et le script refusera la page de connexion.
2. **Configurer** : double-clic sur `synchroniser_maintenant.cmd` est possible ensuite, mais la première fois, dans un terminal :
   ```
   py -3 scripts\planning-sync\sync_planning.py --setup
   ```
   Coller le lien (il ne s'affiche pas), valider le dossier proposé. La configuration est enregistrée dans `%USERPROFILE%\.brief-eleve\planning.json`, hors du dépôt Git.
3. **Planifier** (sans droits administrateur) :
   ```
   powershell -ExecutionPolicy Bypass -File scripts\planning-sync\installer_tache_windows.ps1 -Heure 06:45
   ```
   La synchro tourne chaque jour à 6 h 45, ou au démarrage suivant si le PC était éteint.
4. **Dans Brief élève** (Chrome ou Edge) : onglet Sections → « Lier le dossier du planning… » → choisir `Documents\BriefEleve\planning`.
   À chaque ouverture, l'app relit le dernier planning. Si le navigateur redemande l'autorisation, un bandeau « Synchroniser (1 clic) » apparaît. Pour supprimer ce clic, choisir « Autoriser à chaque visite » quand Chrome le propose.

Régler la reconnaissance des sections : `py -3 scripts\planning-sync\sync_planning.py --intitules` liste les intitulés de cours du planning, avec le nombre de créneaux et d'heures. Reporter les mots-clés utiles dans Brief élève (Sections → Reconnaissance des sections).

Vérifier : `py -3 scripts\planning-sync\sync_planning.py --status` (le lien reste masqué). Désinstaller : `Unregister-ScheduledTask -TaskName 'BriefEleve - Planning' -Confirm:$false`.

macOS / Linux : `python3 sync_planning.py --setup`, puis une ligne cron, par exemple `45 6 * * * python3 /chemin/scripts/planning-sync/sync_planning.py`.

## Sécurité
- Le lien iCal **donne accès au planning à quiconque le possède** : il est stocké uniquement dans ton profil utilisateur, jamais dans Git (`*.ics` et le dossier `.brief-eleve` sont hors du dépôt). En cas de fuite, le régénérer sur le portail si l'option existe.
- Le script refuse tout lien non chiffré (`http://` hors machine locale), toute réponse de plus de 10 Mo et toute réponse qui n'est pas un calendrier.
- Le fichier `sync.log` ne contient que la date, le nombre de créneaux et le nom du serveur, jamais le lien.

## Et s'il n'y a pas de lien iCal ?
Le script ne contourne rien : sans lien d'abonnement, il ne peut pas fonctionner. Dans l'ordre :
1. Demander au service planning ou informatique d'activer l'export iCal des formateurs. C'est une fonction standard des logiciels de planning.
2. En attendant : export CSV ou Excel manuel, déposé dans le même dossier. L'app le relit de la même façon.
3. Automatiser la connexion au portail avec tes identifiants, via un navigateur piloté, n'est pas fourni. Cela suppose de stocker un mot de passe, casse à chaque évolution du portail, et dépend de la charte informatique de l'établissement. À n'envisager qu'avec l'accord écrit de l'établissement.
