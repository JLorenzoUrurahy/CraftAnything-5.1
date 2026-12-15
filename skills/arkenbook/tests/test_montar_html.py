import json
import re
from pathlib import Path

import pytest

from livro import Capitulo, Livro
from montar_html import CORPO_PT, FORMATOS, LARGURA_MEDIA_CARACTERE, DENSIDADES, NIVEIS, PISO_MARGEM_MM, corpo_pt, geometria_mm, montar

GENERICAS = {"serif", "sans-serif", "monospace", "cursive", "fantasy"}
ESTILOS = Path(__file__).parent.parent / "estilos"   # a pasta de estilos da skill


def _livro(formato="6x9", n=2):
    nomes = ["Começo", "Meio", "Fim", "Epílogo"]
    caps = [Capitulo(i + 1, nomes[i], "p", "pronto", f"Texto do capítulo {i + 1}.") for i in range(n)]
    return Livro("O Livro", "Autora", "pt", "editorial-classico", formato, "briefing", caps)


def test_caracteres_de_html_no_texto_viram_entidade_e_nao_tag():  # Review Focus 3
    livro = _livro()
    livro.capitulos[0].texto = "a < b & c > d <script>"
    html = montar(livro, "editorial-classico", "pergaminho", ESTILOS)
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_markdown_do_capitulo_vira_paragrafo_e_subtitulo():
    livro = _livro()
    livro.capitulos[0].texto = "## Parte\n\num\n\ndois"
    livro.capitulos[1].texto = ""
    html = montar(livro, "editorial-classico", "pergaminho", ESTILOS)
    assert "<h2>Parte</h2>" in html and html.count("<p>") == 2


def test_sumario_lista_todos_os_capitulos_na_ordem():
    livro_de_3 = _livro(n=3)
    html = montar(livro_de_3, "editorial-classico", "pergaminho", ESTILOS)
    sumario = html[html.index('class="sumario"'):html.index('class="capitulo"')]
    assert [c.titulo for c in livro_de_3.capitulos] == re.findall(r'<span class="titulo">(.*?)</span>', sumario)


def test_formato_escolhido_entra_no_tamanho_da_pagina():
    livro_6x9, livro_a4 = _livro("6x9"), _livro("a4")
    assert "152.4mm 228.6mm" in montar(livro_6x9, "editorial-classico", "pergaminho", ESTILOS)
    assert "210mm 297mm" in montar(livro_a4, "editorial-classico", "pergaminho", ESTILOS)


def test_variacao_injeta_as_variaveis_do_variacoes_json():
    html = montar(_livro(), "editorial-classico", "pergaminho", ESTILOS)
    for var in ["--fonte-titulo", "--fonte-corpo", "--cor-fundo", "--cor-texto",
                "--cor-destaque", "--cor-apoio", "--escala", "--densidade"]:
        assert var + ":" in html


def test_capitulo_nao_pronto_fica_de_fora():
    livro = _livro()
    livro.capitulos[1].estado = "erro"
    html = montar(livro, "editorial-classico", "pergaminho", ESTILOS)
    assert livro.capitulos[0].titulo in html and livro.capitulos[1].titulo not in html


# --- além dos seis testes do brief: decisões da dispatch ---

def test_formatos_tem_as_quatro_chaves_em_milimetros():
    assert FORMATOS == {"celular": ("90mm", "160mm"), "a4": ("210mm", "297mm"),
                        "a5": ("148mm", "210mm"), "6x9": ("152.4mm", "228.6mm")}


def test_formato_desconhecido_diz_a_chave_e_lista_as_validas():
    with pytest.raises(ValueError, match="b5.*celular"):
        montar(_livro("b5"), "editorial-classico", "pergaminho", ESTILOS)


def test_variacao_desconhecida_diz_o_nome_e_lista_as_disponiveis():
    with pytest.raises(ValueError, match="neon.*pergaminho"):
        montar(_livro(), "editorial-classico", "neon", ESTILOS)


def test_estilo_desconhecido_ou_com_caminho_e_recusado():
    for nome in ("inexistente", "../x"):
        with pytest.raises(ValueError):
            montar(_livro(), nome, "pergaminho", ESTILOS)


