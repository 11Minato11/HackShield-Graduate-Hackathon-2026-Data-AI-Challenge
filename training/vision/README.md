# Vision - état

**Fait** :
- CLIP zéro-shot (`openai/clip-vit-base-patch32`) : abîmé / intact (max sur 9 tuiles) et vue avant / arrière / côté,
  dans [vericlaim/vision_models.py](../../vericlaim/vision_models.py) ; évalué par [eval/vision_eval.py](../../eval/vision_eval.py).
- CNN EfficientNet-B0 fine-tuné sur VehiDE : [prepare_vehide.py](prepare_vehide.py) puis
  [train_vehide_cnn.py](train_vehide_cnn.py) (11 min sur RTX 4060). Test VehiDE : F1 macro 0,76, gravité 70 %.
- CLIP sur photos réelles : couche linéaire « abîmé / intact » sur les embeddings CLIP,
  [train_clip_probe.py](train_clip_probe.py) (Kaggle car-damage-detection, 1 830 train / 457 validation) :
  exactitude 0,945 contre 0,438 en zéro-shot ; rappel 0,91 sur 300 photos de test VehiDE.
- Rendu des SVG sans cairosvg : Chromium headless (Playwright), texte retiré, JavaScript et réseau bloqués.

**Reste** : photos réelles étiquetées avant / arrière / côté pour apprendre la vue sur photo ; publier `vision-vehide-cnn.zip` dans la Release (étapes en bas de page).

---

Plan d'origine (conservé pour mémoire) :


Le reste de la chaîne est terminé et testé. Tant que la vision n'est pas branchée, chaque photo produit une preuve
`ev-image-<fichier>-damage` avec `status: model_unavailable` et une confiance 0 : la chaîne tourne, mais les règles
R5 (zone) et R7 (photo intacte) ne peuvent pas utiliser les images.

## Ce qu'il reste à faire

| # | Tâche | Où | Référence du plan |
| --- | --- | --- | --- |
| 1 | Préparer VehiDE (annotations VIA → types de dégâts multi-label + gravité par aire des polygones) | `training/vision/` (notebook Kaggle) | 10.3, étapes 1 à 3 |
| 2 | Ajouter des photos de voitures intactes (classe « aucun dégât ») | idem | 10.3, étape 4 |
| 3 | Fine-tuner un CNN `timm` (ResNet50 / EfficientNet), F1 par classe sur la validation VehiDE | idem → poids dans `models/vision/vehide_cnn/` | 5.1, 10.3 étape 5 |
| 4 | Implémenter `load_damage_model()` | `vericlaim/vision_models.py` | 7.5 |
| 5 | CLIP zero-shot (zone + intacte/abîmée), étiqueter ~50 photos à la main et mesurer l'accuracy | `vericlaim/vision_models.py` → `load_zone_model()` | 7.5, 10.3 étape 6 |
| 6 | Rendu des SVG : `pip install cairosvg` (sous Windows, nécessite la DLL Cairo, par exemple via GTK3 runtime) | — | 7.5 étape 1 |

## Contrat d'interface (ne pas changer)

Dans [vericlaim/vision_models.py](../../vericlaim/vision_models.py) :

```python
load_damage_model() -> DamageModel | None   # .predict(rgb) -> DamagePrediction(damage_types, severity, confidence, probs)
load_zone_model()   -> ZoneModel | None     # .predict(rgb) -> ZonePrediction(zone, damaged, confidence, probs)
```

- `rgb` : tableau numpy `(H, W, 3)` `uint8`, déjà chargé (et converti depuis SVG) par l'agent vision.
- `severity` ∈ `none | minor | moderate | major` ; `zone` ∈ `front | rear | left | right | roof | unknown`.
- Renvoyer `zone="unknown"` si la probabilité max est < 0,6 : une valeur inconnue ne crée jamais d'incohérence.
- Chargement sur CPU par défaut ; l'agent met les modèles en cache (une seule fois par processus).
- Ne **jamais** lire la balise `<desc>` des SVG (elle contient la réponse).

## Vérifier après branchement

```bash
python -m vericlaim.run --all          # 001 doit rester covered / automatic
python eval/evaluate.py                # les 6 cas "photo_no_damage" entrent dans les métriques
pytest -q
```

Attendu : `vision_model_plugged: true` dans `results/metrics.json`, et les cas `photo_no_damage` routés en
`human_review` (règle R7). Ajouter dans le rapport : F1 par classe du CNN, accuracy de CLIP sur les 50 photos
étiquetées, et la limite « gauche/droite » de CLIP (effet miroir) ainsi que le *domain shift* photo réelle → dessin SVG.

## Publier le modèle (les poids ne vont pas dans Git)

1. Mettre les poids et ce qu'il faut pour les charger dans `models/vision/vehide_cnn/`.
2. `python scripts/package_models.py vision-vehide-cnn` → crée `dist/vision-vehide-cnn.zip` et passe l'entrée
   `vision-vehide-cnn` de [models.json](../../models.json) à `available` (avec son empreinte SHA-256).
3. `gh release upload models-v1 dist/vision-vehide-cnn.zip` (ou glisser le zip dans la Release `models-v1` sur GitHub).
4. Commiter `models.json` : `python scripts/download_models.py` installera alors la vision chez tout le monde.

CLIP n'a pas besoin d'être zippé : il se télécharge depuis Hugging Face. Ajouter
`"openai/clip-vit-base-patch32"` à la liste `huggingface` de `models.json`.

**Ne jamais pousser les images VehiDE ni les poids** (`data/vehide/*` et `models/` sont dans `.gitignore`).
