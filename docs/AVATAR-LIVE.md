# Maths au Cube — Avatar Live v1.0

Tuteur numérique vocal de M. Nacer. Un seul fichier : `avatar-live.html`. Aucune installation, aucun serveur, aucune dépendance obligatoire.

- **Lien en ligne** (après fusion sur `main`, si GitHub Pages est actif) : `https://38230mn-nacer.github.io/melec-tracker/avatar-live.html`
- **En local** : double-clic sur `avatar-live.html`, dans Chrome ou Edge (PC HP ProBook ou Samsung S25 Ultra).

## 1. Ce que fait le produit

| Bloc | Fonction | État |
|---|---|---|
| Perception | Micro ouvert en continu (Web Speech API, fr-FR), coupure de parole (*barge-in*) avec filtre d'écho | ✅ |
| Perception | Caméra ou photo d'un exercice → lecture par l'IA | ✅ (clé IA requise) |
| Cerveau exact | **Moteur Nacer hors ligne** : 10 notions × 3 niveaux, exercices générés à l'infini, correction exacte, diagnostic des erreurs types | ✅ |
| Cerveau IA | Dialogue libre socratique (Claude, en streaming, voix phrase par phrase) | ✅ (clé requise) |
| Expression | Avatar animé : lèvres synchronisées (visèmes), clignements, regard, hochement pendant l'écoute ; ou portrait / character sheet | ✅ |
| Mémoire | Profil par pseudonyme : maîtrise, niveau, erreurs fréquentes, journal ; export SAFE JSON | ✅ |
| Éthique | Badge « IA · pas un humain », pause conseillée, renvoi vers le professeur, aucune donnée nominative | ✅ |

### Notions couvertes
Sciences MELEC : loi d'Ohm, puissance (avec cos φ), énergie et facture, rendement.
Maths : équations du 1er degré, pourcentages, dérivées, fonctions affines.
Prérequis (remédiation automatique) : nombres relatifs, conversions d'unités.

### Logique pédagogique
1. **POURQUOI** (lien métier) → **JE VOIS** → **JE PENSE** → exercice.
2. Erreur 1 : diagnostic ciblé si l'erreur est typique (inversion, conversion oubliée, cos φ oublié…).
3. Erreur 2 : indice (première étape de la méthode).
4. Erreur 3 : **JE FAIS** ensemble, puis détour par le prérequis si 2 échecs sur les 3 derniers essais, puis retour automatique.
5. Réussite : **JE VÉRIFIE**. 3 réussites d'affilée → niveau suivant (N1 sécurisation → N2 maîtrise → N3 transfert pro).

**Règle d'or : une réponse chiffrée est toujours corrigée par le moteur exact, jamais par l'IA.** Exactitude 100 % sur les exercices générés (6 000 exercices testés automatiquement).

## 2. Activer le mode IA (optionnel)

1. Réglages → coller une clé API Anthropic (console.anthropic.com).
2. Modèle : Opus 5.5 (qualité, défaut) ou Haiku 5.5 (latence et coût minimum, recommandé pour l'oral).
3. « Tester la connexion » affiche la latence réelle.

⚠ La clé reste dans le navigateur de l'appareil : usage personnel ou démonstration uniquement. Pour des élèves, ajouter un relais serveur (Cloudflare Worker, ~30 lignes) qui garde la clé et limite le débit — étape V1.1.

## 3. Protocole de test (à faire par Nacer, 15 min)

| # | Test | Critère de réussite |
|---|---|---|
| 1 | Ouvrir sur PC, Chrome | L'avatar salue, aucune erreur |
| 2 | Micro → « loi d'Ohm » | La séance démarre à la voix |
| 3 | Répondre juste à l'oral (« quarante-quatre ») | Correction acceptée |
| 4 | Couper la parole pendant une explication | L'avatar s'arrête en < 1 s |
| 5 | 3 mauvaises réponses | Diagnostic → indice → correction guidée |
| 6 | Onglet Progression | Maîtrise et erreur fréquente affichées |
| 7 | Export SAFE | Fichier JSON sans nom réel |
| 8 | Même test sur Samsung S25 | Voix + micro fonctionnels |
| 9 | Mode IA : « c'est quoi un cos phi ? » | Réponse orale en 2-4 phrases, sans donner de solution |
| 10 | Mode IA : photo d'un exercice | L'avatar lit l'énoncé et pose une question |
| 11 | Réglages → portrait | Le character sheet remplace l'avatar dessiné |
| 12 | Haut-parleur sans casque | Pas d'auto-interruption (sinon : casque) |

## 4. Feuille de route

| Version | Contenu | Dépendance |
|---|---|---|
| **v1.0** (livrée) | Tuteur vocal complet, moteur exact, mémoire, vision IA | — |
| v1.1 | Relais serveur pour la clé ; banque de notions BTS (complexes, Fourier, équations différentielles) | Cloudflare (gratuit) |
| v1.2 | Visage photoréaliste : branchement LiveAvatar (HeyGen) ou équivalent à la place de l'avatar SVG — le cerveau ne change pas | Abonnement fournisseur |
| v1.3 | Clone consenti : voix (ElevenLabs ou équivalent) + character sheet Higgsfield | Consentement écrit, budget |
| v2.0 | Synchronisation DeltaTracker (import du JSON SAFE), tableau de bord classe | — |

## 5. Choix d'architecture

- **Cerveau découplé du visage** : le visage est une couche remplaçable. La valeur (méthode, diagnostic, mémoire) reste chez Maths au Cube quel que soit le fournisseur vidéo (Nuance Labs, HeyGen, autre).
- **Hors ligne d'abord** : la séance fonctionne sans réseau ni coût, ce qui permet un usage en classe dès maintenant.
- **Données** : localStorage uniquement, pseudonymes, export SAFE ; compatible avec le scan RGPD du dépôt.
