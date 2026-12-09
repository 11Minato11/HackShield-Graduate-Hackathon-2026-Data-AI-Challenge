# Vision : entraînement et évaluation

L'agent vision ([vericlaim/nodes/vision_agent.py](../../vericlaim/nodes/vision_agent.py)) utilise trois modèles,
définis dans [vericlaim/vision_models.py](../../vericlaim/vision_models.py). Le modèle utilisé dépend du type d'image :

| Image | Modèle | Ce qu'il dit | Utilisé par |
| --- | --- | --- | --- |
| Dessin SVG (dossiers du kit) | CLIP ViT-B/32 zéro-shot, sans entraînement | abîmé / intact (max sur 9 tuiles) + vue avant / arrière / côté | R7, R5 |
| Photo réelle (jpg, png) | CLIP + couche linéaire apprise | abîmé / intact | R7 |
| Photo réelle jugée abîmée | EfficientNet-B0 fine-tuné sur VehiDE | 7 types de dégâts + gravité | espace gestionnaire |

Le CNN n'est pas lancé sur les dessins : il a été entraîné sur des photos et répond au hasard sur un SVG.
Le texte des SVG est retiré avant le rendu, car il donne la réponse (« aucun dommage notable »).

## Résultats

| Modèle | Jeu de test | Résultat | Fichier |
| --- | --- | --- | --- |
| CLIP zéro-shot | 36 dessins jamais vus au réglage | exactitude 0,72, précision « abîmé » 1,00, rappel 0,63 | [metrics_vision.json](../../results/metrics_vision.json) |
| CLIP + couche apprise | 457 photos réelles de validation | exactitude 0,945 (CLIP zéro-shot : 0,438) ; rappel 0,91 sur 300 photos VehiDE | [metrics_vision_clip_probe.json](../../results/metrics_vision_clip_probe.json) |
| CNN VehiDE | 2 322 photos de test VehiDE | F1 macro 0,76 sur 7 types ; gravité 70 % (classe majoritaire : 35 %) | [metrics_vision_cnn.json](../../results/metrics_vision_cnn.json) |

## Reproduire

Les modèles entraînés s'installent avec `python scripts/download_models.py`. Pour les refaire :

```bash
python eval/vision_eval.py                              # CLIP sur les dessins (dev 12 / test 36)
python training/vision/prepare_vehide.py                # VehiDE (dans data/vehide/raw, voir data/vehide/README.md)
python training/vision/train_vehide_cnn.py              # CNN, ~11 min sur RTX 4060
python training/vision/train_clip_probe.py --download   # couche CLIP pour photos, ~2 min
```

Les téléchargements Kaggle demandent un compte Kaggle configuré en local ; le jeton n'est jamais ajouté au dépôt.

| Script | Données | Protocole |
| --- | --- | --- |
| [prepare_vehide.py](prepare_vehide.py) | VehiDE (Apache 2.0) | test = split officiel ; 10 % du train → dev ; gravité = part de l'image couverte par le dégât (terciles du train) ; 16 images corrompues écartées |
| [train_vehide_cnn.py](train_vehide_cnn.py) | idem | 12 époques ; époque et seuils par classe choisis sur dev ; test lu une seule fois |
| [train_clip_probe.py](train_clip_probe.py) | Kaggle `anujms/car-damage-detection` (licence non renseignée) | CLIP figé, régression logistique ; régularisation choisie par validation croisée sur le train ; résultat sur le split de validation des auteurs |
| [eval/vision_eval.py](../../eval/vision_eval.py) | dessins dérivés des 3 illustrations officielles | prompts et seuils choisis sur dev, mesurés sur test (autres couleurs et styles) |

Les images ne sont **jamais poussées** (`data/vehide/*` et `data/cardamage/` sont dans `.gitignore`). Les poids
ne sont pas dans Git non plus : ils sont publiés en zip dans la Release `models-v1`.

## Limites

- Sur les photos réelles, la vue n'est pas apprise faute de photos étiquetées : R5 ne lit que les dessins.
- CLIP ne distingue pas gauche et droite sur un profil (effet miroir) : un « côté » est compatible avec les deux.
- VehiDE ne contient que des voitures abîmées : le CNN décrit un dégât, il ne décide pas abîmé / intact.
