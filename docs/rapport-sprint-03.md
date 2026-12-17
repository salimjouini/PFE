# Rapport de sprint 03 — File de picking et attribution concurrente

**Objectif :** Afficher les commandes à préparer par priorité horaire et empêcher deux employés de prendre la même commande ou de sauter une commande disponible.

## Réalisation

- Portail React employé (5173) avec authentification, bouton Start Picking, file de commandes et déconnexion.
- Service Employees (8001) avec lecture de employee, authentification par mot de passe haché, session HTTP et API de picking protégée.
- Affichage des noms clients, heure de retrait, statut et nom d'utilisateur de l'employé affecté.
- Priorité : pickup_time ASC NULLS LAST, created_at ASC NULLS LAST, id ASC.
- Actualisation toutes les deux secondes. Une commande PICKING est verrouillée pour les autres employés. Seule la première commande PENDING disponible peut être sélectionnée, même si une commande plus ancienne est déjà affectée.
- Transaction PostgreSQL avec verrou consultatif transactionnel, verrou de ligne FOR UPDATE et contrôle de priorité côté serveur. Index partiel unique : une seule commande active par employé.
- Commande active visible pour l'employé affecté; clôture manuelle vers READY. Déconnexion ne libère pas la commande.
- Script SQL à exécuter dans Neon pour les horodatages et index. Script explicite de migration des trois mots de passe test déjà créés.

## Tests

5 tests Python (authentification, attribution, refus de saut, refus de double commande, clôture propriétaire) avec connexions simulées et 2 tests JavaScript (boutons et verrouillage) réussis. La transaction PostgreSQL et concurrence vraie entre deux connexions n'ont pas été testées en direct. Build Vite et test visuel à vérifier localement.

## Recette locale

1. Exécuter services/employees/schema.sql, lancer le service Employees et le portail.
2. Créer au moins deux commandes avec des plages horaires dans la boutique client.
3. Connecter employee1 dans une fenêtre et employee2 en navigation privée.
4. Vérifier que seule la première PENDING est sélectionnable.
5. Lancer le picking par employee1; vérifier après actualisation que employee2 voit le verrou et le nom employee1, puis peut prendre uniquement la prochaine commande.
6. Terminer la commande active, vérifier le statut READY et les horodatages en base.

## Limites

Prototype local : sessions mémoire, actualisation par polling et clôture manuelle. Pas encore de lecture code-barres, de contrôle de chaque article, de Dijkstra, de service de récupération de commande abandonnée ni de WebSocket. Les tests ne valident pas une connexion Neon réelle. Les mots de passe test doivent être remplacés avant déploiement; HTTPS, sessions persistantes et limitation des tentatives de connexion sont nécessaires.
