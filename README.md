# DeltaTracker 1.0.0 — Consolidated RC

Version consolidée après validation progressive des fonctions RC1→RC5.

## Architecture
- `index.html` : moteur historique de suivi APP/ANA/REA/VAL/COM, étendu pour conserver les métadonnées DeltaTracker ;
- `delta-v1.js` : **unique** moteur DeltaTracker (import, Data Firewall, backup, couverture, audit) ;
- `melec-v41...v47` : chaîne métier MELEC/Word CFAI validée ;
- `curriculum.json` : référentiels explicitement sourcés, sans compléter les trous par supposition.

## Données
La clé historique `melec_full_data` reste volontairement utilisée afin de préserver les données existantes. Les champs DeltaTracker (`track`, `level`, `subjects`, `safeId`) sont maintenant conservés par le moteur de base à chaque rechargement.

## Sécurité
- identités locales uniquement ;
- Export SAFE avec pseudonymes stables ;
- backup nominatif explicitement local ;
- `.gitignore`, pre-commit et GitHub Action RGPD ;
- `_private/roster_terms.txt` peut contenir localement les noms à interdire dans Git et n'est jamais versionné.

## Avant GitHub
```bash
python scripts/safe_push.py
```

## Word CFAI
La chaîne V4.7.8 validée est conservée pour le sujet/corrigé Word avec équations natives.

## Documents augmentés (QR)
- `docs/STANDARD-DOCUMENT-AUGMENTE.md` : standard de conception papier + QR (familles, quotas, règle de parité papier, specs d'impression) ;
- `qr-registry.json` : registre des adresses permanentes — un slug imprimé n'est jamais supprimé ni réattribué ;
- `v/index.html` : résolveur `/v/?r=<slug>` (redirection, aide graduée en 3 paliers, page « en préparation »), sans aucune collecte de données.

## Brief élève
- `brief-eleve.html` : profils, référentiels 2026-2027 par niveau/voie/année, progression par domaines, brief de séance, message parents, export Obsidian — voir `docs/BRIEF-ELEVE.md` ;
- `brief-eleve-referentiels.js` : registre daté (source de vérité, mise à jour manuelle).

## Second cerveau
- `second-brain/` : kit de vérification déterministe du coffre Obsidian (lint, citations, hooks Claude Code) — voir `second-brain/README.md` ;
- `scripts/check-registry.mjs` : tests du registre Brief élève, exécutés en CI.

## Planning autonome (NACER OS V4)
- `INSTALLER_PLANNING.cmd` : installation guidée sans droits administrateur ; `DESINSTALLER_PLANNING.cmd` ; `SYNCHRONISER_PLANNING.cmd` ;
- `scripts/nacer-planning/` : moteur (lecture seule, DPAPI, résilience) — voir son README ;
- `docs/SOURCE-COMMUNE.md` + `schemas/nacer-os.schema.json` : contrat de données partagé (6 couches séparées).
