# CraftAnything 5.1

Skill do Claude Code para **engenharia reversa de sites e web apps** com o [Craft Anything](https://github.com/storytold/craft-anything), a engine de análise em Rust da storytold.

Dê uma URL e ela devolve: capturas da página em desktop e celular, cores, fontes e layout, as rotas e APIs que o código revela, o backend (tabelas, funções e tempo real do Supabase, Firebase), as bibliotecas usadas, a lista completa de links, o código que o site entrega ao navegador e um relatório. Também serve para **comparar dois sistemas** e montar um plano do que falta em um deles.

Funciona em dois modos do Craft Anything:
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

- Rust 1.97 ou mais novo, git e Python 3.
- Um navegador Chromium ou Google Chrome no PATH.
- A primeira execução compila o Craft Anything (alguns minutos):

```bash
bash skills/engenharia-reversa-web/scripts/install_craft_anything.sh
```

## Usar sem o Claude

```bash
bash skills/engenharia-reversa-web/scripts/run_analysis.sh https://exemplo.com ./analise-exemplo /pricing /login
```

Os caminhos no fim (`/pricing /login`) são páginas extras para visitar. Veja o que cada arquivo de saída contém em [`SKILL.md`](skills/engenharia-reversa-web/SKILL.md).

## Conteúdo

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

Analise sites seus ou o que um site entrega publicamente a qualquer visitante. A skill não testa acesso a dados de outros usuários, não contorna login e nunca pede senha no chat: login é feito por você, numa janela do navegador.

## Créditos e licença

- Craft Anything: © storytold, licença MIT ou Apache-2.0. Este repositório não inclui o código dele; o script de instalação baixa do repositório oficial.
- Esta skill: licença Apache-2.0 (ver [`LICENSE`](LICENSE)).
