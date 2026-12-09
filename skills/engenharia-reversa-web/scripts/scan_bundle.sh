#!/usr/bin/env bash
# Varre os scripts salvos de um site e lista o que eles revelam:
# rotas, chamadas de API, backend (Supabase/Firebase), autenticação, bibliotecas e hosts externos.
# Uso: scan_bundle.sh PASTA_DOS_SCRIPTS [ARQUIVO_SAIDA]
set -uo pipefail
DIR="${1:?informe a pasta dos scripts}"
OUT="${2:-/dev/stdout}"

g() { grep -rohE "$1" "$DIR" --include='*.js' --include='*.mjs' 2>/dev/null; }

{
echo "# Varredura de código: $DIR"
echo
echo "Arquivos JS: $(find "$DIR" -type f \( -name '*.js' -o -name '*.mjs' \) | wc -l) · tamanho: $(du -sh "$DIR" | cut -f1)"
echo "Arquivos únicos (pelo conteúdo): $(find "$DIR" -type f -name '*.js' -exec sha256sum {} + | awk '{print $1}' | sort -u | wc -l)"
echo "Maiores:"; find "$DIR" -type f -name '*.js' -printf '  %s bytes  %f\n' | sort -rn | uniq | head -5

echo; echo "## Rotas declaradas (path:\"…\")"
g 'path:"[^"]*"' | sort -u

echo; echo "## Caminhos de página e de API (strings \"/…\")"
g '"/[a-z][a-zA-Z0-9/_:.-]*"' | grep -vE '\.(js|mjs|css|svg|png|jpe?g|gif|webp|ico|json|woff2?|ttf|map)"$' | sort -u | head -200

echo; echo "## Chamadas a /api/"
g '["`]/api/[^"`]*["`]' | sort -u

echo; echo "## Supabase: tabelas (.from)"
g '\.from\("[A-Za-z0-9_]+"\)' | sort | uniq -c | sort -rn
echo; echo "## Supabase: RPC"
g '\.rpc\("[A-Za-z0-9_]+"' | sort -u
echo; echo "## Supabase: edge functions"
g 'functions\.invoke\("[A-Za-z0-9_/-]+"' | sort -u
g '/functions/v1/[A-Za-z0-9_-]+' | sort -u
echo; echo "## Supabase: tempo real (.channel)"
g '\.channel\("[^"]+"' | sort -u
echo; echo "## Projetos Supabase"
g 'https://[a-z0-9]{20}\.supabase\.co' | sort -u

echo; echo "## Firebase / Firestore"
g '(collection|doc)\("[A-Za-z0-9_/-]+"' | sort | uniq -c | sort -rn | head -40

echo; echo "## Autenticação"
g 'auth\.(signIn[A-Za-z]*|signUp|signOut|getSession|getUser|onAuthStateChange|resetPasswordForEmail|verifyOtp|exchangeCodeForSession)' | sort | uniq -c | sort -rn
g 'provider:"[a-z]+"' | sort -u

echo; echo "## Armazenamento no navegador"
g '(localStorage|sessionStorage)\.(setItem|getItem|removeItem)\("[^"]+"' | sort -u

echo; echo "## Bibliotecas e serviços (arquivos com a marca de cada um)"
# Marcas específicas: buscar só o nome ("vue", "d3", "three") acha a palavra em qualquer código grande.
while IFS='|' read -r name rx; do
  [ -z "$name" ] && continue
  c=$(grep -rlE -- "$rx" "$DIR" --include='*.js' --include='*.mjs' 2>/dev/null | wc -l)
  [ "$c" -gt 0 ] && echo "  $name: $c arquivo(s)"
done <<'EOF'
Supabase|supabase\.co|@supabase/|createClient\(.{0,80}supabase
Firebase|firebaseio\.com|firebaseapp\.com|@firebase/
Clerk|clerk\.accounts|@clerk/
Auth0|auth0\.com|@auth0/
Stripe|js\.stripe\.com|loadStripe|checkout\.stripe\.com
Paddle|paddle\.com/|Paddle\.Checkout
Lemon Squeezy|lemonsqueezy\.com
RevenueCat|revenuecat
Sentry|sentry\.io|@sentry/|__SENTRY__
PostHog|posthog\.com|posthog-js
Mixpanel|mixpanel\.com|mixpanel\.init
Amplitude|amplitude\.com|@amplitude/
Umami|umami\.is|data-website-id
Plausible|plausible\.io
Google Analytics|googletagmanager\.com|google-analytics\.com
Intercom|widget\.intercom\.io|Intercom\(
Crisp|crisp\.chat
Mapbox|mapbox-gl|api\.mapbox\.com
MapLibre|maplibre-gl|maplibregl
Leaflet|leaflet|L\.tileLayer
deck.gl|@deck\.gl/|deck\.gl
Cesium|CesiumJS|cesium\.com|Cesium\.Viewer
three.js|THREE\.WebGLRenderer|three\.module|WebGLRenderer\(
Recharts|recharts
Chart.js|chartjs|Chart\.register
D3|d3-(scale|shape|array|geo|selection)
React Router|react-router|createBrowserRouter
Next.js|_next/static|__NEXT_DATA__|next-router
Vite|__vite__|vite/modulepreload
Vue|__VUE__|vue\.runtime|createApp\(
Svelte|SvelteComponent|svelte/internal
Angular|ng-version|@angular/core
i18next|i18next
Lovable|lovable\.dev|lovable-tagger
Vercel|vercel\.live|_vercel/
Netlify|netlify\.app|/\.netlify/
OpenAI|api\.openai\.com|openai\.com/
Anthropic|api\.anthropic\.com|anthropic
Gemini|generativelanguage\.googleapis\.com
H3 (grade hexagonal)|h3-js|latLngToCell|geoToH3
Turf|@turf/
WebAuthn (passkeys)|simplewebauthn|@simplewebauthn/
EOF

echo; echo "## Hosts externos (mais citados)"
g 'https://[a-zA-Z0-9.-]+\.[a-z]{2,}' | sort | uniq -c | sort -rn | grep -vE 'reactjs\.org|react\.dev|w3\.org|mozilla\.org' | head -40
} > "$OUT"