def test_sumario_tambem_omite_capitulo_nao_pronto():
    livro = _livro(n=3)
    livro.capitulos[1].estado = "pendente"
    html = montar(livro, "editorial-classico", "pergaminho", ESTILOS)
    sumario = html[html.index('class="sumario"'):html.index('class="capitulo"')]
    assert re.findall(r'<span class="titulo">(.*?)</span>', sumario) == ["Começo", "Fim"]


def test_titulo_e_autor_na_capa_sao_escapados():
    livro = _livro()
    livro.titulo, livro.autor = "<b>T</b>", "A & B"
    html = montar(livro, "editorial-classico", "pergaminho", ESTILOS)
    assert "<b>T</b>" not in html and "&lt;b&gt;T&lt;/b&gt;" in html and "A &amp; B" in html


def test_negrito_e_italico_viram_strong_e_em_sem_html_cru():
    livro = _livro()
    livro.capitulos[0].texto = "um **forte** e *leve* <em>x</em>"
    html = montar(livro, "editorial-classico", "pergaminho", ESTILOS)
    assert "<strong>forte</strong>" in html and "<em>leve</em>" in html and "<em>x</em>" not in html


def test_documento_completo_autocontido_e_sem_rede():
    html = montar(_livro(), "editorial-classico", "pergaminho", ESTILOS)
    assert html.startswith("<!DOCTYPE html>") and '<html lang="pt">' in html
    assert '<meta charset="utf-8">' in html and "<style>" in html
    assert "http://" not in html and "https://" not in html and "@import" not in html


@pytest.mark.parametrize("nome", ["pergaminho", "marfim", "linho", "sepia", "grafite"])
def test_cada_variacao_tem_as_oito_variaveis_e_duas_familias_no_maximo(nome):
    import json
    dados = json.loads((ESTILOS / "editorial-classico" / "variacoes.json").read_text(encoding="utf-8"))
    assert {"pergaminho", "marfim", "linho", "sepia", "grafite"} <= set(dados)   # o usuário pode somar a 31ª
    v = dados[nome]
    assert set(v) == {"--fonte-titulo", "--fonte-corpo", "--cor-fundo", "--cor-texto",
                      "--cor-destaque", "--cor-apoio", "--escala", "--densidade"}
    assert "url(" not in v["--fonte-titulo"] + v["--fonte-corpo"]
    for pilha in (v["--fonte-titulo"], v["--fonte-corpo"]):
        assert pilha.split(",")[-1].strip() in GENERICAS, f"{nome}: pilha sem genérica final"


@pytest.mark.parametrize("formato", sorted(FORMATOS))
def test_rodape_com_numero_de_pagina_em_todos_os_formatos(formato):
    assert "content: counter(page)" in montar(_livro(formato), "editorial-classico", "pergaminho", ESTILOS)


def test_corpo_de_cada_formato_e_o_da_tabela_do_projeto():
    esperado = {"celular": 12.0, "a4": 11.0, "a5": 10.5, "6x9": 11.0}
    assert CORPO_PT == esperado
    for formato, pt in esperado.items():
        assert corpo_pt(formato) == pt
        assert f"--corpo: {pt:g}pt" in montar(_livro(formato), "editorial-classico", "pergaminho", ESTILOS)


def test_niveis_de_ajuste_fino_multiplicam_o_corpo_base():
    assert NIVEIS == {"pequeno": 0.92, "medio": 1.0, "grande": 1.12}
    assert corpo_pt("a4", "grande") == pytest.approx(11 * 1.12)
    assert "--corpo: 10.12pt" in montar(_livro("a4"), "editorial-classico", "pergaminho", ESTILOS, "pequeno")
    with pytest.raises(ValueError, match="enorme.*pequeno"):
        corpo_pt("a4", "enorme")


