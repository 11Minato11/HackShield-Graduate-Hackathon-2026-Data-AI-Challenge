# Checklist de rendu

## A remettre

- [x] depot lisible avec instructions d'installation ;
  → [README.md](README.md) : installation (section 1), parcours jury en 10 minutes, plan du dépôt.
- [x] prototype executable sur au moins un dossier complet ;
  → `python -m vericlaim.run --all` : les 4 dossiers officiels + 1 dossier de démonstration ; application `streamlit run app/Accueil.py`.
- [x] schema ou contrat de l'EvidenceStore ;
  → [contracts/evidence-store.schema.json](contracts/evidence-store.schema.json), schéma Pydantic dans [vericlaim/schemas.py](vericlaim/schemas.py) ; chaque carnet produit est validé (test `test_evidence_store_matches_schema`).
- [x] au moins une decision avec citations verifiables ;
  → [results/example-decision.json](results/example-decision.json) ; carnets dans `results/<dossier>/evidence-store.json` ; validateur `validate_citations` dans [vericlaim/nodes/arbiter.py](vericlaim/nodes/arbiter.py).
- [x] score de fraude et explication des signaux ;
  → [vericlaim/nodes/fraud.py](vericlaim/nodes/fraud.py) ; exemple [results/CLM-SYN-003/decision.json](results/CLM-SYN-003/decision.json) (score 1,00, signaux pondérés et expliqués).
- [x] cas d'erreur ou de revue humaine ;
  → CLM-SYN-002 (devis absent → revue humaine, C-03) ; tests pièce manquante, hors période, fichier illisible dans [tests/test_pipeline.py](tests/test_pipeline.py).
- [x] evaluation avec protocole et chiffres ;
  → [results/metrics.json](results/metrics.json) ; protocole dev / test et analyse des erreurs dans le README (section 4).
- [x] limites, cout, latence et risques ;
  → README section 4 (latence 0,74 s, p95 0,97 s, 0 € par dossier) et section 8 (limites) ; rapport section 8.
- [x] presentation de 5 a 8 minutes ;
  → [docs/presentation/VeriClaim_Presentation.pdf](docs/presentation/VeriClaim_Presentation.pdf) (11 diapositives, environ 7 minutes, démo comprise) ; rapport écrit : [docs/rapport/VeriClaim_Rapport.pdf](docs/rapport/VeriClaim_Rapport.pdf).
- [x] aucune donnee personnelle ni secret dans le depot.
  → données synthétiques ou fictives ; seuls les e-mails des membres figurent dans le rapport, comme l'exigent les organisateurs ; aucune clé, aucun fichier `.env`, aucune image VehiDE ou Kaggle dans le dépôt ni dans son historique (vérifié).

## Format de demonstration

1. Presenter le dossier entrant.
2. Montrer les sorties des specialistes.
3. Montrer l'EvidenceStore et les identifiants de preuves.
4. Afficher la decision, les citations et le score de fraude.
5. Executer un cas degrade et expliquer le comportement attendu.

## Questions de soutenance

- Quelle partie est deterministe et quelle partie est probabiliste ?
- Comment empechez-vous l'arbitre d'utiliser une piece brute ?
- Comment detectez-vous une citation inventee ?
- Quels cas doivent obligatoirement etre transmis a un humain ?
- Qu'avez-vous mesure, et quelles erreurs restent non mesurees ?