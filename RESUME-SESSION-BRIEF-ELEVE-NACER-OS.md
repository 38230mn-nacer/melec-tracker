# Résumé de session — Brief élève, second cerveau et planning NACER OS
*Session de travail avec Claude Code, du 26 novembre au 4 décembre 2026, sur le dépôt GitHub `38230mn-nacer/melec-tracker`.*

## 1. Contexte
Nacer est professeur de mathématiques et sciences physiques : Bac Pro MELEC, BTS Électrotechnique, lycée, cours particuliers. Il construit un écosystème personnel :
- **Maths au Cube** : son univers pédagogique ;
- **NACER OS** : son second cerveau, avec Obsidian comme mémoire canonique, Claude comme intelligence et la zone `_AI/` comme espace de préparation. Règle : PREPARE ≠ EXECUTE.

Le dépôt contient déjà DeltaTracker (suivi APP/ANA/REA/VAL/COM), une chaîne Word CFAI et des outils MELEC. Tout est local (localStorage), avec un contrôle RGPD avant chaque envoi sur GitHub (`scripts/safe_push.py`).

## 2. Ce qui a été construit, dans l'ordre

### 2.1 Brief élève V2 → V3 (`brief-eleve.html` + `brief-eleve-referentiels.js`)
Application web locale, sur une seule page, pour les cours particuliers et le suivi individuel.
- **Registre des référentiels 2026-2027**, daté et sourcé : niveau, voie, année d'application, fiabilité en %, domaines marqués « indicatif » ou « banque ».
  - Vérifié (BO et Éduscol) : nouveau programme de maths cycle 4 en 5e en 2026-27, en 4e en 2027-28, en 3e en 2028-29 (BO n° 10 du 5 mars 2026) ; seconde et première en 2026-27 (BO n° 14 du 2 avril 2026, arrêtés du 26 février 2026) ; terminale à la rentrée 2027.
- **Saisie rapide en langage naturel** : « Lucas, première, spé maths », « blocage : dérivée », « 2/3 suites », « DS le 12/12 »… avec un aperçu avant validation et un bouton Annuler.
- **Progression par domaines** : à situer, en cours, à revoir, maîtrisé, à vérifier.
  - Répétition espacée : un domaine maîtrisé repasse « à vérifier » après 7, 21, 60 puis 120 jours.
  - Calibration de la confiance : l'app compare la confiance déclarée de l'élève et ses preuves, et signale la surconfiance ou la sous-confiance.
- **Priorités au score transparent** : état, chapitre vu en classe, blocages, échéances. C'est un repère de travail, pas un ordre officiel.
- **Diagnostic flash des prérequis** et **fiches réflexes JE VOIS → JE PENSE → JE FAIS → JE VÉRIFIE** imprimables (11 prérequis).
- **V3, outil de séance** :
  - plan minuté (flash → rappel espacé → devoir → priorités → ticket de sortie) ;
  - clôture de séance en 30 s ;
  - agenda ;
  - évolution (notions maîtrisées avant et après chaque séance, notions par heure) ;
  - message aux parents ;
  - récap mensuel et CSV de facturation ;
  - rappel de sauvegarde ; fusion à l'import où la version la plus récente gagne ;
  - mode pseudonymes, export SAFE, export Obsidian.
- **Bugs corrigés** : date calculée en UTC, séance en double, chute du nombre de domaines « mesurée à l'envers ».

### 2.2 Kit second cerveau (`second-brain/`)
Adaptation critique du guide « LLM wiki » de Karpathy et Brucky.
- **`brain.py`** : linter déterministe, sans IA. Il vérifie :
  - les citations exactes au format français `> « … » — raw/x.md` ;
  - les liens Obsidian et le frontmatter (champs français et anglais) ;
  - les sources modifiées depuis leur intégration ;
  - avec une **baseline** qui gèle les problèmes existants d'un coffre déjà rempli.