def _medida_estimada(formato, nivel="medio"):
    """Caracteres por linha, lidos do CSS que o montar emitiu. 0,48 em por caractere é ESTIMATIVA;
    a medição real (renderizar e contar) pertence a uma tarefa posterior."""
    html = montar(_livro(formato), "editorial-classico", "pergaminho", ESTILOS, nivel)
    largura = float(FORMATOS[formato][0].removesuffix("mm"))
    # a última regra vence pela cascata: é a do bloco de formato, não o padrão A5 da base.css
    direita = re.findall(r"@page :right \{ margin-left: ([\d.]+)mm; margin-right: ([\d.]+)mm", html)[-1]
    interna, externa = float(direita[0]), float(direita[1])
    assert externa > interna
    coluna = largura - interna - externa
    corpo_mm = float(re.search(r"--corpo: ([\d.]+)pt", html)[1]) * 25.4 / 72
    return coluna / (corpo_mm * LARGURA_MEDIA_CARACTERE)


@pytest.mark.parametrize("formato", ["a4", "a5", "6x9"])
def test_medida_de_60_a_75_caracteres_nos_formatos_de_papel(formato):
    assert 60 <= _medida_estimada(formato, "medio") <= 75


@pytest.mark.parametrize("nivel", ["pequeno", "grande"])
@pytest.mark.parametrize("formato", ["a4", "a5", "6x9"])
def test_medida_nos_niveis_extremos_aceita_faixa_alargada_por_causa_do_piso(formato, nivel):
    # Faixa alargada (55 a 80): o piso das margens limita a coluna, e a coluna cede (ver geometria_mm).
    assert 55 <= _medida_estimada(formato, nivel) <= 80


@pytest.mark.parametrize("nivel", ["pequeno", "medio", "grande"])
def test_medida_do_celular_fica_na_faixa_de_leitura_no_telefone(nivel):
    # 15.2 manda corpo grande no celular; no telefone a leitura vive de 30 a 48 caracteres por linha.
    assert 30 <= _medida_estimada("celular", nivel) <= 48


def test_corpo_emitido_no_css_e_o_calculado():
    html = montar(_livro("celular"), "editorial-classico", "pergaminho", ESTILOS)
    assert "--corpo: 12pt" in html


def test_densidade_vira_entrelinha_para_cada_variacao():
    import json
    assert DENSIDADES == {"compacta": 1.35, "confortavel": 1.5, "arejada": 1.7}
    dados = json.loads((ESTILOS / "editorial-classico" / "variacoes.json").read_text(encoding="utf-8"))
    for nome, v in dados.items():
        assert v["--densidade"] in {"compacta", "confortavel", "arejada"}, nome
        html = montar(_livro(), "editorial-classico", nome, ESTILOS)
        assert f"--densidade: {v['--densidade']};" in html
        assert f"--entrelinha: {DENSIDADES[v['--densidade']]};" in html


def test_densidade_invalida_diz_a_variacao_e_lista_as_palavras(tmp_path):
    import json, shutil
    shutil.copytree(ESTILOS, tmp_path / "estilos")
    arq = tmp_path / "estilos" / "editorial-classico" / "variacoes.json"
    dados = json.loads(arq.read_text(encoding="utf-8"))
    dados["marfim"]["--densidade"] = "66"
    arq.write_text(json.dumps(dados), encoding="utf-8")
    with pytest.raises(ValueError, match="marfim.*compacta.*confortavel.*arejada"):
        montar(_livro(), "editorial-classico", "marfim", tmp_path / "estilos")


# --- correções da rodada 1 ---

def _com_variacao(tmp_path, nome, variavel, valor):
    import json, shutil
    shutil.copytree(ESTILOS, tmp_path / "estilos")
    arq = tmp_path / "estilos" / "editorial-classico" / "variacoes.json"
    dados = json.loads(arq.read_text(encoding="utf-8"))
    dados[nome][variavel] = valor
    arq.write_text(json.dumps(dados), encoding="utf-8")
    return tmp_path / "estilos"


