# Sprint 05 — Substitution automatique

- Suppression de la liste des suggestions et du choix manuel par le préparateur.
- Le bouton Unavailable déclenche la sélection du meilleur substitut côté serveur, par catégorie, stockage, similarité textuelle et distance depuis le dernier emplacement visité.
- Le substitut remplace immédiatement la fiche produit, avec l'emplacement, le nom, la photo disponible et la quantité originale. Les mêmes boutons Picked et Unavailable restent visibles.
- L'identifiant du substitut actif et les produits déjà essayés sont persistés dans Neon. Le même article reste prioritaire jusqu'à sa résolution. Une requête obsolète est rejetée si le produit affiché a changé.
- Trois essais de substitution maximum (limite existante); sans autre candidat, l'article original devient UNAVAILABLE et le picking continue. Picked enregistre SUBSTITUTED si un remplacement est actif.
- Le produit et son prix d'origine ne sont pas modifiés; la substitution ne déclenche pas d'ajustement d'inventaire ni de facturation ou d'approbation client.

## Mise en service

Exécuter `services/employees/automatic_substitution.sql` dans Neon après `guided_picking.sql` et redémarrer les services employés.

## Tests

20 tests Python (connexions simulées et appels API), et 2 tests JavaScript de la file de commandes réussis. L'intégration Neon et la compilation Vite restent à vérifier localement.
