# JULIO SOFTWARE — Plateforme internationale

Cette archive contient le site public, l’API et les scripts SQL. Elle est conçue pour le dépôt GitHub existant `julioandrianantenaina12-lab.github.io` : **un seul dépôt**, sans dossier `site/` et sans deuxième dépôt backend.

## Structure
- Racine : site public bilingue FR/EN, authentification, espace client, administration et pages légales.
- `backend/` : API FastAPI déployée sur Render.
- `database/00_INSTALLATION_COMPLETE.sql` : installation consolidée pour une base neuve uniquement.
- `database/01_install.sql` et `database/02_platform_v2_upgrade.sql` : scripts séparés pour audit/migration contrôlée.
- `render.yaml` : Blueprint Render à la racine du dépôt, avec `rootDir: backend`.

## Ce qui est inclus
- Inscription e-mail/mot de passe, connexion et récupération de mot de passe via Supabase Auth.
- Boutons Google/Facebook (activation et secrets OAuth à configurer dans Supabase).
- Bouton TikTok via fournisseur personnalisé : nécessite l’application TikTok approuvée, les secrets Render et le script de configuration. Ce parcours n’est pas déclaré opérationnel avant un test réel.
- Espace client : profil, projets, progression, devis, factures, notifications, demandes et documents.
- Administration protégée par le rôle serveur : clients, projets, mises à jour, devis, factures, contacts et demandes de confidentialité.
- PDF devis/factures et stockage privé des documents clients (10 Mo maximum, formats autorisés dans l’API).
- Pages FR/EN, conditions et confidentialité.

## Ordre de mise en service

### 1. Préserver le dépôt GitHub
Ne supprime pas le dépôt existant et ne crée pas un deuxième dépôt. Téléverse le contenu de cette archive à la **racine** de `julioandrianantenaina12-lab.github.io`, en conservant l’historique Git. Le fichier `README.md` peut être remplacé par celui de cette archive. Active GitHub Pages sur `main` et `/(root)`.

### 2. Vérifier Supabase avant tout SQL
Le projet Supabase existe déjà, mais l’état réel de ses tables doit être vérifié avant de choisir un script. **Ne lance pas `00_INSTALLATION_COMPLETE.sql` à l’aveugle** : il est destiné à une base neuve. Si les tables existent, comparer d’abord leur structure avec `01_install.sql` et `02_platform_v2_upgrade.sql`, puis appliquer uniquement une migration compatible après sauvegarde.

Pour une base réellement neuve seulement, exécuter une seule fois `database/00_INSTALLATION_COMPLETE.sql`. Ensuite, créer le compte propriétaire depuis `auth.html`, puis attribuer le rôle admin au seul e-mail propriétaire dans SQL Editor :

```sql
update public.profiles set role = 'admin' where email = 'TON_EMAIL';
```

Dans Supabase Authentication → URL Configuration, ajouter l’URL GitHub Pages exacte comme Site URL et les URL `auth.html` et `client.html` comme Redirect URLs. Activer la confirmation e-mail. Pour une inscription internationale, configurer un SMTP personnalisé : le SMTP intégré Supabase est limité.

### 3. Déployer l’API Render depuis le même dépôt
Dans Render, choisir **New → Blueprint** et connecter le dépôt existant. Render doit détecter le fichier `render.yaml` à la racine. Celui-ci définit `rootDir: backend`, donc les commandes Python s’exécutent dans le bon dossier. Si tu utilises plutôt Web Service manuel : Root Directory `backend`, Build Command `pip install -r requirements.txt`, Start Command `uvicorn main:app --host 0.0.0.0 --port $PORT`.

Variables obligatoires Render :
- `SUPABASE_URL` : URL du projet Supabase.
- `SUPABASE_SERVICE_ROLE_KEY` : clé secrète serveur du projet, à saisir uniquement dans les variables privées Render. Ne jamais la publier dans GitHub ni l’envoyer ici.
- `ALLOWED_ORIGINS` : `https://julioandrianantenaina12-lab.github.io` (sans slash final, sans `*`).

`SUPABASE_ANON_KEY` n’est pas requise par le backend ; la clé publique publishable reste dans le navigateur. Les variables SMTP et TikTok sont facultatives tant que ces fonctions ne sont pas activées.

Après déploiement, vérifier `https://TON-SERVICE.onrender.com/health`. Cette réponse confirme seulement que l’API répond ; elle ne prouve pas que Supabase, OAuth, stockage ou e-mails fonctionnent. Render Free peut s’endormir et ne garantit pas de SLA.

### 4. Relier le site à l’API
Dans le fichier racine `config.js`, remplacer `API_URL: ""` par l’URL HTTPS réelle du service Render, sans slash final. Conserver l’URL Supabase et la clé publishable déjà préremplies si elles correspondent toujours au projet. Ne jamais placer une clé `service_role`, un mot de passe ou un secret OAuth dans `config.js`.

### 5. Connexions sociales
Google et Facebook nécessitent leurs applications OAuth, leurs identifiants client/secret et l’URI de rappel Supabase `https://VOTRE_PROJET.supabase.co/auth/v1/callback`. TikTok nécessite Login Kit approuvé, ses secrets dans Render, le fournisseur personnalisé Supabase et l’exécution du script `backend/scripts/configure_tiktok_provider.mjs`. Tester chaque fournisseur avec un vrai compte avant de le présenter comme actif.

### 6. Tests avant ouverture publique
Tester au minimum : création de compte et confirmation, connexion/déconnexion, récupération, accès client A et B (aucune fuite croisée), accès admin, création/lecture de projet, devis/facture PDF, document privé, formulaire contact, CORS et chaque connexion sociale. Vérifier aussi les politiques RLS dans Supabase. Les tests locaux du code ne remplacent pas ces tests sur les vrais services.

## Fonctions non incluses ou conditionnelles
Les paiements en ligne, la signature électronique et le chat temps réel ne sont pas inclus. Les notifications e-mail/WhatsApp nécessitent des comptes et identifiants externes configurés. Les connexions Google/Facebook/TikTok ne sont pas considérées comme fonctionnelles avant leur configuration et un test de bout en bout.