- **Hooks Claude Code** (session-start, lint après écriture) et deux skills : `integrer`, qui prépare dans `_AI/20_A_VALIDER` et jamais dans le canonique, et `verifier`, une contre-vérification par un sous-agent sans contexte.
- **Écarté** : l'intégration de nuit automatique (contraire à PREPARE ≠ EXECUTE) et les plugins tiers.
- **`scripts/check-registry.mjs`** : tests du registre des référentiels en CI (chevauchements de calendrier, prérequis sans question flash ni fiche réflexe, cohérence avec `curriculum.json`).

### 2.3 Planning professionnel NetYpareo → progressions des sections
- **Onglet « Sections »** de Brief élève :
  - import local d'un export iCal ou CSV, en lecture seule ;
  - détection des créneaux nouveaux, déplacés et disparus ;
  - progression par section et matière calculée sur les heures réelles (réserve de 10 %, poids par domaine, retard) ;
  - cours du jour avec le domaine prévu.
- **Principe de sécurité** : pas de connexion automatisée au portail avec identifiants. On utilise le **lien d'abonnement iCal** fourni par le portail.
  - Un premier message demandant de se connecter « sans laisser de trace » a été bloqué par les garde-fous. La reformulation en accès légitime, en lecture seule, a fonctionné.
- **V3 de synchronisation** (`scripts/planning-sync/`) : script Python quotidien + tâche Windows + dossier relu par l'app (API File System Access, Chrome ou Edge).
- Le portail **refuse les connexions venant de l'environnement cloud** de Claude : rien n'a été contourné. La synchronisation doit tourner depuis le PC de Nacer.

