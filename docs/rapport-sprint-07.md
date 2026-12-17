# Sprint 07 — Avis de retrait et facture

## Réalisation

- Numéro de commande stable SP-000001 dès la confirmation client et numéro de facture INV-000001.
- Lorsque le préparateur termine une commande (ou un lot), création transactionnelle d'un instantané de facture par commande.
- Les unités originales gardent le prix commandé; les substitutions sont facturées au prix catalogue au moment du passage READY (prix démo si absent); les quantités manquantes ne sont pas facturées.
- Aperçu du courriel de retrait avec numéro de commande, plage horaire, détail des substitutions et des indisponibilités, sous-total final et facture PDF téléchargeable.
- Téléchargement d'un fichier .eml avec le PDF en pièce jointe; accès limité à l'employé affecté. Aucun courriel réellement envoyé (mode aperçu demandé).
- Conservation de l'instantané en JSONB pour éviter de modifier rétroactivement une facture lorsque le catalogue change.

## Installation et tests

Exécuter `services/employees/ready_receipts.sql` après les migrations précédentes, installer les dépendances mises à jour puis redémarrer les services employés et commandes et les interfaces React. 38 tests Python et 2 tests JavaScript de file réussis, y compris contrôle du prix des substituts, PDF et pièce jointe et contrôle d'accès. Neon réel et compilation Vite restent à vérifier.

## Limites

Facture prototype en CAD, sans taxes ni paiement. Aucun SMTP, ajustement de stock ou approbation client n'est implémenté. Les commandes déjà terminées avant ce sprint n'ont pas d'instantané rétroactif.
