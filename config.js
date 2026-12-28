// Configuration publique uniquement. Ne jamais placer ici une clé service_role, un secret OAuth ou un mot de passe.
// Renseigner API_URL après le déploiement Render. Vérifier les valeurs Supabase déjà préremplies.
window.JULIO_CONFIG = Object.freeze({
  API_URL: "", // À renseigner après le déploiement du backend Render (sans slash final)
  SUPABASE_URL: "https://uhkfehhhcugwjwhqojxa.supabase.co", // Projet JULIO SOFTWARE confirmé
  SUPABASE_ANON_KEY: "sb_publishable_Un3SyTFao7MDGVmIwlA7Kw_1U12WJ8h", // clé publishable uniquement
  TIKTOK_PROVIDER: "custom:tiktok",
  DEFAULT_LANGUAGE: "fr"
});
