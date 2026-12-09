# Kit de test de l'application

Ce guide permet de tester l'application a la main, scenario par scenario.
Les fichiers a deposer sont dans [`demo/files/`](files/). Tous les documents sont synthetiques.

## Lancer l'application

```bash
python -m streamlit run app/Accueil.py --server.address localhost
```

Ouvrir http://localhost:8501, puis **Espace client** dans le menu.

## Le plus rapide : le mode démonstration

Dans l'**Espace client**, la barre latérale contient un **Mode démonstration** :
choisir un scénario puis cliquer sur **Charger le scénario**. Le formulaire est rempli
et les fichiers de `demo/files/` sont joints automatiquement. Il reste à lire les messages
de vérification et à cliquer sur **Envoyer ma déclaration**.

Le client voit un message simple (pris en charge, non couvert, transmis à un gestionnaire).
Il ne voit jamais de score de fraude : un dossier en revue fraude lui est présenté comme
« examen complémentaire ». La décision détaillée (route, risque, preuves) est dans l'**Espace gestionnaire**.

## Deroulement manuel d'un scenario

1. Cliquer sur **Nouvelle déclaration** (ou F5) pour repartir d'un formulaire vide.
2. Remplir le contrat, la date, le type et le montant.
3. Copier la description du scenario.
4. Deposer les photos et le devis indiques.
5. Verifier les messages de la colonne **Verification en direct**.
6. Cliquer sur **Envoyer ma déclaration**. Le message client doit correspondre au résultat attendu ;
   la route exacte (Automatique, Revue humaine, Revue fraude) se lit dans l'Espace gestionnaire.
7. Le dossier apparait aussi dans **Espace gestionnaire**, avec les preuves citees et la trace.

> Vision : CLIP dit si la photo montre un dégât (« dégât détecté » / « aucun dégât visible ») ; sur une vraie
> photo (jpg, png), il est complété par une couche apprise sur des photos réelles. Une photo sans dégât alors
> qu'un choc est déclaré envoie le dossier en revue humaine (R7, scénario S14). Le CNN VehiDE (types de dégâts,
> gravité) ne s'applique qu'aux vraies photos, pas aux illustrations SVG.

## Resume

| # | Scenario | Decision attendue | Route attendue | Montant |
|---|---|---|---|---|
| S01 | Dossier propre | Couvert | Automatique | 1550 EUR |
| S02 | Montant gonfle | Indetermine | Revue fraude | - |
| S03 | Devis anterieur au sinistre | Indetermine | Revue fraude | - |
| S04 | Devis manquant | Indetermine | Revue humaine | - |
| S05 | Photo corrompue | Indetermine | Revue humaine | - |
| S06 | Panne mecanique (exclusion) | Non couvert | Automatique | 0 EUR |
| S07 | Type contradictoire | Indetermine | Revue humaine | - |
| S08 | Hors periode du contrat | Non couvert | Automatique | 0 EUR |
| S09 | Recit vague | Indetermine | Revue humaine | - |
| S10 | Montant sous la franchise | Couvert | Automatique | 0 EUR |
| S11 | Contrat étendu : vétusté et franchise | Couvert | Automatique | 1365 EUR |
| S12 | Contrat étendu : vol sans plainte | Indetermine | Revue humaine | - |
| S13 | Contrat étendu : vol avec plainte | Couvert | Automatique | 1100 EUR |
| S14 | Photo sans dégât (vision) | Indetermine | Revue humaine | - |

## S01 - Dossier propre

- **Contrat** : POL-SYN-AUTO-001
- **Date** : 2026-11-17
- **Type** : Collision
- **Montant reclame** : 1850 EUR
- **Photos** : `photo-cote-gauche.svg`
- **Devis** : `devis-propre.txt`

Description :

> En me garant sur le parking, j'ai heurte un poteau avec le cote gauche de la voiture. La portiere avant gauche et l'aile sont enfoncees.

Messages attendus pendant la saisie :

- Date comprise dans la période
- Compris : collision, zone côté gauche
- Devis lu : 1850 €

Resultat attendu : **Couvert**, route **Automatique**, montant 1550 EUR.

Pourquoi : Tout concorde : montant, date, zone, contrat. Montant verse = 1850 - franchise 300.

## S02 - Montant gonfle

- **Contrat** : POL-SYN-AUTO-001
- **Date** : 2026-11-17
- **Type** : Collision
- **Montant reclame** : 7400 EUR
- **Photos** : `photo-cote-gauche.svg`
- **Devis** : `devis-propre.txt`

Description :

> En me garant sur le parking, j'ai heurte un poteau avec le cote gauche de la voiture. La portiere avant gauche et l'aile sont enfoncees.

Messages attendus pendant la saisie :

- Le montant réclamé (7400 €) diffère du devis (1850 €)

Resultat attendu : **Indetermine**, route **Revue fraude**.

