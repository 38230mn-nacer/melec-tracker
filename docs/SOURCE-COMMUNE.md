# Source commune NACER OS — contrat de données (v1)

Un seul dossier local, `Documents\NACER_OS\planning\`, lu par tous les outils : Brief élève, Maths au Cube, NACER OS, DeltaTracker, Second Cerveau.
**Règle d'or : chaque fichier a un seul écrivain.** Les autres outils le lisent, sans jamais le modifier.

## Les 6 couches, strictement séparées
| # | Couche | Fichier | Seul écrivain | Contenu | Données personnelles |
|---|---|---|---|---|---|
| 1 | **Planning officiel** | `planning-officiel.json` | moteur `nacer-planning` | créneaux du portail : date, durée, section, matière, type, statut | aucune (intitulés de cours) |
| 2 | **Progression prévisionnelle** | `couches/progression.json` | Brief élève | domaines du référentiel répartis sur les heures réelles | aucune |
| 3 | **Séances effectuées** | `couches/seances.json` | Brief élève | sections : créneaux passés non annulés ; cours particuliers : séances clôturées | pseudonymes `Élève-NN` |
| 4 | **Compétences travaillées** | `couches/competences.json` | Brief élève | état de chaque domaine (à situer, en cours, à revoir, maîtrisé, à vérifier) | pseudonymes |
| 5 | **Preuves d'acquisition** | `couches/preuves.json` | Brief élève | scores datés (mini-test, ticket de sortie) | pseudonymes |
| 6 | **Écarts et remédiations** | `couches/ecarts.json` | Brief élève | domaines en retard, élèves à revoir, proposition et prérequis à tester | pseudonymes |

Fichiers de service :

| Fichier | Écrivain | Rôle |
|---|---|---|
| `etat.json` | moteur | dernière réussite, dernière tentative, code et message d'erreur, action conseillée |
| `changements.json` | moteur | historique : ajouté, déplacé (avec l'ancien horaire), annulé, disparu, modifié |
| `decisions.json` | moteur | intitulés ambigus à valider (un par intitulé, jamais un par créneau) |
| `corrections.json` | **l'utilisateur** (assistant ou Brief élève) | décisions mémorisées, par intitulé normalisé ; le moteur les relit |
| `couches/rapprochements.json` | moteur (`planning.py rapprocher`) | propositions de liens transcription ou support ↔ séance |
| `ical/` | moteur | `dernier-valide.ics` et les 8 dernières versions |
| `import/` | l'utilisateur | dépôt d'un export `.ics` ou `.csv` de secours, traité puis rangé dans `import/traite/` |
| `journal.log` | moteur | journal technique ; les liens y sont toujours masqués |

La correspondance pseudonyme ↔ nom reste **uniquement** dans Brief élève (stockage du navigateur). La source commune n'en a pas besoin.

## Clés de jointure
- **Séance officielle** : `cle`. C'est l'UID iCal, ou `UID@AAAAMMJJTHHMM` pour une occurrence de série. Cette clé est stable même si le cours est déplacé.
- **Section** : `BTS-1C`, `BTS-2C`, `1MELEC-A`, `1MELEC-C`, `TMELEC-A`, `TMELEC-C`.
- **Matière** : `maths` ou `sciences-physiques`. **Type** : `cours`, `ccf`, `evaluation`, `reunion`, `autre`.
- **Compétence** : `referentiel` (identifiant du registre Brief élève, par exemple `BACPRO-MATHS-TLE`) + `domaine`.
- **Élève** : pseudonyme `Élève-NN`.
- Toutes les dates sont en heure de Paris, au format ISO 8601. Le planning officiel porte le décalage (`+01:00` ou `+02:00`).

## Versionnage
Chaque fichier porte un champ `schema` de la forme `nacer-os/<nom>@<version majeure>`.
- Ajouter un champ ne change pas la version : les lecteurs **ignorent les champs inconnus**.
- Renommer ou supprimer un champ, ou en changer le sens, crée une nouvelle version majeure. Pendant la transition, l'écrivain publie les deux versions.
- Schémas formels : [`schemas/nacer-os.schema.json`](../schemas/nacer-os.schema.json).

## Rapprochement avec les transcriptions audio et les supports
`planning.py rapprocher --transcriptions <dossier> --supports <dossier>` lit les fichiers sans les modifier. Il propose une séance par fichier :
- **indices utilisés** : date et heure dans le nom (`2026-12-01 08h15 …`), sinon la date de modification ; section et matière citées dans le nom (`TMELEC_C physique`) ;
- **résultat** : `probable` (une seule séance compatible), `ambigu` (plusieurs) ou `aucun` ;
- une validation humaine (`"valide": true`) n'est jamais écrasée, tant que le fichier n'a pas changé (empreinte SHA-256).

Les champs `transcriptions` et `supports` de `seances.json` sont prévus pour recevoir ces liens une fois validés.

## Qui lit quoi
| Outil | Lit | Écrit | État |
|---|---|---|---|
| Brief élève | 1, `etat`, `changements`, `decisions` | 2 à 6, `corrections` | **implémenté** |
| Second Cerveau (Obsidian) | 2 à 6, via l'export Markdown de Brief élève | — | export implémenté ; lecture directe des JSON : à faire |
| Maths au Cube | 1, 2, rapprochements (supports) | — | contrat prêt, intégration à faire |
| NACER OS | toutes les couches | — | contrat prêt |
| DeltaTracker | 4, 5 pour les classes MELEC | — | contrat prêt, intégration à faire |
