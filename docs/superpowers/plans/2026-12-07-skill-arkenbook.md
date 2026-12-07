# Skill ArkenBook — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Uma skill do Claude Code que transforma um briefing num livro escrito capítulo a capítulo com coerência preservada, diagramado em CSS e impresso em PDF com texto de verdade.

**Architecture:** A skill é a primeira implementação do motor da seção 9 do projeto, rodando local com as chaves do usuário — não um cliente da API, que ainda não existe. Scripts em Python (só biblioteca padrão) fazem o trabalho determinístico: estado do livro em disco, laço de capítulos, resumo corrido e ficha de continuidade, montagem do HTML. A impressão é um script Node que chama o Chromium do Playwright. O Claude lê o SKILL.md e orquestra: conversa a personalização, roda os scripts e mostra o progresso.

**Tech Stack:** Python 3 (stdlib: `urllib.request`, `json`, `dataclasses`, `pathlib`), pytest, Node + Playwright (Chromium já instalado), CSS Paged Media.

**Spec:** `docs/arkenbook/projeto-arkenbook.md`

## Global Constraints

- O livro vive em disco, legível e versionável em git: `livro.json` com metadados e a lista de capítulos; o texto de cada capítulo em `capitulos/NN-slug.md`. Nunca o texto dentro do JSON.
- Python usa **só biblioteca padrão**. Nenhuma dependência instalável para o motor.
- Chaves de IA vêm de variável de ambiente (`ARKENBOOK_CHAVE_<PROVEDOR>`), nunca de arquivo no projeto nem de argumento de linha de comando.
- Nenhum script executa conteúdo baixado ou gerado. Texto de modelo é dado.
- Código, nomes de função, mensagens e comentários em português, como o resto do repositório.
- O que entra no contexto do capítulo N+1 tem tamanho constante: briefing, prompt do capítulo, resumo corrido, ficha, sumário e a cauda do capítulo anterior (projeto, 9.3).
- Resumo corrido entre 400 e 800 palavras (projeto, 9.2).
- PDF impresso com `preferCSSPageSize: true`, `printBackground: true` e mídia `print`.
- Pasta da skill: `skills/arkenbook/`. Quando o repositório ArkenBook existir, ela muda de casa junto com `docs/arkenbook/`.

## Review Focus

1. **A IA devolve a ficha de continuidade em JSON malformado** (cercado por crase, com texto antes, ou cortado). Acontece mais cedo ou mais tarde com qualquer modelo; o livro não pode parar por isso. Esperado: a ficha anterior é mantida, o capítulo continua `pronto`, e fica registrado que a ficha não atualizou. → Task 4.
2. **A chamada à IA falha no meio do livro** (rede caiu, 429, chave inválida). Esperado: os capítulos já escritos permanecem `pronto` em disco, o que falhou vira `erro` com a mensagem, e rodar de novo retoma sem reescrever nada. → Task 5.
3. **O texto do capítulo contém `<`, `&` ou `>`**. Esperado: aparecem como caracteres no PDF, não quebram o HTML nem somem. → Task 6.
4. **Marcadores de capítulo repetidos ou fora de ordem** (`#CAP1`, `#CAP3`, `#CAP1`). Esperado: a ordem do texto manda, a numeração do marcador é ignorada, e nenhum capítulo é descartado em silêncio. → Task 2.
5. **O modelo devolve capítulo vazio ou só espaços.** Esperado: não é salvo como `pronto`; vira `erro`, para a retomada poder refazer. → Task 5.

---

### Task 1: Modelo do livro em disco

**Files:**
- Create: `skills/arkenbook/scripts/livro.py`
- Test: `skills/arkenbook/tests/test_livro.py`

**Interfaces:**
- Consumes: nada.
- Produces: `Capitulo` (dataclass: `numero: int`, `titulo: str`, `prompt: str`, `estado: str`, `texto: str = ""`, `erro: str = ""`), com `estado` em `{"pendente", "escrevendo", "pronto", "erro"}`; `Livro` (dataclass: `titulo: str`, `autor: str`, `idioma: str`, `estilo: str`, `formato: str`, `briefing: str`, `capitulos: list[Capitulo]`); `carregar(pasta: Path) -> Livro`; `salvar(livro: Livro, pasta: Path) -> None`; `caminho_capitulo(capitulo: Capitulo, pasta: Path) -> Path`.

- [ ] **Step 1: Write the failing tests**

