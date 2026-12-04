# NACER OS — synchronisation autonome du planning (V4)

Le planning du portail arrive tout seul, chaque jour, dans un dossier local partagé par tes outils.
Tu n'es sollicité que pour une vraie décision. Tout fonctionne sans droits administrateur et ne fait que lire côté portail.

## Installer (une fois, environ 5 minutes)
1. Double-clic sur **`INSTALLER_PLANNING.cmd`** à la racine du dépôt. L'assistant :
   - vérifie les prérequis ;
   - te demande le lien d'abonnement iCal (saisie masquée), le teste réellement, puis le chiffre avec DPAPI ;
   - télécharge et valide le calendrier ;
   - propose un rattachement pour chaque intitulé de cours : tu ne valides que les cas ambigus, et tes décisions sont mémorisées ;
   - installe la tâche de 6 h 45 (avec rattrapage), le raccourci du Bureau et le bouton « Synchroniser maintenant » de Brief élève ;
   - te guide pour l'autorisation du navigateur.
2. Si Python n'est pas installé, le `.cmd` explique comment l'installer « pour moi seulement », sans administrateur. Vérifie d'abord que la charte informatique de l'établissement l'autorise.

## Au quotidien
| Besoin | Geste |
|---|---|
| Rien | la tâche synchronise à 6 h 45, puis réessaie toutes les 2 h jusqu'à 20 h 45 si besoin |
| Synchroniser tout de suite | Brief élève → **Synchroniser maintenant**, ou raccourci **Synchroniser le planning** du Bureau |
| Voir l'état | Brief élève → carte **📡 Planning** : dernière synchro réussie, prochains cours, modifications, anomalies, heures prévues et réalisées |
| Une décision est demandée | Brief élève → onglet Sections → **⚖ À valider**. Décision appliquée tout de suite, puis relue par le moteur. |
| Portail inaccessible | déposer un export `.ics` ou `.csv` dans `Documents\NACER_OS\planning\import\` : il est traité à la synchro suivante |
| Diagnostic détaillé | `SYNCHRONISER_PLANNING.cmd diagnostic`, ou `etat`, `intitules` |

## Ce qui est garanti
- **Ne jamais inventer** : un intitulé ambigu (« Maths TMELEC », « TMELEC A et C », « Sciences » seul) devient une décision, demandée une seule fois par intitulé.
- **Dernier planning valide conservé** : un téléchargement incomplet, une page de connexion ou une erreur du portail ne remplacent jamais le planning en place.
- **Chute anormale** : si un nouveau planning contient moins de la moitié des cours des 60 prochains jours, il est mis de côté. Pour l'accepter : `SYNCHRONISER_PLANNING.cmd accepter`.
- **Opérations idempotentes** : un calendrier identique ne réécrit rien. Un verrou empêche deux synchros simultanées, et une synchro interrompue reprend proprement.
- **Récurrences et fuseau** : séries hebdomadaires et quotidiennes, exceptions, occurrences déplacées ou annulées, changement d'heure en heure de Paris. 8 versions sont conservées.
- **Confidentialité** : le lien est chiffré (DPAPI, ton compte Windows sur ce PC) et toujours masqué dans les journaux. Aucune donnée réelle n'est dans le dépôt, les tests sont synthétiques.
- **Réseau** : le proxy système est respecté ; aucun filtrage n'est contourné.

## Codes d'erreur
| Code | Signification | Que faire |
|---|---|---|
| `ACCES_REFUSE`, `LIEN_INTROUVABLE` | lien révoqué ou changé | récupérer le nouveau lien iCal et relancer l'installateur |
| `PAS_ICAL` | page de connexion reçue | il faut le lien **d'abonnement iCal**, pas l'adresse de la page planning |
| `RESEAU_COUPE`, `RESEAU_DNS`, `DELAI`, `PORTAIL_INDISPONIBLE` | réseau ou portail | rien : nouvel essai automatique ; ne pas contourner un filtrage |
| `INCOMPLET` | téléchargement interrompu | rien : planning précédent conservé, nouvel essai automatique |
| `CHUTE_ANORMALE` | beaucoup moins de cours qu'avant | vérifier, puis `accepter` si c'est normal |
| `SECRET_ILLISIBLE` | autre compte Windows ou profil réinitialisé | relancer l'installateur |

## Désinstaller
Double-clic sur **`DESINSTALLER_PLANNING.cmd`**. Il supprime la tâche, le raccourci, le bouton du navigateur et le lien chiffré. Les données sont conservées, sauf si tu réponds « o ». Dans Brief élève : Sections → **Délier**.

## Structure
`planning.py` (point d'entrée unique) · `assistant.py` (installation) · `nacer_planning/` : `ical` (lecture, récurrences), `paris_tz`, `classify` (reconnaissance), `sync` (pipeline et diagnostic), `store` (atomique, verrou, versions), `secret` (DPAPI), `windows` (tâche, protocole, raccourci), `rapprochement`.
Tests : `python -m unittest discover -s scripts/nacer-planning/tests` (25 tests, exécutés en CI). Contrat de données : [`docs/SOURCE-COMMUNE.md`](../../docs/SOURCE-COMMUNE.md).

La V3 (`scripts/planning-sync/`) reste en place et fonctionne : la V4 ne la remplace pas sans ta validation.