### 2.4 Synchronisation autonome NACER OS V4 (`scripts/nacer-planning/`)
Moteur Python sans dépendance, assistant graphique et lanceurs `.cmd`.
- **Installation** : `INSTALLER_PLANNING.cmd` lance un assistant tkinter, sans droits administrateur. Il :
  - vérifie les prérequis ;
  - enregistre le lien (saisie masquée, test réel, chiffrement **DPAPI**) ;
  - télécharge et valide le calendrier ;
  - détecte les intitulés et propose leur rattachement aux sections ;
  - installe la tâche de 6 h 45 (rattrapage toutes les 2 h jusqu'à 20 h 45), un raccourci et le protocole `nacer-planning:` (HKCU) pour le bouton « Synchroniser maintenant » du navigateur ;
  - guide l'autorisation du navigateur.
  - Fournis aussi : `SYNCHRONISER_PLANNING.cmd` et `DESINSTALLER_PLANNING.cmd`.
- **Reconnaissance** : les 6 sections BTS 1C, BTS 2C, 1MELEC A, 1MELEC C, TMELEC A, TMELEC C. Normalisation des accents et des variantes (« 1ère », « Tle », « M.E.L.E.C. », « BTS1C »…). Matière (maths ou sciences physiques) et type (cours, CCF, évaluation, réunion, autre).
  - **Ne jamais inventer** : un cas ambigu (« Maths TMELEC », « TMELEC A et C », « Sciences » seul) devient **une décision par intitulé**, mémorisée dans `corrections.json`.
- **Résilience** :
  - téléchargement validé (Content-Length, END:VCALENDAR, page HTML refusée) et dernier planning valide conservé ;
  - garde-fou contre les chutes anormales (moins de 50 % des cours à 60 jours) ;
  - 8 versions conservées ; verrou ; reprise après interruption ; idempotence ;
  - récurrences iCal (DAILY/WEEKLY, EXDATE, RECURRENCE-ID, annulations) ;
  - fuseau Europe/Paris calculé par le moteur lui-même ;
  - import de secours par le dossier `import/` ;
  - codes d'erreur avec une action conseillée pour chacun.
- **Source commune** (`docs/SOURCE-COMMUNE.md` + `schemas/nacer-os.schema.json`) : le dossier `Documents\NACER_OS\planning\`. **6 couches séparées, un seul écrivain par fichier** :
  1. planning officiel ;
  2. progression prévisionnelle ;
  3. séances effectuées ;
  4. compétences ;
  5. preuves ;
  6. écarts et remédiations.

  Plus : `etat`, `changements`, `decisions`, `corrections` et le rapprochement avec les transcriptions audio et les supports (propositions seulement). Les élèves y apparaissent sous pseudonyme (`Élève-NN`).
- **Brief élève V4** :
  - lit `planning-officiel.json` ;
  - carte 📡 Planning : dernière synchro, prochains cours, modifications, anomalies, heures prévues et réalisées, bouton « Synchroniser maintenant » ;
  - carte ⚖ À valider, qui écrit `corrections.json` ;
  - publication des couches 2 à 6.
- **Confidentialité** : lien chiffré et toujours masqué dans les journaux ; `safe_push.py` bloque désormais tout lien iCal privé ; tests uniquement sur des données synthétiques.

## 3. État du dépôt
| Élément | État |
|---|---|
| Branche `ccr-7c50c955-h67cdt` → **PR #11** (brouillon, base `main`) | Brief élève V3, second cerveau, import du planning, synchro V3. Contrôles automatiques verts. |
| Branche `ccr-7c50c955-h67cdt-v4` → **PR #12** (brouillon, empilée sur #11) | NACER OS V4. Contrôles verts, dont 25 tests du moteur. **Rien n'est fusionné.** |
| Tests | 25 tests unitaires du moteur (CI) ; tests navigateur Playwright de Brief élève ; assistant tkinter piloté sous écran virtuel (9 étapes) ; schémas validés sur les fichiers réels du moteur et de Brief élève |

## 4. Développé / testé / à valider sur le PC Windows
- ✅ **Opérationnel et testé** : lecture iCal, reconnaissance, décisions, résilience, CSV de secours, diagnostic, source commune, Brief élève (Chrome ou Edge), rapprochement.
- ⚠ **À valider sur le PC** :
  - DPAPI réel ;
  - création de la tâche par `schtasks` (selon les règles de l'établissement) ;
  - protocole navigateur ;
  - raccourci ;
  - connexion au vrai portail ;
  - affichage de l'assistant sous Windows.
- ❌ **Non fait** : intégrations Maths au Cube, NACER OS et DeltaTracker (contrat de données prêt, code à écrire) ; domaines officiels des programmes 2026 à aligner sur les textes du BO (actuellement indicatifs) ; domaines 1MELEC absents du registre ; modules de maths du BTS à confirmer.

## 5. Décisions structurantes
1. Local d'abord, une seule source de vérité par donnée, pseudonymes dans tout ce qui est partagé.
2. Aucune automatisation avec identifiants ; aucun contournement réseau ; lecture seule côté portail.
3. Vérifications déterministes, sans IA, plutôt qu'un modèle qui relit son propre travail.
4. Ne jamais inventer une correspondance : décider une fois, mémoriser.
5. Branches séparées, PR en brouillon, aucune fusion sans validation de Nacer.

## 6. Points de vigilance
- Le **lien iCal privé** a été communiqué en clair dans la session Claude : le **régénérer** sur le portail si l'option existe, puis relancer l'installateur. Il n'apparaît dans aucun fichier du dépôt, et ce résumé ne le contient pas.
- La tâche planifiée et Python peuvent être bloqués par la charte informatique de l'établissement : vérifier avant installation.

## 7. Prochaines actions
1. Sur le PC : récupérer la branche V4 et lancer `INSTALLER_PLANNING.cmd`. En cas d'échec, envoyer la sortie de `SYNCHRONISER_PLANNING.cmd diagnostic`.
2. Relire puis fusionner la #11, ensuite la #12.
3. Aligner les domaines du registre sur les textes officiels 2026 (BO).
4. Capitaliser dans Obsidian : contrat de données, format de séance, fiches réflexes, logique de priorité et cycle 7, 21, 60, 120 jours.

## 8. Message suggéré pour ChatGPT
> Voici le résumé d'un projet mené avec Claude Code. Agis comme relecteur critique : (1) repère les faiblesses d'architecture ou de sécurité, (2) propose les 3 améliorations à plus fort impact pour un enseignant de Bac Pro MELEC et BTS Électrotechnique, (3) signale ce qui te semble inutilement complexe. Ne propose aucune automatisation avec identifiants ni aucun contournement réseau.