Pourquoi : R1 : le montant reclame differe de plus de 10 % du devis. Signal fort, score 0.5.

## S03 - Devis anterieur au sinistre

- **Contrat** : POL-SYN-AUTO-001
- **Date** : 2026-11-17
- **Type** : Collision
- **Montant reclame** : 1850 EUR
- **Photos** : `photo-cote-gauche.svg`
- **Devis** : `devis-antidate.txt`

Description :

> En me garant sur le parking, j'ai heurte un poteau avec le cote gauche de la voiture. La portiere avant gauche et l'aile sont enfoncees.

Messages attendus pendant la saisie :

- Devis lu : 1850 €, daté du 2026-11-10

Resultat attendu : **Indetermine**, route **Revue fraude**.

Pourquoi : R2 : le devis est date avant le sinistre. Signal fort, score 0.5.

## S04 - Devis manquant

- **Contrat** : POL-SYN-AUTO-001
- **Date** : 2026-11-17
- **Type** : Collision
- **Montant reclame** : 1850 EUR
- **Photos** : `photo-cote-gauche.svg`
- **Devis** : aucun

Description :

> En me garant sur le parking, j'ai heurte un poteau avec le cote gauche de la voiture. La portiere avant gauche et l'aile sont enfoncees.

Messages attendus pendant la saisie :

- Ajoutez le devis du garagiste

Resultat attendu : **Indetermine**, route **Revue humaine**, clause C-03 citee.

Pourquoi : Le devis est obligatoire : dossier incomplet, clause C-03.

## S05 - Photo corrompue

- **Contrat** : POL-SYN-AUTO-001
- **Date** : 2026-11-17
- **Type** : Collision
- **Montant reclame** : 1850 EUR
- **Photos** : `photo-corrompue.png`
- **Devis** : `devis-propre.txt`

Description :

> En me garant sur le parking, j'ai heurte un poteau avec le cote gauche de la voiture. La portiere avant gauche et l'aile sont enfoncees.

Messages attendus pendant la saisie :

- photo-corrompue.png : fichier illisible
- Ajoutez au moins une photo des dégâts

Resultat attendu : **Indetermine**, route **Revue humaine**, clause C-03 citee.

Pourquoi : La photo est illisible : elle est ecartee, et il manque une photo pour une collision.

## S06 - Panne mecanique (exclusion)

- **Contrat** : POL-SYN-AUTO-001
- **Date** : 2026-11-19
- **Type** : Panne mecanique
- **Montant reclame** : 3100 EUR
- **Photos** : aucune
- **Devis** : `devis-panne.txt`

Description :

> Sur l'autoroute le moteur a fait un bruit metallique puis la voiture a perdu toute puissance. Le garagiste dit que la boite de vitesses est cassee.

Messages attendus pendant la saisie :

- Compris : panne mécanique

Resultat attendu : **Non couvert**, route **Automatique**, montant 0 EUR, clause C-02 citee.

Pourquoi : Les pannes mecaniques sont exclues (clause C-02). Le risque fraude reste faible.

## S07 - Type contradictoire

- **Contrat** : POL-SYN-AUTO-001
- **Date** : 2026-11-19
- **Type** : Collision
- **Montant reclame** : 3100 EUR
- **Photos** : `photo-cote-gauche.svg`
- **Devis** : `devis-panne.txt`

Description :

> Sur l'autoroute le moteur a fait un bruit metallique puis la voiture a perdu toute puissance. Le garagiste dit que la boite de vitesses est cassee.

Messages attendus pendant la saisie :

- Votre récit évoque plutôt : panne mécanique

Resultat attendu : **Indetermine**, route **Revue humaine**.

Pourquoi : Le recit (panne) contredit le type declare (collision). Ce n'est pas une preuve de fraude : un humain tranche.

## S08 - Hors periode du contrat

- **Contrat** : POL-SYN-AUTO-003
- **Date** : 2026-03-10
- **Type** : Collision
- **Montant reclame** : 1850 EUR
- **Photos** : `photo-cote-gauche.svg`
- **Devis** : `devis-propre.txt`

Description :

> En me garant sur le parking, j'ai heurte un poteau avec le cote gauche de la voiture. La portiere avant gauche et l'aile sont enfoncees.

Messages attendus pendant la saisie :

- Date hors de la période de votre contrat

Resultat attendu : **Non couvert**, route **Automatique**, montant 0 EUR.

Pourquoi : Le contrat POL-SYN-AUTO-003 ne commence que le 2026-06-01.

## S09 - Recit vague

- **Contrat** : POL-SYN-AUTO-001
- **Date** : 2026-11-17
- **Type** : Collision
- **Montant reclame** : 1850 EUR
- **Photos** : `photo-cote-gauche.svg`
- **Devis** : `devis-propre.txt`

Description :

