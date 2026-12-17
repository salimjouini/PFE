# Rapport de sprint 01 — Catalogue des produits SmartPick

**Date :** 17 décembre 2026  
**Projet :** PFE SmartPick — intégration du magasin en ligne et de Neon PostgreSQL  
**Objectif :** Afficher les produits du magasin à partir de la base de données, sans exposer aux clients les informations de picking.

## 1. Périmètre du sprint

| User story | Résultat | Statut |
|---|---|---|
| En tant que client, je veux consulter les produits disponibles. | API GET /products et intégration au catalogue React. | Développé, validation Neon à faire |
| En tant que client, je veux rechercher et filtrer les produits par rayon. | Mapping des catégories internes vers les rayons commerciaux; filtres existants conservés. | Logique testée |
| En tant que développeur, je veux accéder à un produit par son identifiant. | API GET /products/{product_id}, erreurs 404 et 422 gérées. | Testé avec données factices |
| En tant que développeur, je veux protéger les identifiants de la base. | DATABASE_URL côté serveur uniquement, fichier .env ignoré par Git. | Implémenté |

## 2. Architecture technique

```text
React (port 5174)
       |
       | GET /api/products (proxy Vite)
       v
FastAPI Products Service (port 8002)
       |
       | SELECT paramétré avec psycopg
       v
Neon / public.simulated_grocery_products
```

Le service lit les données de PostgreSQL et les transforme en objets destinés au client. L'allée, le code-barres et la classe de température ne sont pas exposés dans la réponse publique. Les catégories commerciales sont notamment Bakery, Pantry, Snacks, Beverages, Dairy & eggs, Meat & seafood, Prepared meals et Frozen foods.

## 3. Travaux réalisés

- Création du microservice `services/products` avec FastAPI et psycopg.
- Lecture de tous les produits et d'un produit par identifiant.
- Gestion d'une base indisponible par une erreur HTTP 503, sans fuite de données de connexion.
- Proxy Vite pour charger automatiquement les produits à partir du service local.
- Conservation des fonctionnalités de recherche, tri, panier et affichage responsive.
- Prix simulés déterministes en CAD lorsque la colonne prix est absente, indiqués comme « Demo price » sur les cartes. Les prix de la base sont utilisés lorsqu'ils existent.
- Documentation de l'installation, des variables d'environnement et des routes.

## 4. Tests et validation

| Contrôle | Résultat |
|---|---|
| 5 tests Python du service (liste, prix existant, détail/404, panne DB, validation) | Réussis avec accès DB simulé |
| 4 tests JavaScript (catalogue, filtres, panier, prix simulés) | Réussis |
| Intégration de la réponse HTTP avec les 500 produits du jeu de données initial | 500 produits acceptés par le normaliseur React |
| Filtre Frozen foods sur les 500 produits | 90 produits |
| Connexion réelle à Neon | Non testée : identifiants non disponibles |
| Build Vite / vérification visuelle dans le navigateur | Non exécutés : dépendances npm non disponibles dans l'environnement de travail |

Les tests ne constituent pas la preuve d'une connexion réussie à Neon. Le propriétaire doit renseigner son fichier .env, lancer les deux serveurs et vérifier le catalogue dans le navigateur.

## 5. Décisions et limites

L'application est un prototype. Les prix générés ne sont pas des prix Walmart et aucune quantité de stock ni image n'est inventée. Aucun changement de schéma n'est nécessaire pour afficher les produits. Le microservice ne crée pas de commandes; le paiement et la validation de commande ne sont pas encore connectés. Les images doivent être renseignées séparément.

## 6. Prochain sprint proposé

1. Valider en environnement local avec la base Neon réelle.
2. Ajouter les prix, images et quantités de stock au catalogue.
3. Créer le service de commandes et définir la transaction d'insertion commande/lignes.
4. Connecter la validation du panier au service de commandes.
5. Débuter l'affectation de commandes aux employés et le calcul d'itinéraire de picking.

**Critères de recette locale :** démarrer FastAPI (8002), démarrer React (5174), ouvrir le catalogue; vérifier les 500 produits, leur recherche, le filtre Frozen foods (90 produits), l'ajout au panier et le message d'erreur si le service est arrêté.