FUROS = [
    ("--cor-fundo", "URL(http://x/y.png)"),
    ("--cor-fundo", "url(http://x/y.png)"),
    ("--cor-fundo", "#000; position:fixed"),
    ("--cor-fundo", "red; /*"),
    ("--cor-fundo", "\\75rl(http://x)"),
    ("--cor-fundo", "image-set(\"http://x/a.png\" 1x)"),
    ("--cor-texto", "#fff }"),
    ("--cor-destaque", "<b>"),
    ("--cor-apoio", "red"),
    ("--fonte-corpo", "Georgia; background:url(x)"),
    ("--fonte-titulo", "Georgia, /* x */ serif"),
    ("--fonte-titulo", "\\47eorgia"),
    ("--fonte-corpo", "Georgia { }"),
    ("--fonte-corpo", "@import"),
    ("--fonte-corpo", "local(Georgia)"),
    ("--fonte-corpo", "Georgia, \"Times New Roman, serif"),
    ("--fonte-corpo", "Georgia, 'Times, serif"),
    ("--fonte-corpo", "\"'\"'"),                         # pares de cada aspa, mas a ' final abre string
    ("--fonte-corpo", "'\"'\""),
    ("--fonte-corpo", "\"Times New Roman'"),
    ("--fonte-corpo", "Georgia, \"Times\"New Roman\""),
    ("--fonte-corpo", "\"Georgia"),
    ("--fonte-corpo", ""),
    ("--escala", "1.2_5"),
    ("--escala", " 1.25"),
    ("--escala", "１.25"),
    ("--escala", "9"),
    ("--escala", "1.0"),
    ("--escala", "nan"),
    ("--escala", "inf"),
    ("--escala", "1.25; x"),
    ("--densidade", "66"),
]


@pytest.mark.parametrize("variavel,valor", FUROS)
def test_valor_fora_da_lista_branca_e_recusado_com_variavel_e_variacao(tmp_path, variavel, valor):
    pasta = _com_variacao(tmp_path, "marfim", variavel, valor)
    with pytest.raises(ValueError) as erro:
        montar(_livro(), "editorial-classico", "marfim", pasta)
    mensagem = str(erro.value)
    assert variavel in mensagem and "marfim" in mensagem and repr(valor) in mensagem and "aceito" in mensagem


def _regra(css, seletor):
    achou = re.search(r"(?m)^" + re.escape(seletor) + r"\s*\{([^}]*)\}", css)
    assert achou, seletor
    return achou[1]


def test_familia_css_consome_as_variaveis_que_o_motor_emite():
    css = (ESTILOS / "editorial-classico" / "familia.css").read_text(encoding="utf-8")
    assert re.search(r"font-size:\s*var\(--corpo\)", _regra(css, "html"))
    assert re.search(r"line-height:\s*var\(--entrelinha\)", _regra(css, "body"))
    assert re.search(r"line-height:\s*var\(--entrelinha\)", _regra(css, ".sumario li"))
    assert "var(--t4)" in _regra(css, ".capitulo h1") and "var(--t4)" in _regra(css, ".capa h1")
    assert "var(--t2)" in _regra(css, "h2") and "var(--t3)" in _regra(css, ".sumario h2")
    assert "var(--t1)" in _regra(css, ".capa .autor") and "var(--t0)" in _regra(css, ".capitulo .rotulo")


def test_caixas_de_margem_usam_o_passo_t0_da_escala():
    html = montar(_livro(), "editorial-classico", "pergaminho", ESTILOS)   # escala 1.25 -> 0.8em
    assert "@top-center { font-size: 0.8em; }" in html and "@bottom-center { font-size: 0.8em; }" in html


def test_base_css_nao_declara_geometria_e_capitulo_quebra_pagina_e_recto():
    base = (ESTILOS / "base.css").read_text(encoding="utf-8")
    assert not re.search(r"\bsize\s*:|\bmargin\s*:|margin-(left|right|top|bottom)\s*:", base)
    assert "break-before: page; break-before: recto;" in base


@pytest.mark.parametrize("nivel", ["pequeno", "medio", "grande"])
@pytest.mark.parametrize("formato", sorted(FORMATOS))
def test_margens_respeitam_o_piso_e_a_externa_e_maior_que_a_interna(formato, nivel):
    coluna, interna, externa = geometria_mm(formato, nivel)
    piso_int, piso_ext = PISO_MARGEM_MM[formato]
    assert interna >= piso_int - 1e-9 and externa >= piso_ext - 1e-9 and externa > interna
    assert coluna + interna + externa == pytest.approx(float(FORMATOS[formato][0].removesuffix("mm")))
    # e é o que sai no CSS
    html = montar(_livro(formato), "editorial-classico", "pergaminho", ESTILOS, nivel)
    direita = re.findall(r"@page :right \{ margin-left: ([\d.]+)mm; margin-right: ([\d.]+)mm", html)[-1]
    assert float(direita[0]) >= piso_int - 0.01 and float(direita[1]) >= piso_ext - 0.01