```python
def test_salvar_grava_texto_em_markdown_e_nao_no_json(tmp_path):
    livro = Livro("T", "A", "pt", "editorial-classico", "6x9", "briefing",
                  [Capitulo(1, "Começo", "escreva o começo", "pronto", "Era uma vez.")])
    salvar(livro, tmp_path)
    assert "Era uma vez." not in (tmp_path / "livro.json").read_text(encoding="utf-8")
    assert "Era uma vez." in (tmp_path / "capitulos" / "01-comeco.md").read_text(encoding="utf-8")

def test_carregar_devolve_o_que_salvar_gravou(tmp_path):
    original = Livro("T", "A", "pt", "editorial-classico", "6x9", "b",
                     [Capitulo(1, "Um", "p1", "pronto", "texto um"),
                      Capitulo(2, "Dois", "p2", "pendente")])
    salvar(original, tmp_path)
    assert carregar(tmp_path) == original

def test_slug_tira_acento_e_pontuacao():
    assert caminho_capitulo(Capitulo(3, "Ação & Reação!", "p", "pendente"), Path("/x")).name == "03-acao-reacao.md"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest skills/arkenbook/tests/test_livro.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'livro'`

- [ ] **Step 3: Implement `livro.py`**

Dataclasses com `__eq__` automático. `salvar` grava `livro.json` com `ensure_ascii=False, indent=2` e o campo `texto` omitido de cada capítulo; `carregar` relê o texto do `.md` correspondente, devolvendo `""` quando o arquivo não existe. O slug: minúsculas, acentos removidos via `unicodedata.normalize("NFKD")`, tudo que não for letra ou dígito vira hífen, hifens repetidos colapsam, hifens das pontas somem.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest skills/arkenbook/tests/test_livro.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add skills/arkenbook/
git commit -m "feat(arkenbook): modelo do livro em disco"
```

---

### Task 2: Parser do briefing com marcador de capítulo

**Files:**
- Create: `skills/arkenbook/scripts/briefing.py`
- Test: `skills/arkenbook/tests/test_briefing.py`

**Interfaces:**
- Consumes: nada.
- Produces: `separar(texto: str) -> tuple[str, list[tuple[str, str]]]` — devolve `(briefing_global, [(titulo, prompt), ...])`. Sem marcador nenhum, devolve `(texto, [])`.

Marcadores aceitos, sozinhos numa linha, maiúscula ou minúscula indiferente (projeto, 10.1): `#CAP<n>`, `#CAP <n>`, `#CAPITULO <n>`, `#CAPÍTULO <n>`, `#CHAPTER <n>`, `##`, `---`. O resto da linha do marcador é o título; vazio vira `"Capítulo <n>"` com `<n>` sendo a posição na ordem do texto.

- [ ] **Step 1: Write the failing tests**

```python
def test_sem_marcador_tudo_vira_briefing():
    assert separar("um livro sobre bolos") == ("um livro sobre bolos", [])

def test_texto_antes_do_primeiro_marcador_vira_briefing():
    g, caps = separar("tom leve\n#CAP1 Massas\nfale de massas\n#CAP2 Recheios\nfale de recheios")
    assert g == "tom leve"
    assert caps == [("Massas", "fale de massas"), ("Recheios", "fale de recheios")]

def test_aceita_todas_as_formas_de_marcador():
    _, caps = separar("#CAPITULO 1 A\na\n#capítulo 2 B\nb\n#Chapter 3 C\nc\n##\nd\n---\ne")
    assert [t for t, _ in caps] == ["A", "B", "C", "Capítulo 4", "Capítulo 5"]

def test_numeracao_repetida_ou_fora_de_ordem_nao_descarta_capitulo():  # Review Focus 4
    _, caps = separar("#CAP1 A\na\n#CAP3 B\nb\n#CAP1 C\nc")
    assert [t for t, _ in caps] == ["A", "B", "C"]

def test_marcador_no_meio_da_linha_nao_conta():
    g, caps = separar("use o marcador #CAP1 para separar")
    assert caps == [] and g == "use o marcador #CAP1 para separar"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest skills/arkenbook/tests/test_briefing.py -v`
Expected: FAIL com `ModuleNotFoundError`

- [ ] **Step 3: Implement `separar` em `briefing.py`**

Uma regex de linha inteira com `re.MULTILINE`, ancorada em `^` e `$`. A numeração que aparece no marcador é lida e descartada: a ordem é a do texto.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest skills/arkenbook/tests/test_briefing.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add skills/arkenbook/
git commit -m "feat(arkenbook): parser do briefing com marcador de capitulo"
```

---

### Task 3: Adaptadores de provedor

**Files:**
- Create: `skills/arkenbook/scripts/provedores.py`
- Test: `skills/arkenbook/tests/test_provedores.py`

**Interfaces:**
- Consumes: nada.
- Produces: `criar(nome: str) -> Provedor` com `nome` em `{"openai", "anthropic", "google"}`, lendo a chave de `ARKENBOOK_CHAVE_OPENAI`, `ARKENBOOK_CHAVE_ANTHROPIC` ou `ARKENBOOK_CHAVE_GOOGLE` e levantando `ChaveAusente` quando não houver; `Provedor.gerar(modelo: str, mensagens: list[dict], max_tokens: int) -> str` onde cada mensagem é `{"papel": "sistema"|"usuario", "texto": str}`; `Provedor.listar_modelos() -> list[str]`; exceções `ChaveAusente(Exception)` e `FalhaDoProvedor(Exception)`.

Cada adaptador traduz o formato neutro de mensagens para o do seu provedor e volta só com o texto. Nenhum teste faz chamada de rede: a função que de fato abre a conexão é `_pedir(url, corpo, cabecalhos) -> dict`, e os testes a substituem.

- [ ] **Step 1: Write the failing tests**

```python
MSGS = [{"papel": "sistema", "texto": "seja breve"}, {"papel": "usuario", "texto": "oi"}]

