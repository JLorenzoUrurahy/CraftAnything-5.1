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
    assert [c.titulo for c in livro_de_3.capitulos] == re.findall(r"<li>(.*?)</li>", sumario)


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
    assert re.findall(r"<li>(.*?)</li>", sumario) == ["Começo", "Fim"]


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


def test_impressao_deixa_a_pagina_branca_e_o_texto_neutro_escuro_mantendo_destaque_e_apoio():
    html = montar(_livro(), "editorial-classico", "pergaminho", ESTILOS, para_impressao=True)
    pagina, raiz = _pagina_e_raiz(html)
    assert pagina.group(1) == "#ffffff"
    assert _variavel(raiz, "--cor-fundo") == "#ffffff" and _variavel(raiz, "--cor-texto") == "#1a1a1a"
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
