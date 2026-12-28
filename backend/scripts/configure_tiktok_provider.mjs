import { createClient } from "@supabase/supabase-js";

const required = [
  "SUPABASE_URL",
  "SUPABASE_SERVICE_ROLE_KEY",
  "PUBLIC_API_URL",
  "TIKTOK_CLIENT_KEY",
  "TIKTOK_CLIENT_SECRET"
];

for (const name of required) {
  if (!process.env[name]) {
    throw new Error(`Missing environment variable: ${name}`);
  }
}

const supabase = createClient(
  process.env.SUPABASE_URL,
  process.env.SUPABASE_SERVICE_ROLE_KEY,
  {
    auth: {
      persistSession: false,
      autoRefreshToken: false
    }
  }
);

const api = process.env.PUBLIC_API_URL.replace(/\/$/, "");

const config = {
  name: "TikTok",
  client_id: process.env.TIKTOK_CLIENT_KEY,
  client_secret: process.env.TIKTOK_CLIENT_SECRET,
  authorization_url: `${api}/oauth/tiktok/authorize`,
  token_url: `${api}/oauth/tiktok/token`,
  userinfo_url: `${api}/oauth/tiktok/userinfo`,
  scopes: ["user.info.basic"],
  email_optional: true,
  pkce_enabled: false,
  enabled: true
};

const listed = await supabase.auth.admin.customProviders.listProviders();

if (listed.error) throw listed.error;

const exists = (listed.data || []).some(
  p => p.identifier === "custom:tiktok"
);

const result = exists
  ? await supabase.auth.admin.customProviders.updateProvider(
      "custom:tiktok",
      config
    )
  : await supabase.auth.admin.customProviders.createProvider({
      provider_type: "oauth2",
      identifier: "custom:tiktok",
      ...config
    });

if (result.error) throw result.error;

console.log(
  exists ? "TikTok provider updated." : "TikTok provider created."
);

console.log(
  "Register this exact redirect URI in TikTok Login Kit:",
  `${process.env.SUPABASE_URL.replace(/\/$/, "")}/auth/v1/callback`
);