def espiar(monkeypatch, resposta):
    """Troca _pedir por um espião e devolve o dict com url, corpo e cabeçalhos."""
    visto = {}
    def falso(url, corpo, cabecalhos):
        visto.update(url=url, corpo=corpo, cabecalhos=cabecalhos)
        return resposta
    monkeypatch.setattr(provedores, "_pedir", falso)
    return visto

def test_openai_manda_bearer_no_authorization(monkeypatch):
    monkeypatch.setenv("ARKENBOOK_CHAVE_OPENAI", "k1")
    visto = espiar(monkeypatch, {"choices": [{"message": {"content": "era uma vez"}}]})
    assert criar("openai").gerar("gpt-x", MSGS, 100) == "era uma vez"
    assert visto["cabecalhos"]["Authorization"] == "Bearer k1"

def test_anthropic_manda_x_api_key_e_tira_o_sistema_de_messages(monkeypatch):
    monkeypatch.setenv("ARKENBOOK_CHAVE_ANTHROPIC", "k2")
    visto = espiar(monkeypatch, {"content": [{"text": "era uma vez"}]})
    assert criar("anthropic").gerar("claude-x", MSGS, 100) == "era uma vez"
    assert visto["cabecalhos"]["x-api-key"] == "k2"
    assert visto["corpo"]["system"] == "seja breve"
    assert [m["role"] for m in visto["corpo"]["messages"]] == ["user"]

def test_google_poe_a_chave_na_url_e_nao_no_cabecalho(monkeypatch):
    monkeypatch.setenv("ARKENBOOK_CHAVE_GOOGLE", "k3")
    visto = espiar(monkeypatch, {"candidates": [{"content": {"parts": [{"text": "era uma vez"}]}}]})
    assert criar("google").gerar("gemini-x", MSGS, 100) == "era uma vez"
    assert "k3" in visto["url"]
    assert not any("k3" in str(v) for v in visto["cabecalhos"].values())

def test_chave_ausente_levanta_ChaveAusente(monkeypatch):
    monkeypatch.delenv("ARKENBOOK_CHAVE_OPENAI", raising=False)
    with pytest.raises(ChaveAusente):
        criar("openai")

def test_erro_http_vira_FalhaDoProvedor_com_o_status_e_sem_a_chave(monkeypatch):
    monkeypatch.setenv("ARKENBOOK_CHAVE_OPENAI", "segredo")
    def explode(url, corpo, cabecalhos):
        raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
    monkeypatch.setattr(provedores, "_pedir", explode)
    with pytest.raises(FalhaDoProvedor) as e:
        criar("openai").gerar("gpt-x", MSGS, 100)
    assert "429" in str(e.value) and "segredo" not in str(e.value)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest skills/arkenbook/tests/test_provedores.py -v`
Expected: FAIL com `ModuleNotFoundError`

- [ ] **Step 3: Implement `provedores.py`**

Três classes com a mesma interface, uma função `_pedir` compartilhada usando `urllib.request`. Endpoints: `https://api.openai.com/v1/chat/completions` e `/v1/models`; `https://api.anthropic.com/v1/messages` com `anthropic-version: 2023-06-01` e `/v1/models`; `https://generativelanguage.googleapis.com/v1beta/models/<modelo>:generateContent` e `/v1beta/models`. Nunca escrever a chave em log ou em mensagem de exceção.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest skills/arkenbook/tests/test_provedores.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add skills/arkenbook/
git commit -m "feat(arkenbook): adaptadores de OpenAI, Anthropic e Google"
```

---

### Task 4: Continuidade — ficha, resumo corrido e montagem do contexto

**Files:**
- Create: `skills/arkenbook/scripts/continuidade.py`
- Test: `skills/arkenbook/tests/test_continuidade.py`

**Interfaces:**
- Consumes: `Livro`, `Capitulo` da Task 1.
- Produces: `Ficha` (dataclass com `personagens: dict[str, str]`, `lugares: dict[str, str]`, `termos: dict[str, str]`, `fatos: list[str]`, `estilo: dict[str, str]`, `pendencias: list[str]`, todos com `field(default_factory=...)`); `ler_ficha(bruto: str, anterior: Ficha) -> tuple[Ficha, str]` devolvendo `(ficha, aviso)` com `aviso` vazio em caso de sucesso; `cauda(texto: str, palavras: int = 200) -> str`; `montar_mensagens(livro: Livro, numero: int, resumo: str, ficha: Ficha) -> list[dict]`; `mensagens_de_resumo(resumo_atual: str, texto_novo: str) -> list[dict]`; `mensagens_de_ficha(ficha: Ficha, texto_novo: str) -> list[dict]`.

`montar_mensagens` monta, nesta ordem (projeto, 9.3): briefing global, sumário completo da obra, resumo corrido, ficha serializada, cauda do capítulo anterior, prompt do capítulo pedido.

- [ ] **Step 1: Write the failing tests**

```python
def test_montar_mensagens_traz_os_seis_pedacos_do_projeto_9_3():
    msgs = montar_mensagens(livro, 3, "resumo ate aqui", ficha)
    junto = "\n".join(m["texto"] for m in msgs)
    for pedaco in [livro.briefing, "resumo ate aqui", livro.capitulos[2].prompt,
                   livro.capitulos[0].titulo, "Marina"]:
        assert pedaco in junto
    assert cauda(livro.capitulos[1].texto) in junto

