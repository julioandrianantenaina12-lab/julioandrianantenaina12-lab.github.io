# Checklist avant lancement international

- [ ] Domaine de production HTTPS, DNS et certificat valides.
- [ ] URL de production ajoutée dans Supabase Auth Site URL et Redirect URLs.
- [ ] Clé publishable/anon uniquement dans `config.js`.
- [ ] Clé service_role exclusivement dans les secrets Render.
- [ ] Email confirmations activées ; SMTP personnalisé, SPF, DKIM et DMARC vérifiés.
- [ ] Google OAuth testé avec un compte externe réel.
- [ ] Facebook OAuth testé avec un compte externe réel et les autorisations publiées.
- [ ] TikTok Login Kit approuvé, redirect URI HTTPS statique et flux testé de bout en bout.
- [ ] RLS vérifiée dans Security Advisor ; aucun accès anonyme aux tables privées.
- [ ] Tester deux clients : le client A ne peut jamais lire les projets/devis/factures du client B.
- [ ] Tester qu'un compte client ne peut pas s'attribuer le rôle admin.
- [ ] Compte propriétaire promu admin manuellement ; MFA activée pour les administrateurs.
- [ ] Turnstile/CAPTCHA et rate limiting edge configurés pour les formulaires publics.
- [ ] Politique de confidentialité, conditions, mentions légales, coordonnées et juridiction relues par une personne compétente.
- [ ] Procédure de demandes d'accès/suppression, sauvegardes et restauration testées.
- [ ] Surveillance des erreurs, alertes de disponibilité et gestion des secrets configurées.
- [ ] Vérifier les obligations fiscales, contractuelles et de protection des données dans les pays ciblés.