def test_so_as_duas_variaveis_de_fonte_aparecem_em_font_family():
    for arq in [ESTILOS / "base.css", ESTILOS / "editorial-classico" / "familia.css"]:
        usos = re.findall(r"font-family\s*:\s*([^;}]*)", arq.read_text(encoding="utf-8"))
        assert usos or arq.name == "base.css"   # a base é estrutural e pode não declarar fonte
        for uso in usos:
            assert uso.strip() in ("var(--fonte-titulo)", "var(--fonte-corpo)"), f"{arq.name}: {uso!r}"


def test_escala_sai_no_css_como_o_numero_validado():
    html = montar(_livro(), "editorial-classico", "pergaminho", ESTILOS)
    assert "--escala: 1.25;" in html


@pytest.mark.parametrize("valor", ["Georgia, \"Times New Roman\", serif",
                                   "'Palatino Linotype', Palatino, serif"])
def test_pilha_de_fontes_com_nomes_entre_aspas_e_aceita_e_sai_inteira(tmp_path, valor):
    pasta = _com_variacao(tmp_path, "marfim", "--fonte-corpo", valor)
    html = montar(_livro(), "editorial-classico", "marfim", pasta)
    assert f"--fonte-corpo: {valor};" in html


@pytest.mark.parametrize("nome", ["pergaminho", "marfim", "linho", "sepia", "grafite"])
def test_as_cinco_variacoes_distribuidas_passam_pela_lista_branca(nome):
    assert "<style>" in montar(_livro(), "editorial-classico", nome, ESTILOS)


def _pagina_e_raiz(html):
    """Bloco @page principal (o primeiro, com size) e o último :root emitido."""
    pagina = re.search(r"@page \{ size:[^}]*?background: (#[0-9a-fA-F]+);", html)
    raiz = re.findall(r":root \{\n  --fonte-titulo.*?\n\}", html, re.S)[-1]
    return pagina, raiz


def _variavel(raiz, nome):
    return re.search(rf"{nome}: ([^;]+);", raiz).group(1)


@pytest.mark.parametrize("variacao,cor", [("pergaminho", "#f4ecd8"), ("marfim", "#fbf8f1"), ("sepia", "#efe0c8")])
def test_page_leva_a_cor_de_fundo_literal_da_variacao(variacao, cor):
    html = montar(_livro(), "editorial-classico", variacao, ESTILOS)
    pagina, _ = _pagina_e_raiz(html)
    assert pagina and pagina.group(1) == cor


def test_impressao_deixa_a_pagina_branca_e_o_texto_preto_mantendo_destaque_e_apoio_legiveis():
    html = montar(_livro(), "editorial-classico", "pergaminho", ESTILOS, para_impressao=True)
    pagina, raiz = _pagina_e_raiz(html)
    assert pagina.group(1) == "#ffffff"
    assert _variavel(raiz, "--cor-fundo") == "#ffffff" and _variavel(raiz, "--cor-texto") == "#000000"
    assert _variavel(raiz, "--cor-destaque") == "#7a2e1d" and _variavel(raiz, "--cor-apoio") == "#5e4e3a"
    assert "#f4ecd8" not in html


def test_sem_para_impressao_o_resultado_e_o_de_sempre():
    padrao = montar(_livro(), "editorial-classico", "pergaminho", ESTILOS)
    assert padrao == montar(_livro(), "editorial-classico", "pergaminho", ESTILOS, para_impressao=False)
    _, raiz = _pagina_e_raiz(padrao)
    assert _variavel(raiz, "--cor-fundo") == "#f4ecd8" and _variavel(raiz, "--cor-texto") == "#2b2118"


def test_para_impressao_so_aceita_por_nome():
    with pytest.raises(TypeError):
        montar(_livro(), "editorial-classico", "pergaminho", ESTILOS, "medio", True)


# --- C: o markdown que um modelo de verdade devolve ------------------------------------------------

