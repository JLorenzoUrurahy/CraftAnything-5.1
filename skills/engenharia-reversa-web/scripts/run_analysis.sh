#!/usr/bin/env bash
# Análise completa de um site com o Craft Anything, num comando.
#
# Uso: run_analysis.sh URL PASTA_ANALISE [CAMINHO_EXTRA ...]
#   URL             página inicial (https://…)
#   PASTA_ANALISE   pasta nova onde tudo é gravado
#   CAMINHO_EXTRA   outras páginas para visitar, como /pricing /live (opcional)
#
# Etapas:
#   1. clean room   screenshots 1440/390, tokens de design, layout, menus abertos
#   2. Deep         JavaScript, grafo de módulos, WebMCP, inspeção com o código das páginas
#   3. rotas        cada CAMINHO_EXTRA: inspeção + screenshot
#   4. scripts      salva o código de todas as inspeções em scripts/
#   5. HTML cru     baixa a página inicial completa (sem o limite de 400 links das capturas)
#   6. varredura    scan_bundle.sh (rotas, API, backend, auth, bibliotecas) e extract_links.py
#
# Só analise sites seus ou o que um site entrega publicamente a qualquer visitante.
set -uo pipefail

URL="${1:?informe a URL}"
A="${2:?informe a pasta da análise}"
shift 2
EXTRA=("$@")
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="python3 -I"
mkdir -p "$A"
A="$(cd "$A" && pwd)"
PROJ="$A/projeto.cany"
SERVER=(--all-tools --allow-run --project "$PROJ")

command -v craft-anything-cli >/dev/null || [ -x "$HOME/.cargo/bin/craft-anything-cli" ] || {
  echo "craft-anything-cli não encontrado. Rode antes: $HERE/install_craft_anything.sh" >&2; exit 1; }

echo "== 1/6 clean room"
$PY "$HERE/plan_steps.py" clean "$URL" "$A" > "$A/.passos-clean.json"
$PY "$HERE/mcp_drive.py" "$A/.passos-clean.json" "$A/resultados/clean" -- "${SERVER[@]}" --clean-room

echo "== 2/6 Deep"
$PY "$HERE/plan_steps.py" deep "$URL" "$A" > "$A/.passos-deep.json"
$PY "$HERE/mcp_drive.py" "$A/.passos-deep.json" "$A/resultados/deep" -- "${SERVER[@]}" --deep

if [ "${#EXTRA[@]}" -gt 0 ]; then
  echo "== 3/6 rotas: ${EXTRA[*]}"
  $PY "$HERE/plan_steps.py" routes "$URL" "$A" "${EXTRA[@]}" > "$A/.passos-rotas.json"
  $PY "$HERE/mcp_drive.py" "$A/.passos-rotas.json" "$A/resultados/rotas" -- "${SERVER[@]}" --deep
  $PY "$HERE/decode_screenshots.py" "$A/resultados/rotas" "$A/screenshots" >/dev/null
else
  echo "== 3/6 rotas: nenhuma extra"
fi

echo "== 4/6 salvando scripts"
for d in deep rotas; do
  [ -d "$A/resultados/$d" ] || continue
  $PY "$HERE/plan_steps.py" save "$A/resultados/$d" "$A/scripts/$d" > "$A/.passos-save-$d.json"
  $PY "$HERE/mcp_drive.py" "$A/.passos-save-$d.json" "$A/resultados/save-$d" -- "${SERVER[@]}" --deep
done

echo "== 5/6 HTML completo da página inicial"
mkdir -p "$A/html"
if curl -sS -L -m 60 -A "CraftAnything-dev" "$URL" -o "$A/html/inicial.html"; then
  echo "  $(wc -c < "$A/html/inicial.html") bytes"
else
  echo "  não foi possível baixar (o site pode exigir JavaScript ou bloquear robôs)"
fi

echo "== 6/6 varredura"
bash "$HERE/scan_bundle.sh" "$A/scripts" "$A/varredura-codigo.md"
[ -s "$A/html/inicial.html" ] && $PY "$HERE/extract_links.py" "$A/html/inicial.html" "$URL" "$A/links"

echo
echo "Pronto: $A"
echo "  cleanroom/capture/README.md   design e layout"
echo "  varredura-codigo.md           rotas, API, backend, bibliotecas"
echo "  links/                        todos os links da página inicial"
echo "  scripts/                      o código que o site entrega"
