import re
from pathlib import Path

import pytest

from livro import Capitulo, Livro
from montar_html import FORMATOS, corpo_mm, montar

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
    assert set(dados) == {"pergaminho", "marfim", "linho", "sepia", "grafite"}
    v = dados[nome]
    assert set(v) == {"--fonte-titulo", "--fonte-corpo", "--cor-fundo", "--cor-texto",
                      "--cor-destaque", "--cor-apoio", "--escala", "--densidade"}
    assert "url(" not in v["--fonte-titulo"] + v["--fonte-corpo"]


@pytest.mark.parametrize("formato", sorted(FORMATOS))
def test_rodape_com_numero_de_pagina_em_todos_os_formatos(formato):
    assert "content: counter(page)" in montar(_livro(formato), "editorial-classico", "pergaminho", ESTILOS)


def test_corpo_de_todo_formato_fica_entre_10pt_e_16pt():
    import json
    dados = json.loads((ESTILOS / "editorial-classico" / "variacoes.json").read_text(encoding="utf-8"))
    for formato in FORMATOS:
        for nome, v in dados.items():
            pt = corpo_mm(formato, float(v["--densidade"])) * 72 / 25.4
            assert 10 <= pt <= 16.01, f"{formato}/{nome}: corpo de {pt:.2f}pt"


def test_corpo_emitido_no_css_e_o_calculado():
    html = montar(_livro("celular"), "editorial-classico", "pergaminho", ESTILOS)
    esperado = f"{corpo_mm('celular', 66):.2f}".rstrip("0").rstrip(".")
    assert f"--corpo: {esperado}mm" in html