from montar_html import _markdown  # noqa: E402


def test_titulo_no_alto_que_repete_o_do_capitulo_sai():
    assert _markdown("# A massa\n\nTexto.", "A massa") == "<p>Texto.</p>"
    assert _markdown("## a MASSA\nTexto.", "A massa") == "<p>Texto.</p>"


@pytest.mark.parametrize("linha", ["# Capítulo 1: A massa", "## Capítulo 3", "# CAPITULO UM — Começo",
                                   "### Chapter 2: Dough"])
def test_titulo_no_alto_que_e_capitulo_n_sai(linha):
    assert _markdown(f"{linha}\n\nTexto.", "Outro título") == "<p>Texto.</p>"


def test_titulo_que_nao_esta_no_alto_ou_e_outro_fica():
    assert _markdown("# Ingredientes\n\nTexto.", "A massa") == "<h2>Ingredientes</h2>\n<p>Texto.</p>"
    # depois do segundo bloco, um subtítulo igual ao título é do autor e fica
    assert "<h2>A massa</h2>" in _markdown("Texto.\n\nOutro.\n\n## A massa\n\nMais.", "A massa")


@pytest.mark.parametrize("cabecalho", ["# Capítulo 1: A massa", "# A massa", "## Capítulo 1"])
def test_titulo_logo_depois_de_um_primeiro_paragrafo_tambem_sai(cabecalho):
    texto = f"Claro! Aqui está o capítulo:\n\n{cabecalho}\n\nA manteiga precisa estar mole."
    # a frase de conversa fica: o motor nunca adivinha o que é conversa
    assert _markdown(texto, "A massa") == (
        "<p>Claro! Aqui está o capítulo:</p>\n<p>A manteiga precisa estar mole.</p>")


def test_subtitulo_diferente_depois_do_primeiro_paragrafo_fica():
    assert _markdown("Abertura.\n\n## Ingredientes\n\nTexto.", "A massa") == (
        "<p>Abertura.</p>\n<h2>Ingredientes</h2>\n<p>Texto.</p>")


def test_titulo_depois_de_uma_lista_no_alto_fica():
    assert "<h2>A massa</h2>" in _markdown("- um\n- dois\n\n# A massa\n\nTexto.", "A massa")


def test_cerquilhas_viram_subtitulo_e_nunca_um_segundo_h1():
    saida = _markdown("Abertura.\n\n# Um\n\n## Dois\n\n### Três\n\n#### Quatro", "T")
    assert "<h1>" not in saida
    assert "<h2>Um</h2>" in saida and "<h2>Dois</h2>" in saida
    assert "<h3>Três</h3>" in saida and "<h3>Quatro</h3>" in saida


def test_titulo_seguido_de_texto_no_mesmo_bloco_vira_titulo_e_paragrafo():
    assert _markdown("Abertura.\n\n## A massa básica\nA manteiga precisa estar mole.", "T") == (
        "<p>Abertura.</p>\n<h2>A massa básica</h2>\n<p>A manteiga precisa estar mole.</p>")


def test_lista_com_hifen_ou_asterisco_vira_ul():
    esperado = "<ul>\n<li>200 g de farinha</li>\n<li>3 ovos</li>\n</ul>"
    assert _markdown("- 200 g de farinha\n- 3 ovos", "T") == esperado
    assert _markdown("* 200 g de farinha\n* 3 ovos", "T") == esperado


def test_lista_numerada_que_comeca_em_1_vira_ol():
    assert _markdown("1. Bata a manteiga.\n2. Junte os ovos.", "T") == (
        "<ol>\n<li>Bata a manteiga.</li>\n<li>Junte os ovos.</li>\n</ol>")
    assert _markdown("1) Bata.\n3) Asse.", "T") == "<ol>\n<li>Bata.</li>\n<li>Asse.</li>\n</ol>"


@pytest.mark.parametrize("texto", ["12. Depois veio dezembro.", "3. Asse.\n4. Sirva.",
                                   "Foi assim.\n\n1999. O ano em que tudo mudou."])
def test_numero_seguido_de_ponto_que_nao_comeca_em_1_e_paragrafo(texto):
    saida = _markdown(texto, "T")
    assert "<ol" not in saida and "<li>" not in saida
    assert saida.endswith("</p>")


