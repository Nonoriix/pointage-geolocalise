# Données personnelles (RGPD)

> Document pédagogique, pas un avis juridique. Pour un usage réel, se référer à la CNIL (cnil.fr) et à un conseil.

## Données traitées

| Donnée | Pourquoi | Où |
|---|---|---|
| Prénom / identifiant | se connecter, attribuer les heures | `data/donnees.json`, base |
| Empreinte du mot de passe | authentifier (jamais le mot de passe lui-même) | base |
| Heures d'arrivée et de départ | vérifier les heures facturées | base |
| Position au moment du clic, distance au site | signaler un pointage loin du site | base |
| Adresses et coordonnées des sites | calculer la distance | `data/` |

## Principes appliqués dans le code

- **Minimisation** : la position n'est relevée qu'au clic, jamais en continu ni en arrière-plan.
- **Proportionnalité** : un écart de position est *signalé*, il ne bloque pas le salarié. Le GPS est imprécis en intérieur, et un refus à tort empêcherait d'enregistrer des heures réellement travaillées.
- **Refus possible** : sans autorisation de localisation, le pointage passe avec le statut « non transmise ».
- **Conservation limitée** : `python -m app.cli purger --mois 12` supprime les pointages plus anciens que la durée fixée (à programmer avec cron).
- **Confidentialité** : accès aux heures réservé au rôle administrateur ; fichiers en `600`, dossier en `700`.
- **Séparation code / données** : aucune donnée réelle dans le dépôt, contrôle automatique en CI.

## À la charge de l'employeur

La CNIL rappelle que la géolocalisation des salariés pour contrôler leur temps de travail n'est admise que si ce contrôle ne peut pas se faire par un autre moyen, même moins efficace. Avant toute mise en service :

- définir et documenter la **finalité** (par exemple : justifier les heures facturées aux clients) ;
- expliquer pourquoi un moyen moins intrusif ne suffit pas ;
- **informer les salariés par écrit** (données, finalité, durée de conservation, hébergeur, droits) ;
- informer les représentants du personnel s'il y en a ;
- inscrire le traitement au registre ;
- encadrer un hébergement hors Union européenne si c'est le cas.

## Données de ce dépôt

Tous les noms, sites et coordonnées présents ici sont fictifs. Les captures d'écran ont été produites avec ces données de démonstration.
