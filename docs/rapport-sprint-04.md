# Rapport de sprint 04 — Picking guidé et substitution

## Objectif

Guider le préparateur d'une commande produit par produit, en partant de l'entrée B1, tout en priorisant la chaîne du froid et en proposant des produits similaires en cas d'indisponibilité.

## Réalisation

- Interface React adaptée au mobile : allée, nom, emplacement, photo (si disponible), quantité et boutons Picked / Unavailable.
- Graphe pondéré simulé : B1 à B12, chacune avec cinq sections et deux extrémités reliées aux couloirs transversaux. Espacement supposé de 2 m entre les sections et 4 m entre les allées.
- **Dijkstra** : calcul des distances minimales depuis B1-N puis depuis la dernière position enregistrée.
- **Voisin le plus proche (glouton)** : sélection du produit restant le plus proche parmi les produits de la catégorie thermique prioritaire (AMBIENT puis FRIDGE puis FROZEN). En cas d'égalité, priorité à l'identifiant de ligne le plus petit.
- **Substitution** : filtrage par catégorie et stockage, exclusion du produit original et du stock connu insuffisant, puis classement par similarité de Jaccard des mots du nom et par distance. Trois suggestions maximum. Validation explicite de la collecte du substitut.
- Persistance transactionnelle dans Neon : statut de chaque ligne, éventuel identifiant de substitut, horodatage et dernière position estimée du préparateur. Le produit original reste enregistré.
- Contrôle côté serveur : l'employé affecté doit résoudre le produit proposé, sans saut. Clôture READY uniquement si aucune ligne n'est PENDING.

## Tests et recette

15 tests Python (dont 10 nouveaux : graphe, priorités, recalcul, substitutions, contrôle d'accès et d'ordre, persistance simulée) et 2 tests JavaScript de la file réussis. PostgreSQL réel, compilation Vite et affichage dans le navigateur restent à vérifier localement.

1. Exécuter `services/employees/guided_picking.sql` dans Neon après la migration du sprint 03.
2. Créer une commande avec des produits ambiants, réfrigérés et congelés.
3. Afficher le picking : premier calcul depuis B1, puis confirmer un produit.
4. Vérifier que la ligne suivante apparaît automatiquement. Essayer Unavailable, choisir un substitut et confirmer sa collecte, ou enregistrer une indisponibilité.
5. Terminer la commande et vérifier les nouvelles colonnes d'order_items.

## Limites

Les distances et la carte sont simulées, sans positionnement réel. Dijkstra donne le plus court chemin entre deux points; la stratégie gloutonne ne garantit pas une tournée globale optimale. La substitution est une suggestion textuelle, pas une garantie d'équivalence alimentaire. Aucune régularisation du prix ou du stock, approbation client, gestion des quantités partielles ou lecture de code-barres n'est encore implémentée. Les photos dépendent du catalogue.