PASSOS = "1. Bata os ovos.\n\n2. Junte a farinha.\n\n3. Asse por 40 minutos."


def test_itens_numerados_separados_por_linha_em_branco_sao_uma_lista_so():
    assert _markdown(PASSOS, "T") == (
        "<ol>\n<li>Bata os ovos.</li>\n<li>Junte a farinha.</li>\n<li>Asse por 40 minutos.</li>\n</ol>")


def test_cinco_passos_com_linha_em_branco_entre_todos_sao_um_ol_de_cinco():
    texto = "\n\n".join(f"{n}. Passo {n}." for n in range(1, 6))
    saida = _markdown(texto, "T")
    assert saida.count("<ol>") == 1 and saida.count("<li>") == 5 and "<p>" not in saida


def test_itens_numerados_em_linhas_seguidas_continuam_uma_lista_so():
    assert _markdown("1. A\n2. B\n3. C", "T") == "<ol>\n<li>A</li>\n<li>B</li>\n<li>C</li>\n</ol>"


def test_lista_numerada_interrompida_por_paragrafo_nao_e_retomada():
    assert _markdown("1. A\n\nUm comentário.\n\n2. B", "T") == (
        "<ol>\n<li>A</li>\n</ol>\n<p>Um comentário.</p>\n<p>2. B</p>")


def test_buraco_na_contagem_depois_de_linha_em_branco_e_paragrafo():
    assert _markdown("1. A\n2. B\n\n4. D", "T") == "<ol>\n<li>A</li>\n<li>B</li>\n</ol>\n<p>4. D</p>"


def test_numero_que_nao_e_1_depois_de_paragrafo_continua_paragrafo():
    assert _markdown("Foi assim.\n\n12. Depois veio dezembro.", "T") == (
        "<p>Foi assim.</p>\n<p>12. Depois veio dezembro.</p>")


def test_numerado_fora_do_1_logo_depois_de_lista_de_marcadores_nao_gruda_no_ultimo_item():
    assert _markdown("- farinha\n- ovos\n3. Asse.", "T") == (
        "<ul>\n<li>farinha</li>\n<li>ovos</li>\n</ul>\n<p>3. Asse.</p>")


def test_item_continuado_depois_de_linha_em_branco_sai_escapado():
    saida = _markdown('1. Um.\n\n2. <script>alert("x")</script>', "T")
    assert saida.count("<ol>") == 1 and saida.count("<li>") == 2 and "<script>" not in saida
    assert "&lt;script&gt;" in saida and "&quot;x&quot;" in saida


def test_item_aninhado_vira_item_comum_da_mesma_lista():
    assert _markdown("- um\n  - dentro\n- dois", "T") == "<ul>\n<li>um</li>\n<li>dentro</li>\n<li>dois</li>\n</ul>"


def test_lista_separada_do_texto_sem_linha_em_branco():
    assert _markdown("Ingredientes:\n- farinha\n- ovos\nDepois, asse.", "T") == (
        "<p>Ingredientes:</p>\n<ul>\n<li>farinha</li>\n<li>ovos Depois, asse.</li>\n</ul>")


def test_citacao_vira_blockquote():
    assert _markdown("> Dica: nunca abra o forno\n> antes de 20 minutos.", "T") == (
        "<blockquote>\n<p>Dica: nunca abra o forno antes de 20 minutos.</p>\n</blockquote>")
    assert _markdown("> um\n>\n> dois", "T") == "<blockquote>\n<p>um</p>\n<p>dois</p>\n</blockquote>"


@pytest.mark.parametrize("quebra", ["---", "***", "* * *", "- - -", "___"])
def test_quebra_de_cena(quebra):
    saida = _markdown(f"Antes.\n\n{quebra}\n\nDepois.", "T")
    assert saida == '<p>Antes.</p>\n<div class="cena">* * *</div>\n<p>Depois.</p>'


def test_negrito_italico_juntos_aninham_certo():
    assert _markdown("***Importante*** e **forte** e *leve*", "T") == (
        "<p><strong><em>Importante</em></strong> e <strong>forte</strong> e <em>leve</em></p>")


