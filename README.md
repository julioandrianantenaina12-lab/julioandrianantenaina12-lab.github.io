# JULIO SOFTWARE — Site et espace client

The repository root contains the complete static frontend for GitHub Pages. The `backend/` directory contains the API, and `render.yaml` at the repository root configures its Render deployment.

## Main pages
- `index.html` — public agency website, services, portfolio and contact form.
- `auth.html` — account registration, sign-in, password recovery and social sign-in buttons.
- `client.html` — authenticated client portal.
- `admin.html` — restricted administration console.
- `privacy.html` / `privacy-en.html` — privacy information in French and English.
- `terms.html` / `terms-en.html` — terms of use in French and English.

## Publish
Upload the CONTENTS of this folder to the root of `julioandrianantenaina12-lab.github.io`, not as a nested `site/` folder. Publish branch `main` from `/(root)` in GitHub Pages.

After the API is deployed, update the root `config.js` with the real Render API URL. The Supabase project URL and public publishable key are already prefilled; verify them before publishing. Never put a service-role key, OAuth secret, password or private token in this folder.

The account system requires the Supabase SQL scripts and provider configuration described in the root `README_FR.md`. The client portal requires the FastAPI backend deployed separately. The TikTok button requires the custom provider setup script and TikTok Login Kit approval.

The site is bilingual French/English. The contact form sends requests to the backend API; it does not silently send mail from the browser. E-mail and optional WhatsApp notifications require server-side provider credentials.