def test_tamanho_do_contexto_nao_cresce_com_o_numero_de_capitulos():
    curto = sum(len(m["texto"]) for m in montar_mensagens(livro_de_5, 5, resumo, ficha))
    longo = sum(len(m["texto"]) for m in montar_mensagens(livro_de_60, 5, resumo, ficha))
    assert longo - curto < 4000   # só o sumário cresce, e devagar

def test_ler_ficha_aceita_json_cercado_de_crase_e_de_conversa():  # Review Focus 1
    bruto = 'Claro! Aqui está:\n```json\n{"fatos": ["a torre caiu"]}\n```\nEspero ter ajudado.'
    nova, aviso = ler_ficha(bruto, Ficha())
    assert nova.fatos == ["a torre caiu"] and aviso == ""

def test_ler_ficha_com_json_quebrado_mantem_a_anterior_e_avisa():  # Review Focus 1
    anterior = Ficha(fatos=["a torre caiu"])
    nova, aviso = ler_ficha("{isso nao e json", anterior)
    assert nova == anterior and aviso != ""

def test_ler_ficha_soma_e_nao_apaga_o_que_ja_existia():
    anterior = Ficha(personagens={"Marina": "a capitã"}, fatos=["a torre caiu"])
    nova, _ = ler_ficha('{"personagens": {"Rui": "o irmão"}}', anterior)
    assert nova.personagens == {"Marina": "a capitã", "Rui": "o irmão"}
    assert nova.fatos == ["a torre caiu"]

def test_cauda_devolve_as_ultimas_palavras_inteiras():
    assert cauda("um dois tres quatro cinco", palavras=2) == "quatro cinco"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest skills/arkenbook/tests/test_continuidade.py -v`
Expected: FAIL com `ModuleNotFoundError`

- [ ] **Step 3: Implement `continuidade.py`**

`ler_ficha` tenta `json.loads` no texto inteiro; falhando, extrai o maior trecho entre a primeira `{` e a última `}` e tenta de novo; falhando ainda, devolve a ficha anterior com aviso. A soma é por campo: dicionários atualizam chaves, listas concatenam sem repetir, `estilo` atualiza chaves. Os prompts de resumo e de ficha ficam em `skills/arkenbook/referencias/prompts.md` e são lidos de lá, não embutidos no código — é o arquivo que o usuário avançado vai querer editar.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest skills/arkenbook/tests/test_continuidade.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add skills/arkenbook/
git commit -m "feat(arkenbook): ficha de continuidade, resumo corrido e contexto constante"
```

---

### Task 5: Laço de escrita com retomada

**Files:**
- Create: `skills/arkenbook/scripts/escrever.py`
- Test: `skills/arkenbook/tests/test_escrever.py`

**Interfaces:**
- Consumes: Tasks 1, 3, 4.
- Produces: `escrever_livro(pasta: Path, provedor, modelo: str, ao_progredir=None) -> None`, que percorre os capítulos cujo `estado` não é `"pronto"` e, para cada um: monta as mensagens, chama `provedor.gerar`, grava o texto, reescreve o resumo corrido, atualiza a ficha e salva tudo antes de seguir (projeto, 9.4). `ao_progredir(numero: int, total: int, estado: str) -> None` é chamado ao fim de cada capítulo. O resumo e a ficha moram em `continuidade.json` na pasta do livro.

- [ ] **Step 1: Write the failing tests**

