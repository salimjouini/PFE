# Rapport de sprint 02 — Passage de commande client

**Date :** 17 décembre 2026  
**Objectif :** Permettre à un client de confirmer son panier depuis SmartPick et d'enregistrer sa commande dans Neon.

## Fonctionnalités réalisées

- Création du microservice Orders (FastAPI, port 8003) avec POST /orders.
- Validation des coordonnées du client, des identifiants des produits, des quantités et de l'heure de retrait facultative.
- Calcul du prix côté serveur avec la même fonction de tarification que le service Products.
- Transaction atomique : insertion de la commande PENDING et de toutes les lignes order_items, ou annulation complète en cas d'erreur.
- Vérification du stock et réservation dans la transaction si la colonne stock_quantity contient une valeur.
- Connexion de la page Checkout React au microservice via le proxy Vite.
- Confirmation de commande contenant le numéro, le statut et le sous-total, affichage des erreurs en cas d'échec.
- Chargement du fichier .env à la racine du PFE, commun aux deux services.

## Architecture

```text
Client React (5174) -> POST /api/orders
    -> Orders FastAPI (8003) -> Neon PostgreSQL
    -> orders + order_items (une seule transaction)
    -> confirmation HTTP 201
```

Les champs internes de picking restent invisibles dans la boutique. Le montant ne vient pas du navigateur; le serveur lit le prix dans la base ou utilise le prix simulé déterministe du prototype.

## Résultats des tests

| Test | Résultat |
|---|---|
| API de commande, validation, erreur de stock et produit inconnu | Réussi |
| Transaction avec lignes et réservation de stock | Réussi avec connexion simulée |
| Échec d'une insertion : propagation de l'exception et rollback | Réussi avec connexion simulée |
| Date de retrait, erreurs HTTP, absence de fuite de détails serveur | Réussi |
| 6 tests Python | Réussis |
| 5 tests JavaScript du panier et payload | Réussis |
| Connexion Neon réelle et build Vite | À vérifier localement |

Les tests utilisent des doubles de connexion, pas une vraie transaction PostgreSQL. Le test de recette est : lancer les trois serveurs, choisir un produit, passer une commande de test, et contrôler les tables orders et order_items en utilisant l'identifiant de la confirmation.

## Limites et suite

Prototype de commande sans paiement ni calcul de taxes. Les prix restent simulés si absents dans la base. Les doublons d'un produit dans le panier sont refusés; les requêtes de répétition/retry ne disposent pas encore d'un mécanisme d'idempotence. Le fichier schema.sql permet d'ajouter les champs de temps de retrait s'ils n'existent pas. Aucun changement de schéma ni aucune commande réelle n'a été exécuté dans Neon. Le prochain sprint pourra traiter l'authentification des employés, les commandes en attente et l'affectation des commandes pour le picking.
