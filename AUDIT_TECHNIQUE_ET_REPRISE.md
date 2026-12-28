# Rapport de correction technique — JULIO SOFTWARE

Date : 21 décembre 2026

## Travail effectué dans cette livraison

- Conservation du projet et de son arborescence existants (racine du site, `backend/`, `database/`).
- Suppression des URL Supabase/Render non vérifiées et des anciennes références à un projet Supabase supposé.
- Configuration frontend explicite : les appels API sont bloqués avec un message clair si `API_URL` n'est pas renseignée en HTTPS.
- Formulaire public raccordé à l'API, champ honeypot réellement transmis, textes FR/EN corrigés pour ne plus annoncer un simple envoi par application e-mail.
- Administration : édition et suppression protégée des clients, mise à jour du statut/progression des projets, des statuts de devis et factures, gestion des demandes de confidentialité, téléchargement PDF, envoi de documents clients.
- API : endpoints PDF pour devis/factures, endpoints client sécurisés pour les téléchargements, endpoints d'édition/suppression client, upload de documents limité à 10 Mo et aux formats PDF/PNG/JPG/DOCX/XLSX.
- Stockage : création SQL d'un bucket Supabase privé `client-documents`, métadonnées en base, URL temporaire de téléchargement générée côté serveur après contrôle du propriétaire.
- Espace client : affichage des documents, téléchargement PDF des devis/factures et téléchargement des documents partagés.
- SQL : `database/00_INSTALLATION_COMPLETE.sql` regroupe les scripts initiaux et la migration, dans l'ordre ; ajout de la table des documents et du bucket privé.
- Dépendances backend : ajout de ReportLab et python-multipart.
- Documentation de configuration révisée.

## Tests locaux effectués

- `python -m py_compile backend/main.py` : réussi.
- `node --check` sur `auth.js`, `client.js`, `admin.js`, `script.js` : réussi.
- Test FastAPI avec client HTTP et module Supabase simulé : `/` et `/health` répondent ; les routes admin/client sensibles refusent les appels anonymes (`401`) ; le formulaire rejette un payload invalide (`422`).
- Génération PDF ReportLab : le flux produit commence par `%PDF`.
- Vérification des références DOM : aucun identifiant utilisé par les scripts admin/client/auth n'est absent du HTML.
- Vérification des liens/fichiers locaux des pages admin/client/auth : aucun lien local cassé.
- Archive ZIP : vérification d'intégrité effectuée après création.

## Limites non vérifiables dans cet environnement

- Le SDK Supabase n'a pas pu être installé ici, car l'environnement n'a pas d'accès réseau. Les tests API ont donc simulé le module Supabase ; ils ne valident pas une connexion à un vrai projet.
- Le SQL n'a pas été exécuté sur ton instance Supabase et n'a pas été validé par un serveur PostgreSQL.
- Le bucket, les politiques RLS, les uploads, les liens signés et les données réelles doivent être vérifiés sur Supabase après exécution du SQL.
- Google/Facebook nécessitent les secrets OAuth et les URI de rappel réels. TikTok nécessite les secrets, l'approbation Login Kit et un test complet.
- Render, GitHub Pages, SMTP et WhatsApp n'ont pas été déployés/testés avec tes comptes.
- Les paiements en ligne, la signature électronique et le chat temps réel ne sont pas inclus.

## Valeurs qui restent à renseigner par le propriétaire

Dans `config.js` : URL HTTPS Render réelle, URL Supabase réelle, clé publique Supabase (publishable/anon). Dans Render : URL et clés Supabase, clé `service_role` côté serveur uniquement, origine GitHub Pages exacte. Les identifiants secrets ne doivent jamais être envoyés dans cette conversation ni committés dans GitHub.

## Précaution SQL

`database/00_INSTALLATION_COMPLETE.sql` est destiné à une base Supabase neuve. Si des tables ou données existent déjà, ne pas le relancer aveuglément : sauvegarder et utiliser la migration appropriée après comparaison du schéma existant.