def test_asterisco_solto_nao_vira_italico():
    assert _markdown("2 * 3 * 4 = 24", "T") == "<p>2 * 3 * 4 = 24</p>"


def test_travessao_de_dialogo_abre_paragrafo_mesmo_com_uma_so_quebra():
    assert _markdown("Ela entrou.\n— Bom dia — disse.\n– Bom dia.\nE sentou.", "T") == (
        "<p>Ela entrou.</p>\n<p>— Bom dia — disse.</p>\n<p>– Bom dia. E sentou.</p>")


def test_quebra_simples_sem_travessao_continua_o_paragrafo():
    assert _markdown("Linha um do poema\nLinha dois do poema", "T") == "<p>Linha um do poema Linha dois do poema</p>"


@pytest.mark.parametrize("texto", [
    "- <script>alert(1)</script>",
    "1. <img src=x onerror=alert(1)>",
    "## <img src=x onerror=alert(1)>",
    "> <b>x</b> **<i>y</i>**",
    "Texto.\n\n### <script>alert(1)</script>",
])
def test_marcacao_nao_deixa_passar_html(texto):
    saida = _markdown(texto, "T")
    assert "<script" not in saida and "<img" not in saida and "<b>" not in saida and "<i>" not in saida
    assert "&lt;" in saida


def test_familia_css_estiliza_listas_citacao_quebra_de_cena_e_nao_tem_seletor_morto():
    css = (ESTILOS / "editorial-classico" / "familia.css").read_text(encoding="utf-8")
    for seletor in (".capitulo ul", ".capitulo ol", ".capitulo blockquote", ".cena", ".capitulo h3"):
        assert seletor in css, seletor
    assert ".abertura-seguinte" not in css


# --- D2: a impressão é legível em toda variação ----------------------------------------------------

def _luminancia(cor):
    cor = cor.lstrip("#")
    if len(cor) in (3, 4):
        cor = "".join(c * 2 for c in cor)
    canais = [int(cor[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lineares = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canais]
    return 0.2126 * lineares[0] + 0.7152 * lineares[1] + 0.0722 * lineares[2]


def _contraste(a, b):
    claro, escuro = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (claro + 0.05) / (escuro + 0.05)


@pytest.mark.parametrize("variacao", json.loads((ESTILOS / "editorial-classico" / "variacoes.json")
                                                 .read_text(encoding="utf-8")))
def test_impressao_tem_toda_cor_de_texto_e_filete_legivel_no_branco(variacao):
    _, raiz = _pagina_e_raiz(montar(_livro(), "editorial-classico", variacao, ESTILOS, para_impressao=True))
    assert _variavel(raiz, "--cor-texto") == "#000000"
    for nome in ("--cor-texto", "--cor-destaque", "--cor-apoio"):
        assert _contraste(_variavel(raiz, nome), "#ffffff") >= 4.5, (variacao, nome, _variavel(raiz, nome))


def test_impressao_troca_pelo_preto_so_a_cor_que_nao_se_le_no_branco():
    _, raiz = _pagina_e_raiz(montar(_livro(), "editorial-classico", "grafite", ESTILOS, para_impressao=True))
    assert _variavel(raiz, "--cor-destaque") == "#000000" and _variavel(raiz, "--cor-apoio") == "#000000"


# --- D3: o sumário numera cada capítulo pelo próprio número e leva até ele ----------------------------

def test_sumario_de_exportacao_parcial_usa_o_numero_do_capitulo_e_tem_link():
    livro = _livro(n=3)
    livro.capitulos[1].estado = "pendente"
    html = montar(livro, "editorial-classico", "pergaminho", ESTILOS)
    sumario = html[html.index('class="sumario"'):html.index('class="capitulo"')]
    assert re.findall(r'<a href="#cap-(\d+)"><span class="numero">(\d+)\.</span>', sumario) == [
        ("1", "1"), ("3", "3")]
    assert 'id="cap-3"' in html and "Capítulo 3" in html


def test_familia_css_nao_numera_o_sumario_por_contador():
    css = (ESTILOS / "editorial-classico" / "familia.css").read_text(encoding="utf-8")
    assert "counter(item)" not in css and ".sumario .numero" in css
