# Sprint 06 — Performance, picking groupé et quantités partielles

## Réalisations

- Bouton My Performance à côté de Start Picking et statistiques calculées depuis les commandes terminées de l'employé connecté.
- Regroupement automatique des deux commandes successives les plus urgentes si chacune contient au plus 7 unités. La limite est configurable via MAX_BATCH_UNITS dans .env. Aucune commande prioritaire n'est sautée.
- Attribution transactionnelle commune, tournée optimisée B1 avec Dijkstra et voisin le plus proche, priorité thermique conservée, indication du bac et du client de chaque ligne.
- Collecte partielle : 10 unités demandées, 7 collectées, même fiche avec 3 restantes. Unavailable déclenche la substitution uniquement pour les 3 unités restantes. Les confirmations sont persistées et les quantités excessives ou obsolètes sont refusées.
- Conservation de la commande originale et des détails des produits collectés; clôture du lot seulement après résolution de toutes les lignes.
- Mesure des unités/heure et durée par commande; le temps partagé d'un lot est compté une seule fois.

## Migration et tests

Arrêter le service employé, exécuter `services/employees/batch_performance.sql` dans Neon après les migrations précédentes, puis redémarrer le backend et le frontend. 22 tests Python et 2 tests JavaScript de file réussis. Vite et Neon réel non vérifiés.

## Limites

Pas de scan de code-barres. Les produits identiques de deux commandes restent des lignes distinctes pour séparer les bacs. Pas de recalcul des prix ni d'ajustement du stock. Les métriques historiques antérieures au suivi détaillé des lignes ne sont pas fiables au niveau des unités. La durée comprend les pauses et la carte reste simulée.