```python
def test_grava_cada_capitulo_antes_de_comecar_o_proximo(tmp_path):
    vistos = []
    class Conferente:
        def gerar(self, modelo, mensagens, max_tokens):
            vistos.append(sorted(q.name for q in (tmp_path / "capitulos").glob("*.md")))
            return "texto do capitulo"
    escrever_livro(tmp_path, Conferente(), "m")
    assert vistos[0] == [] and vistos[1] == ["01-um.md"] and vistos[2] == ["01-um.md", "02-dois.md"]

def test_falha_no_meio_preserva_os_anteriores_e_marca_so_o_que_falhou(tmp_path):  # Review Focus 2
    escrever_livro(tmp_path, provedor_que_falha_no_3, "m")
    livro = carregar(tmp_path)
    assert [c.estado for c in livro.capitulos] == ["pronto", "pronto", "erro", "pendente"]
    assert "429" in livro.capitulos[2].erro

def test_rodar_de_novo_retoma_e_nao_reescreve_o_que_ja_estava_pronto(tmp_path):  # Review Focus 2
    escrever_livro(tmp_path, provedor_que_falha_no_3, "m")
    contador = ContadorDeChamadas(provedor_bom)
    escrever_livro(tmp_path, contador, "m")
    assert contador.capitulos_escritos == [3, 4]

def test_capitulo_vazio_ou_so_espacos_vira_erro_e_nao_pronto(tmp_path):  # Review Focus 5
    escrever_livro(tmp_path, provedor_que_devolve("   \n  "), "m")
    assert carregar(tmp_path).capitulos[0].estado == "erro"

def test_ficha_malformada_nao_derruba_o_capitulo(tmp_path):  # Review Focus 1
    escrever_livro(tmp_path, provedor_com_ficha_quebrada, "m")
    assert carregar(tmp_path).capitulos[0].estado == "pronto"

def test_ao_progredir_e_chamado_uma_vez_por_capitulo(tmp_path):
    chamadas = []
    escrever_livro(tmp_path, provedor_bom, "m", ao_progredir=lambda n, t, e: chamadas.append((n, t, e)))
    assert chamadas == [(1, 4, "pronto"), (2, 4, "pronto"), (3, 4, "pronto"), (4, 4, "pronto")]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest skills/arkenbook/tests/test_escrever.py -v`
Expected: FAIL com `ModuleNotFoundError`

- [ ] **Step 3: Implement `escrever_livro` em `escrever.py`**

Ordem por capítulo: `escrevendo` → gerar → validar não-vazio → gravar texto e `pronto` → resumo → ficha → `salvar`. `FalhaDoProvedor` ao gerar o capítulo marca `erro` com a mensagem e **interrompe o laço** (o capítulo seguinte depende deste); falha ao resumir ou ao atualizar a ficha não derruba nada e segue com o valor anterior.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest skills/arkenbook/tests/test_escrever.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add skills/arkenbook/
git commit -m "feat(arkenbook): laco de escrita capitulo a capitulo com retomada"
```

---

### Task 6: HTML do livro e a primeira família de estilo

**Files:**
- Create: `skills/arkenbook/scripts/montar_html.py`
- Create: `skills/arkenbook/estilos/base.css`
- Create: `skills/arkenbook/estilos/editorial-classico/familia.css`
- Create: `skills/arkenbook/estilos/editorial-classico/variacoes.json`
- Test: `skills/arkenbook/tests/test_montar_html.py`

**Interfaces:**
- Consumes: `Livro` da Task 1.
- Produces: `montar(livro: Livro, estilo: str, variacao: str, pasta_estilos: Path) -> str` devolvendo o HTML completo em uma string; `FORMATOS: dict[str, tuple[str, str]]` mapeando `"celular" | "a4" | "a5" | "6x9"` para `(largura, altura)` em milímetros.

`base.css` traz o `@page` com `size`, margens, medianiz em `@page :left`/`:right`, `@top-center` com o título corrente, `@bottom-center` com `counter(page)`, `orphans: 3`, `widows: 3`, `hyphens: auto` e `.capitulo { break-before: recto }` (projeto, seção 16). `familia.css` traz o desenho; `variacoes.json` traz os cinco conjuntos de variáveis `--fonte-titulo`, `--fonte-corpo`, as quatro cores, `--escala` e `--densidade` (projeto, 15.1).

- [ ] **Step 1: Write the failing tests**

```python
ESTILOS = Path(__file__).parent.parent / "estilos"   # a pasta de estilos da skill

def test_caracteres_de_html_no_texto_viram_entidade_e_nao_tag():  # Review Focus 3
    livro.capitulos[0].texto = "a < b & c > d <script>"
    html = montar(livro, "editorial-classico", "pergaminho", ESTILOS)
    assert "<script>" not in html and "&lt;script&gt;" in html

