# Contrat et polices étendus (simulation réaliste)

Données **entièrement fictives**, écrites par l'équipe pour simuler un contrat auto plus proche de la réalité.
Elles ne reproduisent les conditions d'aucun assureur réel. Les délais de déclaration (5 jours ouvrés, 2 pour un
vol) s'inspirent du Code des assurances, texte public. Le contrat fourni par les organisateurs
(`data/synthetic-dataset/contracts/auto-policy-synthetic.md`) n'est **pas modifié** : les 4 dossiers officiels
restent jugés avec lui.

| Fichier | Contenu |
| --- | --- |
| `contract-extended.json` | 24 clauses (garanties, exclusions, obligations, indemnisation, fraude, vie du contrat). Chaque clause a son **texte** et, pour 14 d'entre elles, sa **règle** : un rôle (`coverage`, `exclusion`, `period`, `evidence`, `complaint_required`, `late_declaration`, `fraud_review`, `deductible`, `ceiling`, `depreciation`), des paramètres et la phrase « si … alors … ». |
| `contract-extended.md` | Version lisible, générée depuis le JSON (`render_markdown` dans `vericlaim/nodes/contract_rag.py`). |
| `policies-extended.json` | 8 polices : formules tiers / tiers+ / tous risques, franchise **par garantie**, plafonds, véhicule (valeur, mise en circulation), options (valeur à neuf…). |

Les 10 clauses sans règle (incendie, conduite sans permis, alcool, résiliation…) demandent des informations que
le dossier ne contient pas : elles restent consultables par la recherche de clauses et par le gestionnaire, mais
ne sont jamais appliquées automatiquement.

Évaluation : `python eval/extended_eval.py` (24 dossiers à réponse connue) → `results/metrics_extended.json`.
