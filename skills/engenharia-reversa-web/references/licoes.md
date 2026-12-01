# Lições aprendidas usando o Craft Anything em sites reais

Cada item: o que aconteceu e o que fazer.

## Sessão e ferramentas

- **O site aberto some entre chamadas da CLI.** `web_site_open` guarda o navegador na memória da sessão, e cada `craft-anything-cli <ferramenta>` é um processo novo. Rode sequências pelo servidor MCP (`scripts/mcp_drive.py`).
- **Ferramentas que executam código do site pedem consentimento.** Sem `--allow-run` (na CLI ou no `mcp`), a resposta é `consent_required`.
- **Clean room e Deep não se misturam numa sessão.** O modo é escolhido ao iniciar o servidor (`--clean-room` ou `--deep`). Rode duas sessões.
- **Pastas de saída:** `web_site_capture`, `web_page_states_capture` e `web_scripts_save` exigem uma pasta que ainda não existe, dentro de uma pasta que já existe. `plan_steps.py` cria as pastas-pai.
- **Respostas grandes não voltam inteiras.** Acima do limite (8 MB por padrão), a resposta vira um resumo `over_limit` e o registro completo fica no projeto. O id está em `record.evidence_id`, e serve para `web_scripts_save` com `{"kind": "saved", "evidence_id": "…"}`.
- **Screenshot avulso** (`web_page_screenshot_take`) vem em base64 em `result.screenshot.base64`. Use `scripts/decode_screenshots.py`.

## Contagens

- **As capturas cortam.** `web_site_capture` guarda no máximo 400 links e 900 itens de layout. Numa página de catálogo isso deu 126 itens quando eram 191. Para contar, baixe o HTML cru e use `scripts/extract_links.py`.
- **Conte por um elemento que aparece uma vez por item** (por exemplo, o link de download de cada card), não pelo total de links.

## Falsos positivos e negativos nas buscas

- **Nomes curtos aparecem em qualquer código grande:** `h3` é tag de título, `d3`, `vue` e `three` aparecem em nomes de variáveis, `sheets` aparece em `stylesheets`, `segment` aparece em texto comum. Use marcadores específicos (`scan_bundle.sh` já usa).
- **Bibliotecas trazem código de recursos que o app não usa.** O cliente do Supabase inclui código de WebAuthn; isso não quer dizer que o app tem passkeys.
- **Strings da plataforma de criação** (Lovable, por exemplo) aparecem no código de apps diferentes e não dizem nada sobre o app.
- **Antes de dizer que um recurso falta,** procure também pelo texto da interface ("RISK INDEX", "Upgrade") e leia a descrição do projeto. Um índice de risco já existente passou despercebido assim.

## Rotas e código

- **Sites divididos em pedaços só baixam o código da página aberta.** Visite as páginas do menu (`run_analysis.sh URL PASTA /pricing /live …`).
- **Apps num arquivo só** (comum em Vite sem divisão por rota) entregam tudo, inclusive telas logadas e de admin. Isso permite mapear o app sem login, e também é um ponto de atenção de segurança para o dono: a proteção tem de estar no servidor.
- **"Page unavailable" ou redirecionamento para `/auth`** numa rota indica página restrita (admin, plano, recurso desligado). Não dá para saber qual sem o código ou o login.

## Rede e navegador

- **Em ambientes com proxy,** libere o host do site. Erros `ERR_TUNNEL_CONNECTION_FAILED` no console podem ser terceiros bloqueados pelo seu proxy (analytics, CDNs), não falha do site.
- **O Craft Anything procura** `chromium`, `chromium-browser`, `google-chrome` ou `chrome` no PATH. Como root, o Chrome precisa de `--no-sandbox` (um wrapper resolve).
- **WebGL numa tela virtual sem GPU** pode derrubar a página (globo 3D, mapas 3D): a página mostra um erro genérico. No modo headless costuma funcionar; na janela visível, não.