def test_markdown_do_capitulo_vira_paragrafo_e_subtitulo():
    livro.capitulos[0].texto = "## Parte\n\num\n\ndois"
    html = montar(...)
    assert "<h2>Parte</h2>" in html and html.count("<p>") == 2

def test_sumario_lista_todos_os_capitulos_na_ordem():
    html = montar(livro_de_3, "editorial-classico", "pergaminho", ESTILOS)
    sumario = html[html.index('class="sumario"'):html.index('class="capitulo"')]
    assert [c.titulo for c in livro_de_3.capitulos] == re.findall(r"<li>(.*?)</li>", sumario)

def test_formato_escolhido_entra_no_tamanho_da_pagina():
    assert "152.4mm 228.6mm" in montar(livro_6x9, "editorial-classico", "pergaminho", ESTILOS)
    assert "210mm 297mm" in montar(livro_a4, "editorial-classico", "pergaminho", ESTILOS)

def test_variacao_injeta_as_variaveis_do_variacoes_json():
    html = montar(livro, "editorial-classico", "pergaminho", ESTILOS)
    for var in ["--fonte-titulo", "--fonte-corpo", "--cor-fundo", "--cor-texto",
                "--cor-destaque", "--cor-apoio", "--escala", "--densidade"]:
        assert var + ":" in html

def test_capitulo_nao_pronto_fica_de_fora():
    livro.capitulos[1].estado = "erro"
    html = montar(livro, "editorial-classico", "pergaminho", ESTILOS)
    assert livro.capitulos[0].titulo in html and livro.capitulos[1].titulo not in html
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest skills/arkenbook/tests/test_montar_html.py -v`
Expected: FAIL com `ModuleNotFoundError`

- [ ] **Step 3: Implement `montar_html.py` e os três arquivos de estilo**

Escapar com `html.escape` **antes** de converter o markdown. O markdown aceito é o mínimo que o motor produz: `##` vira `<h2>`, linha em branco separa `<p>`, `**` vira `<strong>`, `*` vira `<em>`. O CSS vai embutido em `<style>`, para o HTML ser um arquivo só que o usuário pode abrir no navegador e conferir antes de imprimir.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest skills/arkenbook/tests/test_montar_html.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add skills/arkenbook/
git commit -m "feat(arkenbook): HTML do livro e familia editorial classico"
```

---

### Task 7: Impressão em PDF pelo Chromium

**Files:**
- Create: `skills/arkenbook/scripts/imprimir.js`
- Create: `skills/arkenbook/scripts/imprimir.py`
- Test: `skills/arkenbook/tests/test_imprimir.py`

**Interfaces:**
- Consumes: o HTML da Task 6.
- Produces: `imprimir_pdf(html: str, destino: Path) -> None`, que grava o HTML num arquivo temporário e chama `node imprimir.js <html> <pdf>`; levanta `FalhaNaImpressao(Exception)` quando o Node sai com erro, com o stderr na mensagem.

`imprimir.js` abre o Chromium do Playwright, carrega o arquivo, aplica `emulateMedia({media: 'print'})` e chama `page.pdf({path, preferCSSPageSize: true, printBackground: true})`.

- [ ] **Step 1: Write the failing test**

```python
def test_pdf_sai_com_texto_de_verdade_e_nao_imagem(tmp_path):
    destino = tmp_path / "livro.pdf"
    imprimir_pdf("<style>@page{size:152.4mm 228.6mm}</style><h1>Capítulo um</h1><p>corpo</p>", destino)
    bruto = destino.read_bytes()
    assert bruto.startswith(b"%PDF-") and b"/Font" in bruto

def test_node_falhando_vira_FalhaNaImpressao(tmp_path, monkeypatch):
    monkeypatch.setattr(imprimir, "_rodar_node",
                        lambda *a: subprocess.CompletedProcess(a, 1, "", "chromium nao encontrado"))
    with pytest.raises(FalhaNaImpressao) as e:
        imprimir_pdf("<h1>x</h1>", tmp_path / "x.pdf")
    assert "chromium nao encontrado" in str(e.value)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest skills/arkenbook/tests/test_imprimir.py -v`
Expected: FAIL com `ModuleNotFoundError`

- [ ] **Step 3: Implement `imprimir.js` e `imprimir.py`**

`chromium.launch()` sem opções; se o ambiente tiver `PLAYWRIGHT_CHROMIUM`, usar como `executablePath`. `subprocess.run` com `check=False`, lendo o código de saída.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest skills/arkenbook/tests/test_imprimir.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add skills/arkenbook/
git commit -m "feat(arkenbook): impressao em PDF pelo Chromium"
```

---

### Task 8: Linha de comando e SKILL.md

