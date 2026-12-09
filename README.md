# VeriClaim — traitement explicable et traçable des sinistres automobiles

Prototype réalisé pour le **HackShield Graduate Hackathon 2026 (challenge Data & AI)**.
Il reçoit un dossier de sinistre auto (formulaire, description libre, photos, devis), en extrait des preuves
traçables, détecte les contradictions, calcule un score de risque explicable, retrouve les clauses du contrat et
décide : **couvert**, **non couvert** ou **revue humaine / revue fraude**, en citant chaque preuve utilisée.

> **Principe : les modèles lisent et rédigent ; ce sont des règles qui décident.**
> L'arbitre ne voit que le carnet de preuves (EvidenceStore), jamais les pièces brutes, et toute citation est
> vérifiée automatiquement.

Énoncé d'origine du kit de départ : [CHALLENGE.md](CHALLENGE.md). Document de conception de l'équipe (écrit
avant le développement) : [docs/PLAN_HACKATHON.md](docs/PLAN_HACKATHON.md).

## Pour le jury : évaluer en 10 minutes

Ce parcours suit le [guide de notation](EVALUATOR_GUIDE.md), dans l'ordre.

| Étape du guide | Commande ou fichier | Ce qu'on doit voir |
| --- | --- | --- |
| Installer | `pip install -r requirements.txt` puis `python scripts/download_models.py` | les modèles sont installés dans `models/` |
| Les 4 cas officiels | `python -m vericlaim.run --all` | 001 couvert / automatique (C-01, C-05) ; 002 revue humaine (C-03) ; 003 revue fraude (C-04) ; 004 non couvert (C-02) ; [tableau en section 3](#3-résultats-sur-les-dossiers-synthétiques-fournis) |
| Une décision en détail | `python -m vericlaim.run --claim CLM-SYN-003` | décision, score de risque et ses signaux, preuves citées |
| Cas perturbés | `pytest -q tests/test_pipeline.py -k "missing or outside or unreadable"` | pièce manquante, date hors période, fichier illisible : revue humaine expliquée, aucun plantage |
| Traçabilité | [results/CLM-SYN-003/](results/CLM-SYN-003/) : `decision.json`, `evidence-store.json` | chaque `evidence_id` cité existe dans le carnet ; les clauses citées existent dans le contrat |
| Arbitre aveugle | `pytest -q -k "blind or signature or fake_citation or invalid_citation"` | l'arbitre ne reçoit que le carnet de preuves ; une citation inventée est rejetée |
| Évaluation chiffrée | [results/metrics.json](results/metrics.json), [section 4](#4-évaluation-resultsmetricsjson) | split dev / test séparé, perturbations, erreurs analysées |
| Application | `streamlit run app/Accueil.py` puis [demo/SCENARIOS.md](demo/SCENARIOS.md) | 14 scénarios prêts à charger (mode démonstration) |
| Tous les tests | `pytest -q` | 84 tests réussis (~1 min 30, modèles compris) |

Réponses courtes aux questions de soutenance :

- **Déterministe / probabiliste** : les règles, le score, la décision et le montant sont déterministes ; seules
  les lectures (description, photos, recherche de clauses) sont faites par des modèles ([section 5](#5-architecture)).
- **Arbitre sans pièce brute** : `arbitrate(store, clauses)` ne prend que le carnet de preuves et les clauses
  ([arbiter.py](vericlaim/nodes/arbiter.py)) ; un test vérifie que la décision est identique sans les fichiers.
- **Citation inventée** : `validate_citations` vérifie chaque identifiant avant d'émettre la décision ; sinon la
  décision est refusée et le dossier part en revue humaine.
- **Cas transmis à un humain** : pièce manquante ou illisible, contradiction entre pièces, récit vague, photo
  intacte alors qu'un choc est déclaré, clause absente du contrat ; risque élevé → revue fraude.
- **Erreurs non mesurées** : voir [section 8](#8-limites-connues).

## Plan du dépôt

| Dossier | Contenu |
| --- | --- |
| [vericlaim/](vericlaim/) | la chaîne de traitement : un fichier par étape dans [vericlaim/nodes/](vericlaim/nodes/) |
| [app/](app/) | application Streamlit : espace client, espace gestionnaire, tableau d'évaluation |
| [results/](results/) | sorties des 4 dossiers officiels + démo, métriques (`metrics*.json`), détail de chaque cas évalué (`eval/`, `eval_extended/`) |
| [eval/](eval/) | génération des cas perturbés et scripts d'évaluation |
| [training/](training/) | entraînement de l'encodeur de description et des modèles de vision ([training/vision/](training/vision/README.md)) |
| [tests/](tests/) | 84 tests automatiques |
| [demo/](demo/) | 14 scénarios de test manuel et leurs fichiers |
| [data/](data/) | kit fourni (non modifié), cas générés (`generated/`), contrat étendu fictif (`extended/`) |
| [contracts/](contracts/) | schéma JSON de l'EvidenceStore |
| [scripts/](scripts/) | installation et publication des modèles |
| [docs/](docs/) | document de conception de l'équipe |
| fichiers `*.md` à la racine | documents des organisateurs (énoncé, guide de notation, rendu), sauf ce README |

---

## 1. Installation

Python 3.11 recommandé.

```bash
pip install -r requirements.txt
python scripts/download_models.py      # installe les modèles (une seule fois)
```

Les poids des modèles dépassent la limite de 100 Mo de GitHub : ils sont publiés en **zip dans la Release
[`models-v1`](https://github.com/11Minato11/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge/releases/tag/models-v1)**
du dépôt. Le script lit [models.json](models.json), télécharge chaque zip, vérifie son empreinte SHA-256 et
l'installe dans `models/` :

| Modèle | Fichier | Taille | État |
| --- | --- | ---: | --- |
| Description (MiniLM fine-tuné, 4 têtes) | `minilm-description-encoder.zip` | 221 Mo | disponible |
| Vision (EfficientNet-B0 fine-tuné VehiDE) | `vision-vehide-cnn.zip` | 15 Mo | disponible |
| Vision (CLIP ViT-B/32 pré-entraîné, non modifié, MIT) | `base-clip.zip` | 393 Mo | disponible |
| Vision (couche CLIP « abîmé / intact » pour photos réelles) | `vision-clip-probe.zip` | 2 Ko | disponible |
| Recherche de clauses (MiniLM multilingue pré-entraîné, non modifié, Apache 2.0) | `base-minilm-rag.zip` | 435 Mo | disponible |
| Générateur de texte (optionnel) | `ollama pull gemma3:4b` | 3,3 Go | **à installer soi-même** ([Ollama](https://ollama.com/download)), puis `LLM_MODEL=ollama/gemma3:4b` |

Tous les modèles sont dans la Release : l'installation ne dépend pas de Hugging Face. Si un modèle de base
manque dans `models/base/`, il est pris sur Hugging Face.

**Sans aucun modèle, la chaîne fonctionne quand même** : l'agent concerné répond `unknown` (confiance 0) et les
autres agents décident. Pour réentraîner le modèle de description au lieu de le télécharger :

```bash
python training/build_descriptions.py                       # construit le dataset (1 s)
python training/train_description_encoder.py --model minilm # ~75 s sur GPU (RTX 4060), ~10-15 min sur CPU
```

Publier un nouveau modèle (mainteneurs) : `python scripts/package_models.py <nom>` crée `dist/<fichier>.zip` et
met à jour `models.json`, puis `gh release upload models-v1 dist/<fichier>.zip`.

## 2. Lancer

```bash
python -m vericlaim.run --all              # 4 dossiers officiels + dossier de démonstration
python -m vericlaim.run --claim CLM-SYN-003 # un dossier (affiche la décision complète)
python -m vericlaim.run --file chemin/claim.json

streamlit run app/Accueil.py               # application : client / gestionnaire / évaluation

pytest -q                                  # 84 tests

python eval/generate_cases.py              # 66 dossiers perturbés à réponse connue (dev/test)
python eval/evaluate.py                    # -> results/metrics.json, results/eval_cases.csv
python eval/vision_eval.py                 # -> results/metrics_vision.json (CLIP, dessins dev / test)
python training/vision/prepare_vehide.py   # VehiDE (Kaggle) -> data/vehide/cache
python training/vision/train_vehide_cnn.py # CNN -> models/vision/vehide_cnn, results/metrics_vision_cnn.json
python training/vision/train_clip_probe.py --download  # couche CLIP photos -> results/metrics_vision_clip_probe.json
python eval/extended_eval.py                # contrat étendu : 24 dossiers -> results/metrics_extended.json
```

Sorties par dossier : `results/<claim_id>/evidence-store.json` (conforme à
[contracts/evidence-store.schema.json](contracts/evidence-store.schema.json)), `decision.json`, `trace.json`,
`letter.txt`. Exemple demandé par les organisateurs : [results/example-decision.json](results/example-decision.json).

Variables optionnelles : `LLM_MODEL=ollama/<modèle>` pour faire rédiger l'explication par un SLM local (sinon
template, comportement par défaut) ; `VERICLAIM_RAG_EMBEDDINGS=0` pour un RAG BM25 seul ;
`VERICLAIM_TORCH_THREADS` (4 par défaut).

## 3. Résultats sur les dossiers synthétiques fournis

| Dossier | Ce que le système relève | Décision | Route | Risque | Montant | Citations clés |
| --- | --- | --- | --- | --- | ---: | --- |
| CLM-SYN-001 | 1850 = 1850, devis postérieur, dans la période, collision couverte | `covered` | `automatic` | faible (0,00) | **1550 €** | C-01, C-05 |
| CLM-SYN-002 | devis absent | `undetermined` | `human_review` | inconnu | – | C-03 |
| CLM-SYN-003 | 9800 € réclamés vs 1850 € au devis ; devis antérieur au sinistre ; récit vague | `undetermined` | `fraud_review` | élevé (1,00) | – | C-01, C-04 |
| CLM-SYN-004 | panne mécanique exclue ; police RC seule | `not_covered` | `automatic` | faible* | 0 € | C-02 |

\* Risque = signaux × exposition : des signaux existent (devis réutilisé), mais aucune indemnité n'est due ;
ils restent listés dans la décision.

**4/4 conformes à `expected-results.json`**, toutes les citations existent dans le carnet ou le contrat.

## 4. Évaluation ([results/metrics.json](results/metrics.json))

66 dossiers générés par perturbation (montant gonflé, devis antidaté, hors période, panne, garantie absente,
pièce supprimée, fichier illisible, franchise supérieure au devis, type contradictoire…), répartis **dev 50 % /
test 50 %**. Les poids et seuils se règlent sur dev uniquement.

| Jeu | n | Exactitude décision | Exactitude routage | Taux de revue humaine | Fraude P / R / F1 | Citations invalides | Rappel@3 RAG |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| Officiel | 4 | 100 % | 100 % | 50 % | 1,00 / 1,00 / 1,00 | 0 | 1,00 |
| Dev | 33 | 100 % | 100 % | 55 % | 1,00 / 1,00 / 1,00 | 0 | 1,00 |
| **Test** | 33 | **100 %** | **97,0 %** | 55 % | **0,86 / 1,00 / 0,92** | **0** | 1,00 |

- **Faux positif (test)** : `CLM-GEN-TYPE-05`, une collision déclarée dont le récit décrit une panne. Les signaux
  « type incohérent » et « gravité / montant » font 2 incohérences : le dossier part en revue fraude au lieu de la
  revue humaine. Non corrigé volontairement (ce serait régler le système sur le test).
- **Réglage des poids sur dev** : avec les poids de départ (montant gonflé 0,45, devis antidaté 0,30), un seul
  signal fort ne pouvait pas atteindre le seuil de 0,5 : le score seul ne repérait qu'un dossier suspect sur six en
  dev (F1 0,29), les autres étant rattrapés par la règle « contradiction forte ». Les deux signaux forts ont été
  portés à 0,50 : le score seul atteint désormais F1 = 1,00 sur dev, et le seuil de 0,5 est le meilleur du balayage
  (0,35 à 0,50 équivalents). Le jeu de test n'a pas été utilisé pour ce réglage et ses résultats sont inchangés.
- **Exploitation** : latence moyenne **0,74 s**, p95 **0,97 s** par dossier (CPU ; 42 ms avant la vision : le
  rendu des SVG par Chromium et CLIP sur 10 découpes dominent), démarrage à froid ~48 s (chargement des modèles), aucun agent en échec, **0 € par dossier** (tout est local, aucun appel d'API).
- **Comportement dégradé** (CLM-SYN-001) : sans photo ou sans devis → revue humaine (C-03) ; sans modèle de
  description → décision inchangée (le type déclaré fait foi, seul le contrôle croisé est perdu).
- **Encodeur de description** (validation, 164 ex.) : F1 event_type 0,96, zone 0,99, gravité 0,85, vague 0,99
  ([comparaison MiniLM / XLM-R](results/description_encoder/comparison.md)).
- Les 6 cas `photo_no_damage` sont désormais comptés (vision branchée) : tous routés en revue humaine par R7.

### Vision ([results/metrics_vision.json](results/metrics_vision.json), [results/metrics_vision_cnn.json](results/metrics_vision_cnn.json), [results/metrics_vision_clip_probe.json](results/metrics_vision_clip_probe.json))

| Modèle | Rôle | Jeu de test | Résultat |
| --- | --- | --- | --- |
| CLIP ViT-B/32 zéro-shot | abîmé / intact (alimente R7), vue avant / arrière / côté | 36 dessins jamais vus au réglage (autres couleurs, autres styles de dégât) | exactitude 0,72, précision « abîmé » 1,00, rappel 0,63 |
| CLIP + couche linéaire apprise (photos réelles) | abîmé / intact sur les vraies photos (alimente R7) | 457 photos réelles de validation (split des auteurs, Kaggle car-damage-detection) + 300 photos de test VehiDE | exactitude 0,945 (CLIP zéro-shot sur les mêmes photos : 0,438) ; rappel 0,91 sur VehiDE |
| EfficientNet-B0 fine-tuné | 7 types de dégâts (multi-label) + gravité | 2 322 photos réelles (split officiel VehiDE) | F1 macro 0,76 (vitre brisée 0,91 … perforation 0,65), gravité 70 % (classe majoritaire : 35 %) |

Les prompts, le découpage en 9 tuiles et les seuils de CLIP ont été choisis sur 12 dessins de **dev** ; le CNN a
choisi son époque et ses seuils sur 10 % du train VehiDE. Le texte des SVG (qui donne la réponse) est retiré avant
le rendu. 11 minutes d'entraînement sur une RTX 4060.

Sur les **vraies photos**, CLIP reste figé : une régression logistique apprend « abîmé / intact » sur ses
embeddings d'image (1 830 photos d'entraînement, C choisi par validation croisée 5 plis sur le train seul).
`python training/vision/train_clip_probe.py --download` (~2 min). Sur les dessins, les prompts zéro-shot sont gardés.

### Contrat étendu : simulation réaliste ([results/metrics_extended.json](results/metrics_extended.json))

Pour simuler un vrai contrat auto, l'équipe a écrit un **contrat fictif de 24 clauses** et **8 polices**
réalistes ([data/extended/](data/extended/README.md)) : formules tiers / tiers+ / tous risques, franchise **par
garantie**, plafonds, vétusté selon l'âge du véhicule, option valeur à neuf, dépôt de plainte obligatoire pour un
vol ou un vandalisme, délai de déclaration (5 jours ouvrés, 2 pour un vol). Le contrat fourni n'est pas modifié :
les dossiers officiels restent jugés avec lui, avec des résultats identiques.

| n | Exactitude décision | Exactitude routage | Montant exact | Clauses attendues citées | Citations invalides | Rappel@6 recherche |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 24 | 100 % | 100 % | 100 % | 100 % | 0 | 1,00 |

Exemple (`CLM-EXT-X03`, vieux véhicule) : `min(devis 2900, réclamé 2900) = 2900 ; plafond 2500 (I-02) ;
vétusté 30 % −750 (I-03) ; franchise −300 (I-01) = 1450 EUR`. Ces 24 dossiers ont été écrits en même temps que
les règles : ils vérifient que chaque clause est appliquée comme prévu, pas une performance en conditions réelles.

## 5. Architecture

```
Dossier ─► Validation ─► ┌ Agent formulaire (lecture directe) ─────┐
                         ├ Agent description (MiniLM, 4 têtes) ───┤
                         ├ Agent devis (regex + dictionnaire) ────┤─► EvidenceStore ─► Cohérence R1-R7 ─► Score de risque
                         └ Agent vision (CLIP + couche photo + CNN)┘                         │
                                                                                     RAG contrat (BM25 + embeddings)
                                                                                            │
                               Lettre (template / SLM) ◄─ Validateur de citations ◄─ Arbitre aveugle (Q1→Q5)
```

Agent vision, selon le type d'image :

```
Image ─► chargement (+ netteté) ─┬─ dessin SVG (texte retiré) ─► CLIP zéro-shot : abîmé / intact (9 tuiles) + vue
                                 │                                (le CNN n'est pas lancé : hors domaine)
                                 └─ photo réelle (jpg / png) ──► CLIP + couche apprise : abîmé / intact
                                                                └► si abîmé : CNN VehiDE : 7 types + gravité
                                    abîmé / intact ─► R7 · vue ─► R5 (dessins seulement) · types, gravité ─► gestionnaire
```

| Composant | Fichier | Technique | IA |
| --- | --- | --- | --- |
| Validation | [vericlaim/nodes/validate.py](vericlaim/nodes/validate.py) | Pydantic, contrôle des fichiers | non |
| Formulaire + police | [form_agent.py](vericlaim/nodes/form_agent.py) | lecture par clé | non |
| Description | [description_agent.py](vericlaim/nodes/description_agent.py) | MiniLM multilingue fine-tuné, 4 têtes, seuil 0,6 → `unknown` | oui |
| Devis | [doc_agent.py](vericlaim/nodes/doc_agent.py) | regex, `pdfplumber` | non |
| Vision | [vision_agent.py](vericlaim/nodes/vision_agent.py), [vision_models.py](vericlaim/vision_models.py) | dessins : CLIP zéro-shot (abîmé / intact, vue) ; photos réelles : CLIP + couche linéaire apprise (abîmé / intact) puis EfficientNet-B0 fine-tuné sur VehiDE (7 types, gravité) ; SVG rendus sans leur texte | oui |
| Cohérence | [consistency.py](vericlaim/nodes/consistency.py) | règles R1–R7 | non |
| Risque | [fraud.py](vericlaim/nodes/fraud.py) | signaux pondérés explicables | non |
| Recherche de clauses | [contract_rag.py](vericlaim/nodes/contract_rag.py) | BM25 + MiniLM ; requête construite à partir des preuves | oui (pré-entraîné) |
| Arbitre | [arbiter.py](vericlaim/nodes/arbiter.py) | `arbitrate(store, clauses)`, questions Q1→Q5 ; applique les **règles** des clauses par rôle, sans aucun numéro de clause en dur | non |
| Lettre | [letter.py](vericlaim/nodes/letter.py) | template ; SLM local optionnel validé | optionnel |
| Orchestration | [graph.py](vericlaim/graph.py) | graphe fixe, agents en parallèle, trace par nœud | non |
| Application | [app/](app/) | Streamlit : client (vérification en direct), gestionnaire, évaluation | non |

**Clauses = texte + règle.** Chaque clause porte une règle lisible par la machine : un rôle (`coverage`,
`exclusion`, `period`, `evidence`, `complaint_required`, `late_declaration`, `fraud_review`, `deductible`,
`ceiling`, `depreciation`), ses paramètres et la phrase « si … alors … ». L'arbitre demande au contrat « quelle
clause joue ce rôle ? » : le même code applique le contrat officiel (C-01 à C-05) et le contrat étendu. Chaque
condition vérifiée est enregistrée dans `decision.clause_checks` (clause, condition, résultat, preuves, et si la
recherche de clauses l'avait aussi retrouvée) et affichée dans l'onglet **Contrat appliqué** de l'espace gestionnaire.

**Déterministe** : validation, regex, comparaisons, score, décision, montant, vérification des citations.
**Probabiliste** : encodeur de description, embeddings du RAG, vision (CLIP, couche photo, CNN VehiDE), SLM optionnel.

## 6. Données

| Données | Source | Usage |
| --- | --- | --- |
| `data/synthetic-dataset/`, `data/sample-claim/` | kit fourni (synthétique) | dossiers, polices, contrat, corrigés |
| `training/descriptions/*.psv` | rédigées par l'équipe (664 phrases FR/EN, étiquettes fixées) + 141 copies sans accents | fine-tuning de l'encodeur |
| `data/generated/cases/` | `eval/generate_cases.py` (perturbations à réponse connue) | évaluation dev / test |
| `data/extended/` | rédigé par l'équipe (fictif) : 24 clauses, 8 polices | simulation d'un contrat réaliste |
| `demo/` | rédigé par l'équipe : 14 scénarios et leurs fichiers, kit de test local : `python demo/make_test_kit.py <dossier>` | test manuel de l'application ([demo/SCENARIOS.md](demo/SCENARIOS.md)) |
| VehiDE (Kaggle, Apache 2.0) | téléchargement local, **jamais poussé** | fine-tuning du CNN : 10 447 train / 1 160 dev / 2 322 test |
| Kaggle `anujms/car-damage-detection` (licence non renseignée) | téléchargement local, **jamais poussé** | couche « abîmé / intact » de CLIP : 1 830 train / 457 validation |
| `data/generated/vision/` | `eval/vision_eval.py` : dessins dérivés des 3 illustrations officielles | évaluation de CLIP (12 dev, 36 test) |

Aucune donnée personnelle réelle. Les descriptions officielles ne sont jamais utilisées pour l'entraînement
(vérification automatique anti-fuite dans `build_descriptions.py`).

## 7. Modifications apportées au kit de départ

Ajouts : `vericlaim/` (pipeline), `app/`, `training/`, `eval/`, `tests/`, `results/`, `demo/`, `data/extended/`, `requirements.txt`,
`docs/PLAN_HACKATHON.md`. `README.md` d'origine renommé en `CHALLENGE.md`. `.gitignore` complété (`models/`, images
VehiDE, saisies du portail). Données fournies non modifiées.

## 8. Limites connues

- Vision : CLIP ne trouve que 63 % des dégâts sur les dessins de test (aucune fausse alerte) et rate surtout les
  dégâts orange ou à l'arrière ; un dégât rouge à l'avant lui fait croire à une vue arrière (feux) ; la vue n'est
  retenue qu'au-delà de 0,6, donc rarement. Le CNN VehiDE (photos réelles) n'est pas appliqué aux illustrations SVG
  (hors domaine) : sur les dessins, il répondait au hasard. Aucune photo de voiture intacte dans VehiDE.
  Sur photo réelle, CLIP zéro-shot se trompait une fois sur deux (0,44) : une couche apprise le remplace
  (0,945, 25 erreurs sur 457). La vue (avant / arrière / côté) n'est pas apprise sur photo faute de données
  étiquetées : sur photo réelle elle n'est pas utilisée par R5. Le jeu Kaggle n'indique pas de licence : il sert
  seulement à l'entraînement local et n'est pas redistribué.
- Les données d'entraînement et de validation de l'encodeur ont le même auteur : les scores de validation sont
  optimistes ; un test écrit indépendamment reste à faire. Gravité = tête la plus faible (F1 0,85).
- Contrat synthétique de 5 clauses : le vol, le bris de glace et le vandalisme n'y sont pas décrits, ces dossiers
  partent en revue humaine.
- Les cas d'évaluation sont générés par nos soins : ils mesurent le respect des règles, pas la performance sur de
  vrais dossiers clients.
