#!/usr/bin/env bash
# Instala a CLI do Craft Anything (storytold/craft-anything) a partir do código-fonte.
# Uso: install_craft_anything.sh [pasta-de-destino]
# Precisa de Rust 1.97 ou mais novo (rustup update) e de git.
set -euo pipefail

UPSTREAM="https://github.com/storytold/craft-anything"
# Versão testada com esta skill. Troque por outro commit ou branch se quiser outra versão.
PIN="${CRAFT_ANYTHING_PIN:-88b2490892e26f49c9cfb6eb277b7b8819ece885}"
DEST="${1:-$HOME/craft-anything}"

if command -v craft-anything-cli >/dev/null 2>&1; then
  echo "craft-anything-cli já instalado: $(craft-anything-cli --version)"
  exit 0
fi

command -v cargo >/dev/null || { echo "Falta o Rust (cargo). Instale com rustup e rode de novo." >&2; exit 1; }
RUSTV="$(rustc --version | awk '{print $2}')"
echo "Rust encontrado: $RUSTV (mínimo 1.97)"

if [ ! -d "$DEST/.git" ]; then
  git clone "$UPSTREAM" "$DEST"
fi
git -C "$DEST" fetch --depth 1 origin "$PIN" 2>/dev/null || true
git -C "$DEST" checkout -q "$PIN" 2>/dev/null || echo "Aviso: não foi possível fixar o commit $PIN; usando o que foi clonado."

# Dependências git (craft-libs) passam pelo cliente git, que respeita proxies e CAs do sistema.
export CARGO_NET_GIT_FETCH_WITH_CLI=true
cd "$DEST"
cargo build --release --locked -p craft-anything-cli
cargo install --path apps/craft-anything-cli --locked --target-dir target

echo
echo "Instalado: $(command -v craft-anything-cli || echo "$HOME/.cargo/bin/craft-anything-cli")"
"$HOME/.cargo/bin/craft-anything-cli" doctor || true
