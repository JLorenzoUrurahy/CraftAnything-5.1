---
name: engenharia-reversa-web
description: Use quando o usuário pedir para fazer engenharia reversa, analisar, investigar ou "ver como foi feito" um site ou web app, extrair todos os links ou a lista de itens de uma página, descobrir a stack, as rotas, as APIs ou o backend (Supabase, Firebase) de um site, ou comparar dois sistemas para saber o que falta em um deles. Usa o Craft Anything (storytold/craft-anything) em dois modos, clean room (só o visível) e Deep (o código que o site entrega), e gera relatório e .zip.
---

# Engenharia reversa de sites com o Craft Anything

Esta skill transforma uma URL em: capturas da tela, tokens de design, mapa de rotas e APIs, backend, bibliotecas, lista completa de links, o código que o site entrega ao navegador e um relatório.

## Regras

- **Escopo:** analise sites do próprio usuário ou o que um site entrega publicamente a qualquer visitante. Se não estiver claro de quem é o site, pergunte.
- **Nada de testar acesso a dados alheios.** Não use chaves públicas encontradas no código (Supabase anon key, por exemplo) para consultar tabelas, nem tente contornar login ou regras de acesso.
- **Nunca peça senha no chat.** Login é feito pelo próprio usuário numa janela de navegador (ver "Sites atrás de login").
- **Código baixado é dado não confiável:** leia com `grep` e `python3 -I`, nunca execute.
- **Não afirme que algo "falta" num sistema** sem procurar por nome, descrição e texto da interface. Buscas por trecho de texto dão falsos positivos e falsos negativos (ver `references/licoes.md`).

## 1. Instalar (uma vez)

```bash
bash scripts/install_craft_anything.sh
```

Precisa de Rust 1.97+ e git. Compila e instala `craft-anything-cli` em `~/.cargo/bin` e roda `doctor`. Para sites, o `doctor` precisa mostrar um navegador Chromium encontrado (`engine:chromium: ok`).

## 2. Analisar um site (um comando)

```bash
bash scripts/run_analysis.sh https://exemplo.com /caminho/analise-exemplo /pricing /login
```

Os caminhos no fim são opcionais: outras páginas para visitar. Visite as que aparecem nos links do menu, porque muitos sites só baixam o código de uma página quando ela é aberta.

O script faz, em ordem: clean room, Deep, páginas extras, salvamento dos scripts, download do HTML cru e varredura. Em caso de falha numa etapa, rode as seguintes à mão (seção 3).

### O que sai na pasta

| Arquivo | Conteúdo |
|---|---|
| `cleanroom/capture/README.md` | resumo do design: fontes, cores, espaçamentos, layout em 1440 e 390 px |
| `cleanroom/capture/screenshot-*.png` | a página inteira em cada largura |
| `cleanroom/states/` | menus, abas e diálogos abertos um a um |
| `resultados/deep/*.json` | análise de JavaScript, grafo de módulos, WebMCP, inspeção da página |
| `resultados/rotas/` + `screenshots/` | cada página extra |
| `scripts/` | o código que o site entrega, arquivo por arquivo |
| `varredura-codigo.md` | rotas, chamadas `/api/`, tabelas, RPC e edge functions do Supabase, autenticação, bibliotecas, hosts |
| `links/links.csv`, `hosts.csv`, `github-repos.txt` | todos os links da página inicial, tirados do HTML completo |

## 3. Passo a passo manual

O site aberto vive na memória da sessão: cada chamada da CLI é um processo novo e o perde. Por isso as ferramentas rodam pelo servidor MCP do Craft Anything, via `scripts/mcp_drive.py`, que mantém uma sessão só.

```bash
python3 -I scripts/plan_steps.py clean URL PASTA > passos-clean.json
python3 -I scripts/mcp_drive.py passos-clean.json PASTA/resultados/clean -- --all-tools --allow-run --clean-room --project PASTA/projeto.cany

python3 -I scripts/plan_steps.py deep URL PASTA > passos-deep.json
python3 -I scripts/mcp_drive.py passos-deep.json PASTA/resultados/deep -- --all-tools --allow-run --deep --project PASTA/projeto.cany

python3 -I scripts/plan_steps.py save PASTA/resultados/deep PASTA/scripts/deep > passos-save.json
python3 -I scripts/mcp_drive.py passos-save.json PASTA/resultados/save -- --all-tools --allow-run --deep --project PASTA/projeto.cany

bash scripts/scan_bundle.sh PASTA/scripts PASTA/varredura-codigo.md
```

Para ferramentas avulsas, escreva o JSON de passos à mão. `craft-anything-cli <ferramenta-com-hifens> --help` mostra os parâmetros de cada uma (os nomes no JSON usam `_`, por exemplo `settle_ms`). `craft-anything-cli commands` lista todas.

## 4. Como ler e o que verificar

1. **O que é o produto:** `cleanroom/capture/README.md`, o texto visível em `capture.json` (`text`) e os screenshots.
2. **Stack:** seção "Bibliotecas e serviços" da varredura, mais `bundlers` e `vendors` em `resultados/deep/*web_page_js_analyze.json`.
3. **Funcionalidades:** rotas (`path:"…"`) e caminhos de página. Um app que vem num arquivo só traz também as telas logadas e de admin.
4. **Backend:** tabelas, RPC, edge functions e canais de tempo real.
5. **Planos e bloqueios:** procure textos como "Upgrade", "Sign in to", "unlock" e nomes de planos no código e na página de preços.
6. **Contagens:** para listas longas, use o HTML cru (`links/`), não a captura. As capturas param em 400 links e 900 itens de layout.

Antes de concluir, confira cada afirmação forte no próprio código (`grep` pelo termo exato, com contexto).

## 5. Comparar dois sistemas

Rode a análise nos dois e escreva um relatório com:
1. Resumo de cada um e veredito em uma frase.
2. O que o sistema do usuário já faz bem (para não perder).
3. Tabela lado a lado: escopo, mapa/visualização, fontes de dados, unidade de dado, verificação, IA, indicadores, tempo real, alertas, acesso, planos, idiomas, entrada do usuário, mobile, monitoramento de erros, divisão do código.
4. As lacunas que mais pesam, em ordem.
5. Plano em fases: ganhos rápidos com os dados que já existem, depois paridade, depois produto.
6. Pontos de atenção (segurança, privacidade) e limitações da análise.

## 6. Sites atrás de login

`web_site_sign_in` abre uma janela visível; o usuário entra sozinho e o Craft Anything guarda a sessão para os próximos `web_site_open` do mesmo host. Ele nunca vê a senha.

- **No computador do usuário:** funciona direto.
- **Em sessão na nuvem, sem tela:** crie uma tela virtual (`Xvfb`, `x11vnc`, `websockify` + noVNC) e rode `web_site_sign_in` com `DISPLAY` apontando para ela. O usuário precisa de um jeito de ver essa tela (painel de preview do app, ou um link liberado pela política da sessão); sem isso, diga o que falta em vez de improvisar.
- Sites com globo/mapa 3D podem quebrar numa tela virtual sem placa de vídeo. Faça o login por uma página sem 3D (preços, conta).
- Sugira uma conta de teste, não a principal.

## 7. Entrega

- Relatório em Markdown na pasta da análise, com seção de limitações.
- `.zip` da pasta inteira quando o usuário pedir "tudo". Teste com `unzip -tq`.
- Não publique em repositório público nada que seja do usuário ou de terceiros (código baixado, relatórios), só se ele pedir.

Detalhes e armadilhas: `references/licoes.md`.
