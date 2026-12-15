# CraftAnything 5.1

Skills do Claude Code. A primeira faz **engenharia reversa de sites e web apps** com o [Craft Anything](https://github.com/storytold/craft-anything), a engine de análise em Rust da storytold. A segunda, o [ArkenBook](#arkenbook-escrever-um-livro-e-imprimir-em-pdf), escreve livros com IA e imprime em PDF.

Dê uma URL à skill de engenharia reversa e ela devolve: capturas da página em desktop e celular, cores, fontes e layout, as rotas e APIs que o código revela, o backend (tabelas, funções e tempo real do Supabase, Firebase), as bibliotecas usadas, a lista completa de links, o código que o site entrega ao navegador e um relatório. Também serve para **comparar dois sistemas** e montar um plano do que falta em um deles.

A engenharia reversa funciona em dois modos do Craft Anything:
- **Clean room:** só o que um visitante vê (screenshots, textos, layout, menus).
- **Deep:** o código que o site entrega ao navegador (JavaScript, módulos, chamadas de rede).

## Instalar no Claude Code

Como plugin, a partir deste repositório:

```
/plugin marketplace add JLorenzoUrurahy/CraftAnything-5.1
/plugin install craftanything@craftanything
```

Ou copie a pasta `skills/engenharia-reversa-web` para `~/.claude/skills/`.

Depois, peça ao Claude algo como "faz engenharia reversa de https://exemplo.com" ou "compara meu sistema com este outro".

## Requisitos

Da skill de engenharia reversa (os do ArkenBook estão na seção dele, mais abaixo):

- Rust 1.97 ou mais novo, git e Python 3.
- Um navegador Chromium ou Google Chrome no PATH.
- A primeira execução compila o Craft Anything (alguns minutos):

```bash
bash skills/engenharia-reversa-web/scripts/install_craft_anything.sh
```

## Usar sem o Claude

A engenharia reversa, direto no terminal:

```bash
bash skills/engenharia-reversa-web/scripts/run_analysis.sh https://exemplo.com ./analise-exemplo /pricing /login
```

Os caminhos no fim (`/pricing /login`) são páginas extras para visitar. Veja o que cada arquivo de saída contém em [`SKILL.md`](skills/engenharia-reversa-web/SKILL.md).

## Conteúdo

Arquivos da skill de engenharia reversa:

| Arquivo | Para que serve |
|---|---|
| `skills/engenharia-reversa-web/SKILL.md` | instruções que o Claude segue |
| `scripts/install_craft_anything.sh` | compila e instala a CLI do Craft Anything numa versão testada |
| `scripts/run_analysis.sh` | análise completa num comando |
| `scripts/mcp_drive.py` | roda várias ferramentas numa sessão do servidor MCP do Craft Anything |
| `scripts/plan_steps.py` | monta as listas de passos (clean room, Deep, páginas extras, salvar scripts) |
| `scripts/scan_bundle.sh` | varre o código: rotas, APIs, backend, autenticação, bibliotecas, hosts |
| `scripts/extract_links.py` | todos os links do HTML completo, sem o limite das capturas |
| `scripts/decode_screenshots.py` | converte os screenshots das respostas em PNG |
| `references/licoes.md` | armadilhas encontradas em sites reais e como evitá-las |

## Uso responsável

Com a skill de engenharia reversa, analise sites seus ou o que um site entrega publicamente a qualquer visitante. Ela não testa acesso a dados de outros usuários, não contorna login e nunca pede senha no chat: login é feito por você, numa janela do navegador.

## ArkenBook: escrever um livro e imprimir em PDF

Skill que escreve um livro capítulo a capítulo com o provedor de IA do próprio usuário (OpenAI, Anthropic ou Google) e o imprime em PDF, para celular, A4, A5 ou 6x9, também para gráfica e Amazon KDP. Cada capítulo é gravado em disco antes do próximo, então um livro que parou no meio continua de onde parou, sem pagar de novo pelo que já está pronto.

A chave de IA é sua: o ArkenBook a lê de uma variável de ambiente `ARKENBOOK_CHAVE_*` (`ARKENBOOK_CHAVE_OPENAI`, `ARKENBOOK_CHAVE_ANTHROPIC` ou `ARKENBOOK_CHAVE_GOOGLE`) e nunca a grava nem a imprime. **Você paga o seu provedor** pelo que ele escreve.

Esta skill é a primeira implementação do motor descrito em [`docs/arkenbook/projeto-arkenbook.md`](docs/arkenbook/projeto-arkenbook.md).

### Requisitos

- Linux, macOS ou WSL (no Windows nativo, a trava de um livro não se solta sozinha depois de uma queda).
- Python 3. Não há pacote Python para instalar.
- Node com o pacote `playwright` e o Chromium dele, só para o PDF:

```bash
npm install -g playwright
npx playwright install chromium
```

### Usar

Copie a pasta `skills/arkenbook` para `~/.claude/skills/` e peça ao Claude algo como "escreve um livro sobre bolos para quem nunca assou". Ele conversa com você sobre o livro antes de gravar qualquer coisa. Sem o Claude, os subcomandos são estes (rode a partir de `skills/arkenbook`):

```bash
python3 -I scripts/arkenbook.py novo PASTA --briefing briefing.md --titulo "Título" --autor "Autor"
python3 -I scripts/arkenbook.py sumario PASTA
python3 -I scripts/arkenbook.py modelos --provedor openai
python3 -I scripts/arkenbook.py escrever PASTA --provedor openai --modelo <modelo>
python3 -I scripts/arkenbook.py status PASTA
python3 -I scripts/arkenbook.py verificar PASTA
python3 -I scripts/arkenbook.py exportar PASTA --pdf
```

O `<modelo>` é um dos nomes que `modelos` lista. O formato do briefing, os códigos de saída e as opções de cada subcomando estão em [`SKILL.md`](skills/arkenbook/SKILL.md).

### Conteúdo

| Arquivo | Para que serve |
|---|---|
| `skills/arkenbook/SKILL.md` | instruções que o Claude segue |
| `scripts/arkenbook.py` | a linha de comando com os sete subcomandos |
| `scripts/briefing.py` | separa o briefing global dos capítulos marcados |
| `scripts/livro.py` | o livro em disco: `livro.json` e um arquivo por capítulo |
| `scripts/provedores.py` | OpenAI, Anthropic e Google, com a chave vinda do ambiente |
| `scripts/continuidade.py` | resumo corrido, ficha de continuidade e o contexto de cada capítulo |
| `scripts/escrever.py` | o laço de escrita capítulo a capítulo, com retomada |
| `scripts/verificar.py` | confere nomes, termos, fios soltos e tamanhos contra a ficha, sem rede |
| `scripts/montar_html.py` | monta o HTML do livro a partir do estilo e do formato |
| `scripts/imprimir.py`, `scripts/imprimir.js` | imprimem o HTML em PDF pelo Chromium |
| `estilos/` | o CSS base e o estilo `editorial-classico`, com suas variações |
| `referencias/prompts.md` | os prompts de resumo e de ficha |
| `tests/` | testes sem rede, inclusive um livro de oito capítulos de ponta a ponta |

## Créditos e licença

- Craft Anything: © storytold, licença MIT ou Apache-2.0. Este repositório não inclui o código dele; o script de instalação baixa do repositório oficial.
- Estas skills: licença Apache-2.0 (ver [`LICENSE`](LICENSE)).
