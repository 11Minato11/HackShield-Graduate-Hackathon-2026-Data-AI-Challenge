# Conditions generales auto - contrat synthetique etendu

> Document entierement fictif, ecrit pour le hackathon. Il ne reproduit les conditions d'aucun assureur reel. Les delais de declaration s'inspirent du Code des assurances (texte public).

## Garanties

### Clause G-01 - Dommages collision

Sont garantis les dommages subis par le vehicule assure a la suite d'un choc avec un autre vehicule, un pieton, un animal ou un objet fixe ou mobile, lorsque la formule souscrite comprend la garantie dommages collision.

- *Regle appliquee par l'arbitre* (`coverage`) : **si** le sinistre est une collision, **alors** la garantie collision_damage doit figurer dans la police.

### Clause G-02 - Vol et tentative de vol

Sont garantis la disparition du vehicule, le vol de ses elements et les dommages causes au vehicule lors d'une tentative de vol, sous reserve du depot de plainte prevu a l'article O-02.

- *Regle appliquee par l'arbitre* (`coverage`) : **si** le sinistre est un vol ou une tentative de vol, **alors** la garantie theft doit figurer dans la police.

### Clause G-03 - Incendie

Sont garantis les dommages causes au vehicule par un incendie, une explosion ou la foudre, y compris lorsque l'incendie resulte d'un court-circuit.

### Clause G-04 - Bris de glace

Sont garantis le remplacement ou la reparation du pare-brise, de la lunette arriere, des vitres laterales et des optiques de phares, dans la limite du plafond indique aux conditions particulieres.

- *Regle appliquee par l'arbitre* (`coverage`) : **si** le sinistre est un bris de glace, **alors** la garantie glass doit figurer dans la police.

### Clause G-05 - Vandalisme

Sont garantis les dommages volontairement causes au vehicule par un tiers (rayures, pneus creves, carrosserie degradee), sous reserve du depot de plainte prevu a l'article O-02.

- *Regle appliquee par l'arbitre* (`coverage`) : **si** le sinistre est un acte de vandalisme, **alors** la garantie vandalism doit figurer dans la police.

### Clause G-06 - Evenements climatiques

Sont garantis les dommages causes au vehicule par la grele, la tempete, la chute d'arbre ou le poids de la neige.

- *Regle appliquee par l'arbitre* (`coverage`) : **si** le sinistre est un evenement climatique ou autre, **alors** la garantie natural_events doit figurer dans la police.

### Clause G-07 - Catastrophes naturelles

Les dommages resultant d'une catastrophe naturelle sont garantis lorsqu'un arrete interministeriel constatant l'etat de catastrophe naturelle a ete publie au Journal officiel.

## Exclusions

### Clause E-01 - Panne, usure et defaut d'entretien

Sont exclus les dommages resultant d'une panne mecanique, electrique ou electronique, de l'usure normale ou d'un defaut d'entretien, lorsqu'ils ne sont pas la consequence d'un evenement garanti.

- *Regle appliquee par l'arbitre* (`exclusion`) : **si** le sinistre est une panne mecanique sans evenement garanti, **alors** non couvert.

### Clause E-02 - Conduite sans permis valide

Sont exclus les sinistres survenus alors que le conducteur n'etait pas titulaire d'un permis de conduire en etat de validite pour la categorie du vehicule.

### Clause E-03 - Alcool et stupefiants

Sont exclus les dommages subis par le vehicule lorsque le conducteur se trouvait sous l'empire d'un etat alcoolique ou avait fait usage de stupefiants, sauf s'il est etabli que le sinistre est sans relation avec cet etat.

### Clause E-04 - Faute intentionnelle

Sont exclus les dommages causes intentionnellement par l'assure ou avec sa complicite.

## Obligations de l'assure

### Clause O-01 - Delai de declaration du sinistre

L'assure declare le sinistre dans les cinq jours ouvres qui suivent sa connaissance, et dans les deux jours ouvres en cas de vol. Une declaration tardive ne peut entrainer la perte de garantie que si l'assureur etablit que le retard lui a cause un prejudice : elle est donc examinee par un gestionnaire.

