# VeriClaim — Plan de l'équipe (HackShield Graduate Hackathon 2026, challenge Data & AI)

> **Document de travail, écrit avant le développement.** Il garde la trace de nos choix de conception.
> Le système livré, ses résultats et ses limites sont décrits dans le [README](../README.md), qui fait foi
> en cas de différence (par exemple, la vision a finalement trois modèles : voir README, section 5).

---

## Sommaire

1. [Le sujet en clair](#1-le-sujet-en-clair)
2. [Vocabulaire indispensable](#2-vocabulaire-indispensable)
3. [Les données dont on dispose](#3-les-données-dont-on-dispose)
4. [Ce que fait notre système, de bout en bout](#4-ce-que-fait-notre-système-de-bout-en-bout)
5. [Architecture et choix techniques](#5-architecture-et-choix-techniques)
6. [Le vocabulaire commun (étiquettes partagées)](#6-le-vocabulaire-commun-étiquettes-partagées)
7. [Détail de chaque composant](#7-détail-de-chaque-composant)
8. [La logique de décision](#8-la-logique-de-décision)
9. [Les 4 cas officiels et le résultat attendu](#9-les-4-cas-officiels-et-le-résultat-attendu)
10. [Données synthétiques à préparer](#10-données-synthétiques-à-préparer)
11. [Évaluation et métriques](#11-évaluation-et-métriques)
12. [Structure du dépôt](#12-structure-du-dépôt)
13. [Formats de sortie](#13-formats-de-sortie)
14. [Répartition des tâches et planning](#14-répartition-des-tâches-et-planning)
15. [Règles Git et sécurité](#15-règles-git-et-sécurité)
16. [Livrables finaux](#16-livrables-finaux)
17. [Questions probables du jury](#17-questions-probables-du-jury)
18. [Points encore ouverts](#18-points-encore-ouverts)

---

## 1. Le sujet en clair

Un client assuré chez AXA a un accident de voiture. Il envoie un **dossier de sinistre** : un formulaire, des photos des dégâts et le devis du garagiste.

Aujourd'hui, un gestionnaire lit tout à la main et répond à trois questions :

1. **Est-ce que le contrat du client paie pour ça ?** → *couvert* ou *non couvert*
2. **Est-ce que c'est suspect ?** → score de risque de fraude
3. **Est-ce que j'ai assez d'éléments pour décider seul ?** → sinon, *revue humaine*

**Notre mission : construire un programme qui fait ce travail automatiquement, et qui justifie chaque décision** en citant les preuves (« le devis dit 1850 € ») et les articles du contrat (« C-01 »).

Ce qui compte pour le jury (grille sur 100) :

| Critère | Points |
| --- | ---: |
| Fonctionnement et complétude du prototype | 25 |
| Qualité de l'approche multimodale (texte + document + image) | 20 |
| Pertinence de la fraude et de la décision | 15 |
| Rigueur des mesures et de l'évaluation | 15 |
| Traçabilité et explicabilité | 10 |
| Qualité du code et de la documentation | 10 |
| Présentation et démonstration | 5 |

**Priorité absolue : une chaîne complète qui marche et qui est mesurée**, plutôt que beaucoup de modules à moitié finis.

---

## 2. Vocabulaire indispensable

| Terme | Signification |
| --- | --- |
| **Sinistre / claim** | La demande d'indemnisation du client après un accident |
| **Police / policy** | La fiche contrat personnelle du client : ce qu'il a acheté, ses dates, sa franchise |
| **Contrat / conditions générales** | Le règlement commun à tous (articles C-01 à C-05) |
| **Garantie / coverage** | Ce qui est couvert : `collision_damage` (dégâts sur sa voiture après accident), `theft` (vol), `glass` (vitres), `third_party_liability` (responsabilité civile : uniquement les dégâts causés **aux autres**) |
| **Devis** | Document du garagiste, fait **avant** réparation, qui chiffre le coût (montant, date, zone réparée) |
| **Franchise / deductible** | Part que le client paie toujours lui-même. Remboursement = `max(0, devis − franchise)` |
| **Couvert / non couvert** | L'assurance paie / ne paie pas |
| **Revue humaine** | Le dossier est transmis à un gestionnaire (pièce manquante, doute) |
| **Revue fraude** | Le dossier est transmis à un enquêteur (contradictions). **Ce n'est jamais une accusation.** |
| **Preuve / evidence** | Une information extraite d'une pièce, avec un identifiant `ev-...` |
| **EvidenceStore** | Le carnet qui regroupe toutes les preuves d'un dossier, au format imposé |
| **Arbitre** | Le composant qui prend la décision finale en ne lisant **que** les preuves |
| **RAG** | Recherche des articles du contrat pertinents (BM25 + embeddings) |
| **SLM** | *Small Language Model* (petit LLM local, ex. Qwen 2.5 7B via Ollama) |

---

## 3. Les données dont on dispose

Toutes les données sont **synthétiques** (fictives). Aucune donnée réelle ne doit être ajoutée.

### 3.1 Ce que le client envoie (l'entrée)

**`data/synthetic-dataset/claims.json`** — 4 dossiers de test :

| Champ | Exemple | Usage |
| --- | --- | --- |
| `claim_id` | `CLM-SYN-001` | Identifiant du dossier |
| `policy_id` | `POL-SYN-AUTO-001` | Clé pour retrouver la police du client |
| `incident.date` | `2026-11-17` | Comparée à la période du contrat et à la date du devis |
| `incident.type` | `collision` / `mechanical_failure` | Comparé aux garanties ; choisit C-01 ou C-02 |
| `incident.description` | `Lateral impact while parking.` | Texte libre → classifieur (zone, gravité, type, récit vague) |
| `estimated_amount_eur` | `1850` | Montant **réclamé** → comparé au devis |
| `attachments` | photo(s) + devis | Pièces à analyser ; absence = pièce manquante |
| `reported_by` | `policyholder` | Contexte |

| Dossier | Date | Type | Description | Réclamé | Pièces |
| --- | --- | --- | --- | ---: | --- |
| 001 | 17/11 | collision | Choc latéral en se garant | 1850 € | photo gauche + devis |
| 002 | 20/11 | collision | Choc avant à basse vitesse | 4200 € | photo avant **uniquement** |
| 003 | 25/11 | collision | Gros dégâts, incident nocturne « allégué » | 9800 € | photo gauche + devis |
| 004 | 28/11 | mechanical_failure | Panne moteur sans collision | 3100 € | devis uniquement |

**`data/sample-claim/claim.json`** — 1 dossier de démonstration dans un **format différent** (montant dans `incident`, police intégrée, pièces typées, champs `declared_at`, `location`, `domain`). → Il faut **normaliser les deux formats** dans un seul modèle Pydantic `Claim`.

**Pièces jointes (`data/sample-claim/`)** :

| Fichier | Contenu |
| --- | --- |
| `repair-estimate.txt` | Devis DEV-001 : zone « aile avant gauche et portière avant gauche », **1850 EUR TTC**, daté du **2026-11-18** |
| `damage-left-side.svg` | Dessin : dégât sur la portière avant gauche |
| `damage-front-bumper.svg` | Dessin : vue avant **sans dégât** |
| `damage-rear-view.svg` | Dessin : vue arrière **sans dégât** |

⚠️ Les SVG contiennent une balise `<desc>` qui décrit la réponse. **On ne la lit pas** (ce serait tricher) : on convertit en PNG (`cairosvg`) et on analyse l'image.

⚠️ Les 4 dossiers réutilisent **le même devis** (1850 €, 18/11). C'est ce qui crée les incohérences des dossiers 003 et 004.

### 3.2 Ce qu'AXA possède déjà (le référentiel)

**`data/synthetic-dataset/policies.json`** — fiche contrat de chaque client (recherche directe par `policy_id`, pas d'IA) :

| Police | Formule | Période | Garanties | Franchise |
| --- | --- | --- | --- | ---: |
| 001 | premium | 01/01 → 31/12/2026 | collision, vol, vitres | 300 € |
| 002 | premium | 01/01 → 31/12/2026 | collision, vol, vitres | 500 € |
| 003 | standard | **01/06** → 31/12/2026 | collision | 750 € |
| 004 | basic | 01/01 → 31/12/2026 | **responsabilité civile uniquement** | 0 € |

**`data/synthetic-dataset/contracts/auto-policy-synthetic.md`** — le règlement (cherché par RAG) :

| Article | Règle | S'applique quand |
| --- | --- | --- |
| **C-01** | Collision couverte si l'accident est dans la période du contrat **et** si les dégâts correspondent à l'événement déclaré | Collision |
| **C-02** | Panne mécanique sans collision exclue de la garantie collision | `mechanical_failure` |
| **C-03** | Description + preuves des dégâts obligatoires. Une preuve manquante ne prouve pas la fraude → revue humaine | Pièce manquante |
| **C-04** | Contradictions importantes (date, description, devis, historique) → revue fraude. Un signal n'est pas une preuve | Incohérences |
| **C-05** | Si accepté, la franchise est soustraite du montant éligible | Dossier couvert |

### 3.3 Le format imposé

**`contracts/evidence-store.schema.json`** — chaque preuve doit avoir :
`evidence_id` (format `^ev-[a-z0-9-]+$`), `source_type` (`form|image|pdf|audio|contract`), `source_ref` (fichier + endroit), `claim` (phrase lisible), `confidence` (0 à 1), `attributes` (valeurs exploitables).
Plus un bloc `fraud {score, signals}` et `consistency {status, issues}`.

### 3.4 Les corrigés (pour s'évaluer)

- **`data/synthetic-dataset/expected-results.json`** : décision, route, risque de fraude et citations attendues pour les 4 cas.
- **`data/sample-claim/expected-evidence-store.json`** : le carnet de preuves idéal pour le dossier de démo (modèle de nommage : `ev-form-incident-date`, `ev-pdf-estimate-amount`, `ev-image-left-side-damage`...).

⚠️ Ces corrigés sont **visibles** : on ne doit pas mesurer nos résultats finaux uniquement dessus → on crée notre propre jeu de test (section 10).

### 3.5 Données externes

- **VehiDE** (Kaggle `hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection`, ~2,35 Go, licence Apache 2.0) : 13 945 photos réelles de voitures abîmées, 8 catégories de dégâts, contours en pixels. **Ne jamais pousser ces images sur GitHub.**
- VehiDE donne **le type de dégât et sa position dans l'image**, mais **pas le côté de la voiture** (avant/arrière/gauche/droite) ni de photos sans dégât → d'où l'ajout de **CLIP**.

---

## 4. Ce que fait notre système, de bout en bout

Exemple avec le dossier **001** :

```
ENTRÉE : formulaire + photo + devis
   │
   ▼
① VALIDATION      Le dossier est complet ? Les fichiers existent ? → oui
   │              Récupère la police POL-SYN-AUTO-001 (collision, 01/01→31/12, franchise 300 €)
   ▼
② LECTURE (en parallèle)
   ├─ Formulaire  → date 17/11, type collision, réclame 1850 €
   ├─ Description → [encoder fine-tuné] event=collision, zone=unknown, severity=minor, vague=non
   ├─ Devis       → [regex] 1850 €, daté du 18/11, zone=left
   └─ Photo       → [CNN VehiDE] bosse, gravité moyenne  +  [CLIP] côté gauche
   ▼
③ CARNET DE PREUVES (EvidenceStore) : chaque info devient une fiche ev-...
   ▼
④ ANALYSES (en parallèle)
   ├─ Cohérence   → 1850 = 1850 ✅ ; devis après accident ✅ ; zone devis = zone photo ✅
   ├─ Fraude      → aucun signal → score 0,05
   └─ RAG contrat → C-01, C-05
   ▼
⑤ DÉCISION (règles Python)  → COUVERT, 1850 − 300 = 1550 €
   ▼
⑥ VÉRIFICATION  → toutes les citations existent ✅
   ▼
⑦ RÉDACTION (SLM local) → explication + lettre au client
   ▼
SORTIE : evidence-store.json + decision.json + lettre
```

**Principe clé : les modèles d'IA lisent et rédigent, mais ce sont des règles Python qui décident.**
Une décision qui engage de l'argent doit être reproductible et justifiable.

---

## 5. Architecture et choix techniques

```
Dossier ─► Validation ─► ┌ Agent formulaire ─────────┐
                         ├ Agent description (encoder)┤
                         ├ Agent devis (regex) ───────┤─► EvidenceStore ─► ┌ Auditeur cohérence ┐
                         └ Agent vision (VehiDE+CLIP) ┘                    ├ Score de fraude    ├─► Arbitre (règles)
                                                                           └ RAG contrat        ┘      │
                                                                                          Validateur de citations
                                                                                                       │
                                                       ┌──────────────── automatique / revue humaine / revue fraude
                                                       ▼
                                             Rédaction (SLM) + portail Streamlit
```

| Composant | Rôle | Technique | IA ? |
| --- | --- | --- | --- |
| Validation | Contrôler le dossier, joindre la police | Python + Pydantic | Non |
| Agent formulaire | Extraire date, type, montant, infos police | Python | Non |
| Agent description | Classer le texte libre du client | **Encoder `xlm-roberta-base` fine-tuné, 4 têtes** | Oui (entraîné par nous) |
| Agent devis | Extraire montant, date, zone | **Regex + dictionnaire de zones** (SLM en secours) | Non |
| Agent vision — dégât | Type de dégât + gravité | **CNN pré-entraîné (ResNet50/EfficientNet, `timm`) fine-tuné sur VehiDE** | Oui (entraîné par nous) |
| Agent vision — zone | Côté de la voiture, intacte ou non | **CLIP zero-shot** (`openai/clip-vit-base-patch32`) | Oui (pré-entraîné) |
| EvidenceStore | Carnet de preuves unique | Pydantic (schéma fourni) | Non |
| Auditeur de cohérence | Comparer les pièces entre elles | Règles Python | Non |
| Score de fraude | Signaux pondérés explicables | Règles Python | Non |
| RAG contrat | Trouver les articles applicables | BM25 (`rank_bm25`) + embeddings `BAAI/bge-large-en-v1.5`, confirmation par règle | Oui (pré-entraîné) |
| Arbitre | Décider | `if / elif / else` | Non |
| Validateur | Rejeter les citations inventées | Python | Non |
| Rédaction | Explication + lettre | **SLM local** `qwen2.5:7b` via Ollama (+ template de secours) | Oui |
| Orchestration | Enchaîner les étapes | LangGraph (graphe fixe) ou Python simple | Non |
| Interface | Espace client (vérification en direct), espace gestionnaire (preuves cliquables), évaluation | Streamlit multipage | Non |

Pourquoi un **SLM local** : la fiche projet de l'organisateur demande un « modèle local », c'est gratuit (0 € par dossier) et les données des clients ne quittent pas la machine.

### 5.1 Ce qu'on entraîne et ce qu'on utilise tel quel

**Deux modèles seulement sont fine-tunés par l'équipe :**

| | 1. Encoder de description | 2. CNN sur VehiDE |
| --- | --- | --- |
| Ce qu'il fait | **Classe** le texte libre du client (ce n'est pas de l'extraction : il choisit une étiquette dans une liste) | Dit quel **type de dégât** et quelle **gravité** sur la photo |
| Modèle de départ | `xlm-roberta-base` (multilingue FR/EN) | ResNet50 ou EfficientNet (`timm`) pré-entraîné |
| Têtes ajoutées | `event_type`, `zone`, `severity`, `vague` | types de dégâts (multi-label), gravité |
| Données | Dataset synthétique généré par le SLM (~800) + ~60 exemples écrits à la main pour le test (section 10.1) | VehiDE + photos de voitures intactes pour la classe « aucun dégât » (section 10.3) |
| Où | Kaggle / Colab, GPU gratuit, 15-30 min | Kaggle Notebooks (VehiDE déjà disponible), 1-2 h |
| Métriques | Accuracy et F1 par tête, comparés au zero-shot `bart-large-mnli` et à SetFit | F1 par classe, accuracy de la gravité, sur le split de validation VehiDE |

**Tout le reste n'est pas entraîné :**

| Composant | Technique | Entraînement |
| --- | --- | --- |
| Zone de la photo, voiture intacte ou abîmée | CLIP zero-shot | Non (VehiDE ne contient pas le côté de la voiture) |
| Devis | Regex + dictionnaire de zones | Non |
| Recherche dans le contrat | BM25 + embeddings `bge` | Non |
| Cohérence, fraude, décision | Règles Python | Non (poids et seuils réglés sur le jeu dev) |
| Explication et lettre | SLM local `qwen2.5` | Non |

**Ordre de travail :** lancer **tout de suite** les deux entraînements (ce sont les tâches les plus longues), et construire en parallèle le reste de la chaîne avec des **valeurs provisoires** à la place des modèles. On branche les modèles quand ils sont prêts.

---

## 6. Le vocabulaire commun (étiquettes partagées)

**Tous les extracteurs (description, devis, photo) doivent sortir exactement ces valeurs.** C'est ce qui permet de les comparer.

| Champ | Valeurs autorisées |
| --- | --- |
| `zone` | `front`, `rear`, `left`, `right`, `roof`, `unknown` |
| `event_type` | `collision`, `mechanical_failure`, `theft`, `glass`, `vandalism`, `other` |
| `severity` | `none`, `minor`, `moderate`, `major` |
| `vague` | `true`, `false` |

Règle de comparaison : une valeur `unknown` **ne déclenche pas** d'incohérence (on ne peut pas comparer), elle baisse seulement la confiance.

Ces listes sont définies **une seule fois** dans `vericlaim/schemas.py` (Enums) et importées partout.

---

## 7. Détail de chaque composant

### 7.1 Validation (`nodes/validate.py`)
- Charge le dossier (2 formats) → modèle Pydantic `Claim` normalisé.
- Joint la police : `policies[policy_id]`. Police introuvable → `invalid_input`.
- Vérifie l'existence et le format de chaque pièce (`.svg .png .jpg .pdf .txt`).
- Classe les pièces : images → agent vision ; documents → agent devis.
- Sortie : `status` (`ok` / `invalid_input`), `missing` (ex. `["estimate"]`), pièces par type.
- Une pièce manquante **n'arrête pas** la chaîne : l'arbitre enverra en revue humaine.

### 7.2 Agent formulaire (`nodes/form_agent.py`)
Preuves produites (confiance 1,0) : `ev-form-incident-date`, `ev-form-incident-type`, `ev-form-amount`, `ev-policy-period`, `ev-policy-coverage`, `ev-policy-deductible`.

### 7.3 Agent description (`nodes/description_agent.py`)
- Modèle : encoder multilingue + 4 têtes de classification (`event_type`, `zone`, `severity`, `vague`).
- Entrée : `incident.description`. Sortie : preuve `ev-form-description` avec les 4 étiquettes et leur probabilité.
- Probabilité max < 0,6 sur une tête → valeur `unknown` pour cette tête.
- Baselines à comparer : zero-shot `facebook/bart-large-mnli` et SetFit.

### 7.4 Agent devis (`nodes/doc_agent.py`)
| Info | Regex | Normalisation |
| --- | --- | --- |
| Montant | `Montant total TTC:\s*([\d\s.,]+)\s*EUR` | « 1 850,00 » → 1850.0 |
| Date | `Date du devis:\s*(\d{4}-\d{2}-\d{2})` (+ format `JJ/MM/AAAA`) | `date` Python |
| Zone | `Zone:\s*(.+)` | Dictionnaire : avant→front, arrière→rear, gauche→left, droite→right, toit→roof ; pièces : aile, portière, pare-chocs, capot… |

- Preuves : `ev-pdf-estimate-amount`, `ev-pdf-estimate-date`, `ev-pdf-estimate-zone`.
- Erreurs : rien trouvé → `extraction_failed` ; deux montants → `ambiguous`.
- Bonus : générer un vrai PDF du devis (`reportlab`) et le lire avec `pdfplumber`.

### 7.5 Agent vision (`nodes/vision_agent.py`)
1. SVG → PNG (`cairosvg`). Image floue (variance du Laplacien OpenCV trop basse) → `low_quality`.
2. **CNN fine-tuné sur VehiDE** → types de dégâts (multi-label) + gravité.
3. **CLIP zero-shot** → zone et état :
   ```
   "a photo of the front of a car" / "... the rear of a car" /
   "... the left side of a car"    / "... the right side of a car"
   "a photo of an undamaged car"   / "a photo of a damaged car"
   ```
4. Preuve : `ev-image-<fichier>-damage` avec `{damage_types, severity, zone, damaged: bool}`.

Limites connues (à écrire dans le rapport) :
- CLIP est faible sur **gauche vs droite** (effet miroir).
- Modèle entraîné sur photos réelles, testé sur dessins SVG → *domain shift*. Les métriques du CNN se mesurent sur le split de test VehiDE.

### 7.6 Auditeur de cohérence (`nodes/consistency.py`)
| Règle | Comparaison | Effet |
| --- | --- | --- |
| R1 Montant | réclamé vs devis (écart > 10 %) | incohérence forte |
| R2 Chronologie | date devis < date accident | incohérence forte |
| R3 Période | date accident hors `[effective_from, effective_to]` | non couvert |
| R4 Type | `incident.type` vs `event_type` de la description | incohérence |
| R5 Zone | description vs devis vs photo (valeurs connues) | incohérence moyenne |
| R6 Gravité | gravité déclarée/photo vs montant du devis | incohérence faible |
| R7 Photo intacte | photo « sans dégât » alors qu'un choc est déclaré | incohérence moyenne |

Sortie : `consistency = {status: consistent|ambiguous|inconsistent, issues: [...]}`, chaque problème cite les `ev-...` comparés.

### 7.7 Score de fraude (`nodes/fraud.py`)
Somme des poids des signaux déclenchés, plafonnée à 1. Poids de départ (à ajuster sur le jeu **dev** uniquement) :

| Signal | Poids |
| --- | ---: |
| Montant réclamé ≠ devis | 0,45 |
| Devis daté avant l'accident | 0,30 |
| Type déclaré ≠ type décrit | 0,30 |
| Zone incohérente entre pièces | 0,25 |
| Photo intacte alors que choc déclaré | 0,20 |
| Gravité incohérente avec le montant | 0,15 |
| Récit vague (« alleged », « je crois »...) | 0,10 |

- Seuil : score ≥ 0,5 → **revue fraude**. Seuil final justifié par la distribution des scores sur le jeu dev.
- Chaque signal stocke `{name, weight, evidence_ids, explanation}`.
- Vocabulaire imposé : « signal de risque », **jamais** « fraude avérée ».

### 7.8 RAG contrat (`nodes/contract_rag.py`)
1. Découper `auto-policy-synthetic.md` sur `## Clause` → `{C-01: texte, ...}` (registre des clauses).
2. Indexer : BM25 + embeddings `bge` (une seule fois au démarrage).
3. Requête construite depuis les **preuves** (pas la description brute), ex. `"mechanical failure engine without collision coverage"`.
4. Score hybride `0,5 × BM25_normalisé + 0,5 × cosinus` → top 3 (reranker `bge-reranker-v2-m3` en bonus).
5. **Confirmation par règle** : C-01 si collision et date dans la période ; C-02 si `mechanical_failure` ; C-03 si pièce manquante ; C-04 si incohérent ; C-05 si couvert.
6. Métrique : recall@3 par rapport à `required_citations`.

`policies.json` n'est **pas** cherché par RAG : c'est une lecture directe par clé.

### 7.9 Arbitre + validateur (`nodes/arbiter.py`)
- Signature « aveugle » : `arbitrate(store: EvidenceStore, clauses: list[Clause]) -> Decision`. Aucun chemin de fichier en entrée.
- Test obligatoire : supprimer les pièces brutes après extraction → l'arbitre rend la même décision.
- Validateur : chaque citation (`ev-...` ou `C-...`) doit exister dans le carnet ou le registre de clauses. Sinon `citation_invalid` → 1 nouvelle génération → sinon template Python.

### 7.10 Rédaction (`nodes/letter.py`)
- SLM local reçoit **uniquement** la décision et les preuves citées, répond en JSON `{explanation, citations}`.
- Sans Ollama disponible → template Jinja2 (le système fonctionne toujours).

### 7.11 Orchestration (`graph.py`)
- LangGraph avec **graphe fixe** (les flèches sont écrites dans le code, aucun LLM ne choisit le chemin).
- Agents de lecture en parallèle, analyses en parallèle, branchement conditionnel après l'arbitre.
- Décorateur `@traced` sur chaque nœud : durée, statut, erreurs → latence p95.

### 7.12 Application interactive (Streamlit multipage)

La fiche projet prévoit un **portail client** (déposer un dossier, suivre son état) et un **portail agent** (file de revue, décision). Notre application a 3 pages :

```
app/
├── Accueil.py
└── pages/
    ├── 1_Client.py         # déclarer un sinistre, vérification en direct
    ├── 2_Gestionnaire.py   # file de revue, décision, preuves cliquables
    └── 3_Evaluation.py     # tableau de bord des métriques
```

**Page 1 — Espace client : vérifier pendant la saisie**

Chaque fois que le client ajoute un élément, les agents **rapides** tournent immédiatement :

| Action du client | Vérification en direct | Agent utilisé |
| --- | --- | --- |
| Remplit date, type, montant | Champs obligatoires, date pas dans le futur, date dans la période de son contrat | Validation + police |
| Écrit sa description | Zone absente → « Précisez le côté : gauche ou droite ? » ; type décrit ≠ type choisi → avertissement | Encoder (4 têtes) |
| Dépose une photo | Floue → « à reprendre » ; aucun dégât visible → avertissement | Vision (qualité + CLIP) |
| Dépose le devis | Montant et date lus et affichés pour confirmation ; illisible → « à redéposer » | Regex devis |
| Avant l'envoi | Barre de complétude (ex. « 4 éléments sur 5 valides ») | Validation |

⚠️ **Règle importante : l'application prévient, elle ne bloque pas.** Le client peut envoyer un dossier incomplet :
- dans la réalité, il n'a parfois pas encore son devis ;
- le jury teste des dossiers incomplets (cas 002, pièce supprimée) et veut voir le système les orienter en revue humaine.

À l'envoi, la **chaîne complète** tourne (cohérence, RAG, fraude, décision, lettre) et le client voit l'état de son dossier.

**Page 2 — Espace gestionnaire**
- File des dossiers triée par route (automatique / revue humaine / revue fraude) et par score.
- Fiche d'un dossier : décision, montant, score de risque, articles cités, signaux détectés.
- **Preuves cliquables** : `ev-pdf-estimate-amount` ouvre le devis avec la ligne surlignée ; une preuve image ouvre la photo avec la zone encadrée.
- Actions : valider, corriger la décision, demander une pièce au client.

**Page 3 — Évaluation**
- Affiche `results/metrics.json` : exactitude, matrice de confusion du routage, taux de revue humaine, citations valides, latence, F1 des modèles.

**Règles techniques**
- L'application **appelle le même code** que la ligne de commande (`vericlaim/`) : aucune logique en double.
- Le système doit aussi fonctionner **sans interface** (CLI + tests), pour l'évaluation.
- **Priorité : l'interface vient en dernier** (jeudi matin), une fois que la chaîne passe les 4 cas.

---

## 8. La logique de décision

Les questions sont posées **dans cet ordre** ; la première réponse négative donne la décision.

```
Dossier
  │
  ├─ Q1 Pièce obligatoire manquante / extraction impossible ?   ── oui ─► REVUE HUMAINE  (C-03)
  │
  ├─ Q2 Type exclu (panne) ou garantie non souscrite ?          ── oui ─► NON COUVERT    (C-02)
  │
  ├─ Q3 Accident hors de la période du contrat ?                ── oui ─► NON COUVERT    (C-01)
  │
  ├─ Q4 Score de fraude ≥ 0,5 ou dossier incohérent ?           ── oui ─► REVUE FRAUDE   (C-01, C-04)
  │
  ├─ Q5 Preuve clé avec confiance < 0,7 ?                       ── oui ─► REVUE HUMAINE
  │
  └─ sinon ─► COUVERT, montant = max(0, devis − franchise)                               (C-01, C-05)
```

Pourquoi l'exclusion (Q2) passe **avant** la fraude (Q4) : si le dossier est refusé, aucun argent n'est versé, il n'y a donc rien à enquêter. C'est ce qu'attend le corrigé pour le dossier 004.

---

## 9. Les 4 cas officiels et le résultat attendu

| Dossier | Ce que le système doit voir | decision | route | fraude | montant | citations |
| --- | --- | --- | --- | --- | ---: | --- |
| **001** | Tout est cohérent : 1850 = 1850, devis (18/11) après l'accident (17/11), dans la période, collision couverte | `covered` | `automatic` | faible (~0,05) | **1550 €** | C-01, C-05 |
| **002** | **Pas de devis** ; en plus, la seule photo (avant) ne montre **aucun dégât** alors qu'un choc avant est déclaré | `undetermined` | `human_review` | inconnu | — | C-03 |
| **003** | Réclame **9800 €** vs devis **1850 €** ; devis daté du **18/11** pour un accident du **25/11** ; récit vague (« alleged overnight ») | `undetermined` | `fraud_review` | élevé (~0,85) | — | C-01, C-04 |
| **004** | `mechanical_failure` exclu, et la police ne couvre que la responsabilité civile | `not_covered` | `automatic` | faible | 0 € | C-02 |

Ces 4 cas doivent être des **tests pytest** qui passent à chaque commit.

---

## 10. Données synthétiques à préparer

### 10.1 Dataset de descriptions (pour fine-tuner l'encoder)

**Format** — `data/generated/descriptions.jsonl`, une ligne par exemple :
```json
{"text": "Choc à l'arrière en reculant sur un parking", "lang": "fr",
 "event_type": "collision", "zone": "rear", "severity": "minor", "vague": false}
```

**Taille et répartition**
- ~800 exemples générés par le SLM → **train 80 % / validation 20 %**.
- **~60 exemples écrits à la main par nous** → **test** (jamais utilisés pour l'entraînement). Ils évitent d'évaluer le modèle sur le même « style » que celui qui l'a généré.
- Langues : environ 50 % français, 50 % anglais (les dossiers officiels sont en anglais, la démo en français).
- Classes équilibrées : chaque `zone`, `event_type`, `severity` doit avoir au moins 50 exemples.
- Variété : phrases courtes et longues, fautes de frappe, style oral, mélange FR/EN, descriptions sans zone (→ `unknown`), récits vagues (→ `vague: true`).

**Prompt de génération (à adapter)**
```
Génère 20 descriptions de sinistres automobiles écrites par des clients, en {langue}.
Pour chacune, renvoie un objet JSON avec les champs :
text, event_type (collision|mechanical_failure|theft|glass|vandalism|other),
zone (front|rear|left|right|roof|unknown), severity (none|minor|moderate|major),
vague (true si le récit est hésitant ou imprécis).
Contraintes : {contraintes de la série, ex. "zone=rear, severity=major, style familier"}.
Réponds uniquement par une liste JSON.
```
- Générer par **séries ciblées** (une combinaison d'étiquettes par série) pour contrôler l'équilibre.
- Valider chaque ligne avec Pydantic, supprimer les doublons.
- **Relire à la main ~100 exemples** et corriger les étiquettes fausses.

**Entraînement**
- Modèle : `xlm-roberta-base` (ou `distilbert-base-multilingual-cased` si GPU limité).
- Architecture : encoder partagé + 4 couches linéaires ; loss = somme des 4 cross-entropies.
- 3 à 5 epochs, lr 2e-5, batch 16, sur GPU Kaggle/Colab.
- Sauvegarder le meilleur modèle (sur la validation) dans `models/description_encoder/` (**hors Git** si > 100 Mo ; documenter comment le régénérer).

### 10.2 Dossiers synthétiques pour l'évaluation de bout en bout

Script `eval/generate_cases.py` : part des 4 cas et applique des **perturbations** dont on connaît la bonne réponse.

| Perturbation | Résultat attendu |
| --- | --- |
| Montant réclamé gonflé (×2 à ×6) | `fraud_review` |
| Devis daté avant l'accident | `fraud_review` |
| Date d'accident hors période du contrat | `not_covered` |
| Suppression du devis ou de la photo | `human_review` |
| Photo d'un autre côté que la description | `fraud_review` ou `human_review` |
| `mechanical_failure` | `not_covered` |
| Police sans garantie collision | `not_covered` |
| Image illisible / fichier corrompu | `human_review` (`low_quality`) |
| Montant inférieur à la franchise | `covered`, montant 0 € |
| Dossier propre avec d'autres montants et dates | `covered`, montant = devis − franchise |

- ~60 dossiers → **dev 50 % / test 50 %**. Les poids et seuils sont réglés **sur dev uniquement**.
- Chaque dossier généré a son `expected` (décision, route, citations).

### 10.3 Vision : préparation de VehiDE
1. Charger VehiDE dans un **Kaggle Notebook** (dataset déjà disponible, GPU gratuit).
2. Lire les annotations VIA JSON (`0Train_via_annos.json`, `0Val_via_annos.json`) → pour chaque image : liste des types de dégâts (multi-label) + aire totale des polygones / aire de l'image.
3. Gravité dérivée de l'aire : seuils à fixer sur la distribution (ex. < 2 % = minor, 2–8 % = moderate, > 8 % = major).
4. Ajouter des images de voitures **intactes** (classe « aucun dégât »), sinon le modèle verra des dégâts partout.
5. Fine-tuner un modèle `timm` pré-entraîné ; rapporter F1 par classe sur le split de validation VehiDE.
6. CLIP : étiqueter **nous-mêmes ~50 photos** (zone) et mesurer son accuracy.

---

## 11. Évaluation et métriques

Script `eval/evaluate.py` → `results/metrics.json` (chiffres repris dans le rapport).

| Famille | Métriques |
| --- | --- |
| Décision et routage | exactitude, matrice de confusion des routes, taux de revue humaine, taux de décisions sans citation valide (**doit être 0**) |
| Fraude | précision, rappel, F1, distribution des scores, exemples de faux positifs / faux négatifs |
| Extraction | exact match des champs du devis ; accuracy et F1 par tête de l'encoder (vs baselines) ; F1 par classe du CNN ; accuracy de CLIP |
| RAG | recall@3 des clauses attendues |
| Traçabilité | % de citations existantes dans le carnet ; nombre d'erreurs de schéma et de régénérations |
| Exploitation | latence moyenne et p95 par dossier, taux d'échec par agent, coût estimé (≈ 0 € en local, à justifier), comportement sans modèle / sans image / sans document |

Tests pytest obligatoires (`tests/`) :
- les 4 cas officiels ;
- au moins une perturbation (pièce supprimée, date modifiée, fichier illisible) ;
- arbitre aveugle (pièces brutes supprimées → même décision) ;
- fausse citation injectée → rejetée ;
- validation du carnet contre `evidence-store.schema.json`.

---

## 12. Structure du dépôt

```
.
├── README.md                    # installation, lancement, résultats (obligatoire)
├── PLAN_HACKATHON.md            # ce document
├── requirements.txt
├── .env.example                 # LLM_MODEL=ollama/qwen2.5:7b ...
├── vericlaim/
│   ├── schemas.py               # Pydantic + Enums du vocabulaire commun
│   ├── loaders.py               # lecture des 2 formats de dossier + polices
│   ├── graph.py                 # orchestration
│   ├── run.py                   # CLI : python -m vericlaim.run --claim CLM-SYN-001
│   └── nodes/
│       ├── validate.py
│       ├── form_agent.py
│       ├── description_agent.py
│       ├── doc_agent.py
│       ├── vision_agent.py
│       ├── consistency.py
│       ├── fraud.py
│       ├── contract_rag.py
│       ├── arbiter.py
│       └── letter.py
├── training/
│   ├── generate_descriptions.py # dataset synthétique via SLM
│   ├── train_description_encoder.py
│   └── vehide_finetune.ipynb    # notebook Kaggle
├── eval/
│   ├── generate_cases.py
│   └── evaluate.py
├── app/                         # application Streamlit (client, gestionnaire, évaluation)
├── tests/
├── data/                        # données fournies (ne pas modifier) + data/generated/
├── models/                      # modèles entraînés (hors Git si trop lourds)
├── results/                     # evidence-store.json, decision.json, metrics.json
└── report/                      # rapport PDF
```

---

## 13. Formats de sortie

**`results/<claim_id>/decision.json`** (format de `RESULTS_EXPECTATIONS.md`) :
```json
{
  "claim_id": "CLM-SYN-001",
  "decision": "covered",
  "route": "automatic",
  "fraud_score": 0.05,
  "fraud_signals": [],
  "eligible_amount_eur": 1550,
  "citations": ["ev-form-incident-date", "ev-pdf-estimate-amount", "ev-policy-deductible", "C-01", "C-05"],
  "confidence": 0.91,
  "needs_human_review": false,
  "explanation": "Collision du 17/11/2026 couverte (C-01). Devis de 1850 EUR moins franchise de 300 EUR (C-05) : 1550 EUR."
}
```
- `decision` ∈ `covered | not_covered | undetermined`
- `route` ∈ `automatic | human_review | fraud_review`

**`results/<claim_id>/evidence-store.json`** : conforme à `contracts/evidence-store.schema.json`.

**`results/example-decision.json`** : un exemple à la racine de `results/`, demandé explicitement par les organisateurs.

---

## 14. Répartition des tâches et planning

Hypothèse prudente sur la date limite : **jeudi 10 décembre, 23h59** (voir section 18).

### Personne A — Vision + intégration

- [ ] Créer le fork et la branche de l'équipe
- [ ] `schemas.py` (**avec B, en premier, 30 min**)
- [ ] Kaggle Notebook : charger VehiDE, préparer les étiquettes (types + gravité)
- [ ] Fine-tuning CNN `timm` + métriques sur le split de validation
- [ ] CLIP zero-shot : zone + intacte/abîmée ; étiqueter 50 photos et mesurer
- [ ] `vision_agent.py` (CNN + CLIP + contrôle de qualité)
- [ ] `graph.py` (orchestration) et `run.py`
- [ ] Application Streamlit : page client (vérification en direct), page gestionnaire, page évaluation

### Personne B — Texte + décision

- [ ] `schemas.py` (**avec A**)
- [ ] `loaders.py`, `validate.py`, `form_agent.py`
- [ ] `doc_agent.py` (regex + dictionnaire de zones)
- [ ] `generate_descriptions.py` → dataset ; relecture manuelle ; 60 exemples de test écrits à la main
- [ ] `train_description_encoder.py` + baselines zero-shot et SetFit
- [ ] `consistency.py`, `fraud.py`, `contract_rag.py`, `arbiter.py`, `letter.py`

### Ensemble

- [ ] Tests pytest des 4 cas + perturbations
- [ ] `generate_cases.py` + `evaluate.py` → `metrics.json`
- [ ] README (installation, lancement, résultats)
- [ ] Rapport PDF
- [ ] Répétition de la démo (5 à 8 minutes)

### Planning

| Créneau | Personne A | Personne B | Jalon |
| --- | --- | --- | --- |
| Mer. matin | Schemas, lancement VehiDE sur Kaggle | Schemas, loaders, validation, regex devis | |
| Mer. après-midi | Entraînement CNN, CLIP | Génération du dataset de descriptions | |
| Mer. soir | Agent vision branché | Règles : cohérence, fraude, arbitre, RAG | ✅ **Les 4 cas passent de bout en bout** (avec des valeurs provisoires si un modèle n'est pas prêt) |
| Jeu. matin | Orchestration finale, Streamlit | Entraînement encoder + baselines | |
| Jeu. après-midi | Métriques vision, cas de démo | Générateur de cas, `evaluate.py` | ✅ `metrics.json` complet |
| Jeu. soir | README, nettoyage | Rapport PDF | ✅ **Rendu final + vérification** |

**Règle d'or** : mercredi soir, la chaîne complète doit tourner sur les 4 cas, même avec des composants simplifiés. Les modèles entraînés remplacent ensuite les versions provisoires.

**Plan B si on prend du retard** (dans cet ordre, on coupe) : reranker → SetFit → vérification en direct de la page client → pages Streamlit (garder la sortie JSON + une démo en ligne de commande).

---

## 15. Règles Git et sécurité

**Workflow** (consignes de l'organisateur) :
1. **Forker** le dépôt officiel.
2. Créer la branche de l'équipe au format `BRANCH_<NomDeLaSquad>`.
3. Chacun travaille sur une branche courte (`feat/vision`, `feat/rag`...) puis fusionne dans la branche de l'équipe.
4. **Pousser souvent** (au moins toutes les 2-3 heures) : l'organisateur évalue directement depuis le dépôt.

**Interdit dans Git** :
- clés d'API, mots de passe, jetons Kaggle → dans `.env` (déjà dans `.gitignore`) ;
- données personnelles réelles ;
- images VehiDE → ajouter `data/vehide/*` (sauf `README.md`) au `.gitignore` ;
- modèles de plus de 100 Mo → `models/` dans `.gitignore`, documenter comment les régénérer ou les télécharger.

Avant chaque push : `git status` et vérifier qu'aucun de ces fichiers n'apparaît.

---

## 16. Livrables finaux

1. **Code complet** dans notre fork, sur la branche de l'équipe.
2. **README** : installation, commandes de lancement, résultats sur les 4 cas synthétiques.
3. **Résultats** : `results/` (décisions des 4 cas, `example-decision.json`, `metrics.json`).
4. **Rapport PDF**, contenant :
   - tableau : nom d'équipe (le même qu'à l'inscription), membres, emails ;
   - description du projet ;
   - architecture et workflow ;
   - datasets utilisés et leurs sources/licences (VehiDE Apache 2.0, données synthétiques fournies, nos données générées) ;
   - modèles, algorithmes et technologies ;
   - modifications apportées au projet de départ ;
   - cas de test et protocole expérimental ;
   - résultats et métriques ;
   - exemples de bonnes prédictions, d'erreurs et de faux positifs ;
   - performance de la détection de fraude ;
   - exactitude des décisions et taux de revue humaine ;
   - temps de traitement, coût estimé, limites ;
   - difficultés rencontrées et améliorations possibles.
5. **Démo** de 5 à 8 minutes :
   1. dossier normal (001) ;
   2. sorties des agents et carnet de preuves ;
   3. décision, citations cliquables, score de fraude ;
   4. dossier suspect (003) ;
   5. cas dégradé en direct (pièce supprimée ou fausse citation rejetée).

---

## 17. Questions probables du jury

| Question | Notre réponse |
| --- | --- |
| Quelle partie est déterministe, laquelle est probabiliste ? | Déterministe : validation, regex, comparaisons, fraude, décision, calculs, vérification des citations. Probabiliste : encoder de description, CNN, CLIP, embeddings du RAG, rédaction par le SLM. |
| Comment empêchez-vous l'arbitre d'utiliser une pièce brute ? | Sa fonction ne reçoit que l'EvidenceStore ; un test supprime les pièces brutes et vérifie que la décision est identique. |
| Comment détectez-vous une citation inventée ? | Le validateur compare chaque ID cité au carnet et au registre des clauses ; une citation inexistante est rejetée puis régénérée, sinon on bascule sur un template. |
| Quels cas vont obligatoirement à un humain ? | Pièce manquante, extraction impossible, image illisible, confiance faible sur une preuve clé, score de fraude élevé ou contradictions. |
| Qu'avez-vous mesuré, et qu'est-ce qui reste non mesuré ? | Voir `metrics.json`. Non mesuré ou limité : photos réelles de dossiers (on n'a que des dessins), gauche/droite avec CLIP, contrats longs avec avenants, descriptions réelles de clients. |
| Pourquoi un RAG pour 5 articles ? | Le système est conçu pour de vrais contrats de centaines d'articles ; on mesure le recall@3, et on peut le tester sur un contrat synthétique plus long. |
| Un score de fraude élevé prouve-t-il une fraude ? | Non. Il déclenche une revue humaine (C-04). Le système n'accuse jamais. |

---

## 18. Points encore ouverts

- [ ] **Date limite exacte** : le premier mail indique « du mercredi 9 à 12h au vendredi 11 à 12h » ; le second « clôture le 11 décembre à minuit ». **On vise jeudi 23h59** et on pose la question à `axahackshield.hackthon@axa.com` (seule adresse autorisée).
- [ ] **Nom exact de la squad** pour la branche `BRANCH_<Nom>` et le rapport.
- [ ] **Orchestration** : LangGraph (si l'un de nous le connaît) ou Python simple.
- [ ] **Matériel** : RAM et GPU de nos PC → `qwen2.5:7b` (16 Go RAM) ou `qwen2.5:3b` (8 Go RAM).
- [ ] **Accès GitHub** : vérifier que nos comptes ont accès au dépôt et au fork.
