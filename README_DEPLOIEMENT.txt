DEPLOIEMENT — JULIO SOFTWARE

1. Garder le dépôt GitHub existant. Publier le contenu de cette archive à sa racine (pas de dossier site/ et pas de second dépôt). GitHub Pages : main / (root).
2. Ne pas exécuter le SQL complet avant d’avoir vérifié si les tables Supabase existent déjà. Le SQL consolidé est réservé à une base neuve.
3. Render : utiliser New > Blueprint avec render.yaml à la racine. Le Blueprint configure rootDir=backend. En mode manuel : Root Directory=backend ; Build=pip install -r requirements.txt ; Start=uvicorn main:app --host 0.0.0.0 --port $PORT.
4. Dans Render, saisir SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY (secret serveur uniquement) et ALLOWED_ORIGINS. Ne jamais publier la clé service_role.
5. Après déploiement, copier l’URL HTTPS Render dans API_URL du fichier racine config.js.
6. Configurer et tester séparément les fournisseurs OAuth et les fonctions SMTP/WhatsApp avant ouverture publique.

Voir README_FR.md pour les détails et les précautions de sécurité.