**Files:**
- Create: `skills/arkenbook/scripts/arkenbook.py`
- Create: `skills/arkenbook/SKILL.md`
- Create: `skills/arkenbook/referencias/prompts.md`
- Test: `skills/arkenbook/tests/test_cli.py`

**Interfaces:**
- Consumes: Tasks 1 a 7.
- Produces: `python3 -I scripts/arkenbook.py <subcomando>` com `novo`, `sumario`, `escrever`, `status` e `exportar`.

| Subcomando | Faz |
|---|---|
| `novo PASTA --briefing ARQ --titulo T --autor A --estilo E --formato F` | roda o parser da Task 2 e cria o `livro.json`; sem marcador, grava zero capítulos e avisa que falta o sumário |
| `sumario PASTA` | mostra a lista de capítulos com estado, ou escreve a lista a partir do `--de ARQ` |
| `escrever PASTA --provedor P --modelo M` | roda o laço da Task 5, imprimindo `capítulo N de T` a cada um |
| `status PASTA` | quantos prontos, quantos pendentes, quais com erro e a mensagem |
| `exportar PASTA --pdf [--variacao V]` | monta o HTML e imprime |

O `SKILL.md` segue o molde de `skills/engenharia-reversa-web/SKILL.md`: frontmatter com `name: arkenbook` e um `description` que dispare em pedidos de escrever livro, eBook, capítulos ou gerar PDF de livro; regras de escopo; instalação; os cinco subcomandos; e a seção que diz ao Claude para **conversar a personalização antes de rodar o `novo`** (projeto, seção 11), mostrando ao usuário o que entendeu de cada campo antes de gravar.

- [ ] **Step 1: Write the failing tests**

```python
def rodar(*args):
    """Chama o main do arkenbook.py e devolve o código de saída."""

def test_novo_cria_livro_json_com_os_capitulos_do_briefing(tmp_path):
    (tmp_path / "b.md").write_text("tom leve\n#CAP1 Um\na\n#CAP2 Dois\nb", encoding="utf-8")
    assert rodar("novo", str(tmp_path), "--briefing", str(tmp_path / "b.md"),
                 "--titulo", "T", "--autor", "A") == 0
    livro = carregar(tmp_path)
    assert livro.briefing == "tom leve"
    assert [c.titulo for c in livro.capitulos] == ["Um", "Dois"]

def test_novo_sem_marcador_avisa_que_falta_sumario(tmp_path, capsys):
    (tmp_path / "b.md").write_text("um livro sobre bolos", encoding="utf-8")
    rodar("novo", str(tmp_path), "--briefing", str(tmp_path / "b.md"), "--titulo", "T", "--autor", "A")
    assert carregar(tmp_path).capitulos == []
    assert "sumario" in capsys.readouterr().out.lower()

def test_status_mostra_a_mensagem_de_erro_do_capitulo_que_falhou(tmp_path, capsys):
    livro = carregar(tmp_path)
    livro.capitulos[0].estado, livro.capitulos[0].erro = "erro", "429 do provedor"
    salvar(livro, tmp_path)
    rodar("status", str(tmp_path))
    assert "429 do provedor" in capsys.readouterr().out

def test_erro_de_uso_sai_com_codigo_2(tmp_path):
    assert rodar("novo", str(tmp_path), "--briefing", str(tmp_path / "nao-existe.md")) == 2

def test_exportar_pdf_gera_o_arquivo(tmp_path):
    assert rodar("exportar", str(tmp_path), "--pdf") == 0
    assert (tmp_path / "livro.pdf").read_bytes().startswith(b"%PDF-")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest skills/arkenbook/tests/test_cli.py -v`
Expected: FAIL com `ModuleNotFoundError`

- [ ] **Step 3: Implement `arkenbook.py`, `SKILL.md` e `prompts.md`**

`argparse` com subparsers. Toda saída em português. Erro de usuário sai com código 2 e mensagem de uma linha; erro de provedor, código 1.

- [ ] **Step 4: Run the whole suite**

Run: `python3 -m pytest skills/arkenbook/tests/ -v`
Expected: PASS, todos

- [ ] **Step 5: Commit**

```bash
git add skills/arkenbook/
git commit -m "feat(arkenbook): linha de comando e SKILL.md"
```

---

### Task 9: Verificação de coerência

Esta é a checagem automática da seção 9.7 do projeto, e é o motivo de a skill
existir antes do webapp: sem ela não há como dizer se o motor funciona.

**Files:**
- Create: `skills/arkenbook/scripts/verificar.py`
- Test: `skills/arkenbook/tests/test_verificar.py`

**Interfaces:**
- Consumes: `Livro` (Task 1), `Ficha` (Task 4).
- Produces: `@dataclass Achado(tipo: str, capitulo: int, detalhe: str)`; `verificar(livro: Livro, ficha: Ficha) -> list[Achado]`, com `tipo` em `{"nome-fora-da-ficha", "termo-grafado-diferente", "pendencia-aberta", "tamanho-fora-do-alvo"}`.