- *Regle appliquee par l'arbitre* (`late_declaration`) : **si** la declaration intervient plus de 5 jours ouvres (2 pour un vol) apres le sinistre, **alors** revue humaine (pas de refus automatique).

### Clause O-02 - Depot de plainte

En cas de vol, de tentative de vol ou de vandalisme, l'assure depose plainte aupres des autorites et transmet le recepisse de depot de plainte avec sa declaration.

- *Regle appliquee par l'arbitre* (`complaint_required`) : **si** le sinistre est un vol ou un vandalisme et aucun depot de plainte n'est declare, **alors** piece manquante : revue humaine.

### Clause O-03 - Pieces justificatives

L'assure fournit une description des circonstances, des photographies des dommages et le devis de reparation. Une piece manquante ne prouve pas une fraude : le dossier est examine par un gestionnaire.

- *Regle appliquee par l'arbitre* (`evidence`) : **si** une piece obligatoire manque ou est illisible, **alors** revue humaine.

## Indemnisation

### Clause I-01 - Franchise

Une franchise, dont le montant est fixe pour chaque garantie aux conditions particulieres, reste a la charge de l'assure et est deduite de l'indemnite.

- *Regle appliquee par l'arbitre* (`deductible`) : **si** le sinistre est couvert, **alors** la franchise de la garantie concernee est deduite.

### Clause I-02 - Plafonds de garantie

L'indemnite ne peut exceder, pour chaque garantie, le plafond indique aux conditions particulieres. A defaut, elle est limitee a la valeur du vehicule au jour du sinistre.

- *Regle appliquee par l'arbitre* (`ceiling`) : **si** le montant eligible depasse le plafond de la garantie, **alors** le montant est ramene au plafond.

### Clause I-03 - Vetuste

Pour les dommages collision, vandalisme et climatiques, un abattement pour vetuste s'applique selon l'age du vehicule : aucun avant 3 ans, 10 % de 3 a 5 ans, 20 % de 5 a 8 ans, 30 % au-dela. L'option valeur a neuf supprime cet abattement.

- *Regle appliquee par l'arbitre* (`depreciation`) : **si** le sinistre est une collision, un vandalisme ou un evenement climatique, **alors** abattement selon l'age du vehicule, sauf option valeur a neuf.

### Clause I-04 - Expertise

Lorsque le montant des reparations depasse 2 000 EUR, l'assureur peut mandater un expert. L'assure laisse le vehicule accessible a l'expert.

## Fraude

### Clause F-01 - Contradictions et examen approfondi

Des contradictions importantes entre la date declaree, la description des dommages, le devis et les photographies entrainent un examen approfondi du dossier. Un signal de risque ne constitue pas, a lui seul, une preuve de fraude.

- *Regle appliquee par l'arbitre* (`fraud_review`) : **si** le score de risque atteint 0,5 ou les pieces sont incoherentes, **alors** revue fraude.

### Clause F-02 - Fausse declaration intentionnelle

Toute fausse declaration intentionnelle sur les circonstances ou les consequences d'un sinistre entraine la perte du droit a indemnite pour ce sinistre, apres examen du dossier par un gestionnaire.

## Vie du contrat

### Clause V-01 - Prise d'effet et duree

Le contrat prend effet a la date indiquee aux conditions particulieres et couvre les sinistres survenus entre sa date d'effet et sa date d'echeance.

- *Regle appliquee par l'arbitre* (`period`) : **si** le sinistre survient hors de la periode de validite, **alors** non couvert.

### Clause V-02 - Paiement de la cotisation

A defaut de paiement de la cotisation dans les dix jours de son echeance, les garanties peuvent etre suspendues trente jours apres une mise en demeure.

### Clause V-03 - Resiliation

Le contrat peut etre resilie par l'assure a tout moment apres la premiere annee, par lettre ou par tout support durable.

### Clause V-04 - Assistance

L'assistance organise le remorquage du vehicule immobilise et, selon l'option souscrite, la mise a disposition d'un vehicule de remplacement.