> Je ne sais pas trop, je crois que quelqu'un a peut-etre touche la voiture pendant la nuit, je n'ai rien vu.

Messages attendus pendant la saisie :

- Votre récit semble incertain
- Précisez la zone touchée

Resultat attendu : **Indetermine**, route **Revue humaine**.

Pourquoi : Recit incertain sans zone : le modele s'abstient, un humain verifie.

## S10 - Montant sous la franchise

- **Contrat** : POL-SYN-AUTO-002
- **Date** : 2026-11-17
- **Type** : Collision
- **Montant reclame** : 240 EUR
- **Photos** : `photo-arriere-rayure.svg`
- **Devis** : `devis-petit-montant.txt`

Description :

> En reculant dans le garage, j'ai touche le mur avec le pare-chocs arriere. Petite rayure.

Messages attendus pendant la saisie :

- Devis lu : 240 €
- Précisez la zone touchée

Resultat attendu : **Couvert**, route **Automatique**, montant 0 EUR.

Pourquoi : Couvert, mais le devis (240) est sous la franchise (500) : rien a verser.

## Contrat étendu (S11 à S13)

Ces scénarios utilisent les polices **POL-EXT-*** et le contrat étendu de 24 clauses
([data/extended/contract-extended.md](../data/extended/contract-extended.md)). Après l'envoi, ouvrir le dossier
dans l'**Espace gestionnaire**, onglet **Contrat appliqué** : chaque condition vérifiée y apparaît avec sa clause,
son résultat et ses preuves.

## S11 - Contrat étendu : vétusté et franchise

- **Contrat** : POL-EXT-TR-01 (tous risques, véhicule de 2022)
- **Date** : 2026-11-17 · **Type** : Collision · **Montant réclamé** : 1850 EUR
- **Photos** : `photo-cote-gauche.svg` · **Devis** : `devis-propre.txt`
- Description : la même que S01.

Résultat attendu : **Couvert**, route **Automatique**, montant **1365 EUR**.

Pourquoi : véhicule de 4,7 ans, donc vétusté de 10 % (clause I-03) : 1850 − 185 = 1665, moins la franchise
collision de 300 EUR (I-01) = 1365 EUR.

## S12 - Contrat étendu : vol sans plainte

- **Contrat** : POL-EXT-TR-01 · **Date** : 2026-11-17 · **Type** : Vol · **Montant réclamé** : 1600 EUR
- **Photos** : aucune · **Devis** : `devis-vol.txt` · **Plainte** : case **non cochée**

Description :

> Pendant la nuit, des voleurs ont force la serrure de la portiere avant gauche et ont vole l'autoradio.

Résultat attendu : **Indéterminé**, route **Revue humaine**, clause O-02 citée.

Pourquoi : la clause O-02 exige un dépôt de plainte en cas de vol. Sans plainte, c'est une pièce manquante, pas un refus.

## S13 - Contrat étendu : vol avec plainte

Comme S12, mais avec la case **« J'ai déposé plainte »** cochée.

Résultat attendu : **Couvert**, route **Automatique**, montant **1100 EUR**.

Pourquoi : garantie vol souscrite (G-02), pas de vétusté pour un vol (I-03 ne vise que collision, vandalisme et
climat), franchise vol de 500 EUR (I-01) : 1600 − 500 = 1100 EUR.

## Tests automatiques

Les memes scenarios sont verifies automatiquement, sans navigateur :

```bash
python -m pytest -q tests/test_demo_scenarios.py tests/test_app.py
```

- `tests/test_demo_scenarios.py` fait passer chaque scenario de `demo/scenarios.json` dans la chaine et verifie decision, route, montant et clause.
- `tests/test_app.py` charge les 4 pages, clique sur le bouton de l'accueil, verifie les messages en direct de l'espace client et l'envoi d'un dossier incomplet.
- Le depot de fichiers ne peut pas etre simule par l'outil de test de Streamlit : il est couvert par le premier fichier et par ce guide.
- Si un scenario change de resultat, mettre a jour `demo/scenarios.json` : ce guide est genere a partir de lui.

## S14 - Photo sans dégât (vision)

- **Contrat** : POL-SYN-AUTO-001
- **Date** : 2026-11-22
- **Type** : Collision
- **Montant reclame** : 1400 EUR
- **Photos** : `photo-avant.svg` (vue avant, aucun dégât)
- **Devis** : `devis-avant.txt`

Description :

> En sortant du parking j'ai percute un plot en beton avec l'avant. Le pare-chocs avant est enfonce et fissure.

Attendu : la vérification en direct affiche « aucun dégât visible sur cette photo ». Résultat : **Indéterminé,
revue humaine** ; dans l'espace gestionnaire, la règle R7 cite la preuve photo (« Les photos analysées ne
montrent aucun dommage alors qu'un sinistre avec dégâts est déclaré »).