A contradição de fato, que no projeto é feita por uma chamada curta de IA, fica
de fora desta task: aqui mora só o que se verifica sem rede. Os quatro achados
mecânicos já pegam a anti-meta declarada — personagem que muda de nome.

- [ ] **Step 1: Write the failing tests**

```python
def test_nome_proprio_que_nao_esta_na_ficha_vira_achado():
    livro.capitulos[2].texto = "Marina olhou para Teodoro."
    ficha = Ficha(personagens={"Marina": "a capitã"})
    assert Achado("nome-fora-da-ficha", 3, "Teodoro") in verificar(livro, ficha)

def test_termo_grafado_diferente_do_que_a_ficha_fixou():
    livro.capitulos[1].texto = "atravessaram o Vale Cinza"
    ficha = Ficha(termos={"Vale-Cinza": "o desfiladeiro ao norte"})
    assert any(a.tipo == "termo-grafado-diferente" for a in verificar(livro, ficha))

def test_pendencia_que_atravessa_o_livro_todo_sem_fechar():
    ficha = Ficha(pendencias=["dizer quem matou o rei"])
    achados = verificar(livro_completo_sem_resposta, ficha)
    assert any(a.tipo == "pendencia-aberta" for a in achados)

def test_capitulo_30_por_cento_menor_que_os_outros_vira_achado():
    assert any(a.tipo == "tamanho-fora-do-alvo" and a.capitulo == 4
               for a in verificar(livro_com_capitulo_4_curto, ficha))

def test_livro_coerente_nao_gera_achado_nenhum():
    assert verificar(livro_bom, ficha_do_livro_bom) == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest skills/arkenbook/tests/test_verificar.py -v`
Expected: FAIL com `ModuleNotFoundError`

- [ ] **Step 3: Implement `verificar.py` e ligar ao CLI**

Nome próprio: palavra capitalizada que não abre frase e não está em `personagens`
nem em `lugares`. Comparação de termo por forma reduzida (minúscula, sem acento,
sem hífen). Tamanho alvo é a mediana dos capítulos prontos. Acrescentar o
subcomando `verificar PASTA` ao `arkenbook.py` da Task 8, listando os achados
agrupados por capítulo.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest skills/arkenbook/tests/test_verificar.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add skills/arkenbook/
git commit -m "feat(arkenbook): verificacao mecanica de coerencia"
```

---

### Task 10: Um livro de verdade, de ponta a ponta

**Files:**
- Create: `skills/arkenbook/tests/test_ponta_a_ponta.py`
- Modify: `README.md`

**Interfaces:**
- Consumes: tudo.
- Produces: nada que outro código use.

Prova que as peças se encaixam, sem rede: um provedor falso que devolve texto plausível escreve um livro de oito capítulos, e o PDF sai.

- [ ] **Step 1: Write the failing test**

```python
def test_oito_capitulos_viram_um_pdf(tmp_path):
    # novo -> escrever (provedor falso) -> exportar
    livro = carregar(tmp_path)
    assert all(c.estado == "pronto" for c in livro.capitulos)
    assert (tmp_path / "livro.pdf").read_bytes().startswith(b"%PDF-")

def test_a_ficha_acumulou_ao_longo_do_livro(tmp_path):
    ficha = json.loads((tmp_path / "continuidade.json").read_text(encoding="utf-8"))["ficha"]
    assert len(ficha["fatos"]) >= 8

def test_o_livro_gerado_passa_na_verificacao_de_coerencia(tmp_path):
    assert verificar(carregar(tmp_path), ficha_do_disco(tmp_path)) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest skills/arkenbook/tests/test_ponta_a_ponta.py -v`
Expected: FAIL

- [ ] **Step 3: Make it pass and document**

Corrigir o que a integração revelar. Acrescentar ao `README.md` a seção da skill ArkenBook, no mesmo formato da tabela que já existe, e o aviso de que ela é a primeira implementação do motor descrito em `docs/arkenbook/projeto-arkenbook.md`.

- [ ] **Step 4: Run the whole suite**

Run: `python3 -m pytest skills/arkenbook/tests/ -v`
Expected: PASS, todos

- [ ] **Step 5: Commit**

```bash
git add skills/arkenbook/ README.md
git commit -m "test(arkenbook): livro de ponta a ponta e documentacao"
```

---

## Fora deste plano

Do projeto, e deliberadamente adiados: ilustrações (13), capa e cenas mockup (14), as outras cinco famílias de estilo (15.1), DOCX, EPUB, KDP e audiobook (17), organizador de material (10.3), amostra de três capítulos (12.1) e tudo da seção 19. Nada disso é cliente deste código; tudo entra por cima dele depois que o motor estiver provado.
