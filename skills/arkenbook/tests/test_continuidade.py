import json

import pytest

from continuidade import (Ficha, cauda, carregar_prompt, ler_continuidade, ler_ficha,
                          mensagens_de_ficha, mensagens_de_resumo, montar_mensagens,
                          salvar_continuidade)
from livro import Capitulo, Livro

TEXTO_LONGO = " ".join(f"palavra{i}" for i in range(3000))


def _livro(n):
    capitulos = [Capitulo(i, f"Capítulo {i}", f"escreva o capítulo {i}", "pronto", TEXTO_LONGO)
                 for i in range(1, n + 1)]
    return Livro("Título", "Autora", "pt", "editorial-classico", "6x9", "briefing global do livro", capitulos)


FICHA = Ficha(personagens={"Marina": "a capitã"}, fatos=["a torre caiu"])


def test_montar_mensagens_traz_os_seis_pedacos_do_projeto_9_3():
    livro = _livro(5)
    msgs = montar_mensagens(livro, 3, "resumo ate aqui", FICHA)
    junto = "\n".join(m["texto"] for m in msgs)
    for pedaco in [livro.briefing, "resumo ate aqui", livro.capitulos[2].prompt,
                   livro.capitulos[0].titulo, "Marina"]:
        assert pedaco in junto
    assert cauda(livro.capitulos[1].texto) in junto
    assert {m["papel"] for m in msgs} <= {"sistema", "usuario"}


def test_montar_mensagens_respeita_a_ordem_do_projeto():
    livro = _livro(5)
    junto = "\n".join(m["texto"] for m in montar_mensagens(livro, 3, "resumo ate aqui", FICHA))
    ordem = [livro.briefing, livro.capitulos[4].titulo, "resumo ate aqui", "Marina",
             cauda(livro.capitulos[1].texto), livro.capitulos[2].prompt]
    posicoes = [junto.index(p) for p in ordem]
    assert posicoes == sorted(posicoes)


def test_tamanho_do_contexto_nao_cresce_com_o_numero_de_capitulos():
    resumo = "resumo " * 300
    curto = sum(len(m["texto"]) for m in montar_mensagens(_livro(5), 5, resumo, FICHA))
    longo = sum(len(m["texto"]) for m in montar_mensagens(_livro(60), 5, resumo, FICHA))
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


def test_cauda_de_texto_curto_volta_inteira_com_espacos_normalizados():
    assert cauda("um  dois\ntres", palavras=200) == "um dois tres"


def test_ler_ficha_lista_nao_repete_e_dict_atualiza_chave():
    anterior = Ficha(personagens={"Marina": "a capitã"}, fatos=["a", "b"], estilo={"tom": "seco"})
    bruto = '{"personagens": {"Marina": "a almirante"}, "fatos": ["b", "c"], "estilo": {"ritmo": "lento"}}'
    nova, aviso = ler_ficha(bruto, anterior)
    assert nova.personagens == {"Marina": "a almirante"}
    assert nova.fatos == ["a", "b", "c"]
    assert nova.estilo == {"tom": "seco", "ritmo": "lento"}
    assert aviso == ""


def test_ler_ficha_tipo_errado_e_ignorado_e_avisa_sem_estourar():
    anterior = Ficha(fatos=["a torre caiu"])
    nova, aviso = ler_ficha('{"fatos": "uma string", "lugares": {"Porto": "frio"}}', anterior)
    assert nova.fatos == ["a torre caiu"]
    assert nova.lugares == {"Porto": "frio"}
    assert aviso != ""


def test_ler_ficha_nao_altera_a_anterior():
    anterior = Ficha(fatos=["a"])
    ler_ficha('{"fatos": ["b"]}', anterior)
    assert anterior.fatos == ["a"]


def test_prompts_de_resumo_e_ficha_sao_encontrados_e_nao_vazios():
    resumo = carregar_prompt("resumo")
    ficha = carregar_prompt("ficha")
    assert resumo.strip() and ficha.strip() and resumo != ficha
    assert "400" in resumo and "800" in resumo and "substitui" in resumo.lower()
    assert "JSON" in ficha


def test_prompt_ausente_da_erro_claro_em_portugues(tmp_path):
    with pytest.raises(ValueError, match="prompts.md"):
        carregar_prompt("resumo", tmp_path / "prompts.md")
    arquivo = tmp_path / "prompts.md"
    arquivo.write_text("## PROMPT: resumo\ntexto\n", encoding="utf-8")
    with pytest.raises(ValueError, match="ficha"):
        carregar_prompt("ficha", arquivo)


def test_mensagens_de_resumo_e_de_ficha_levam_prompt_e_texto_novo():
    r = mensagens_de_resumo("resumo velho", "capitulo novo aqui")
    f = mensagens_de_ficha(FICHA, "capitulo novo aqui")
    for msgs in (r, f):
        junto = "\n".join(m["texto"] for m in msgs)
        assert "capitulo novo aqui" in junto
        assert msgs[0]["papel"] == "sistema"
    assert "resumo velho" in "\n".join(m["texto"] for m in r)
    assert "Marina" in "\n".join(m["texto"] for m in f)


def test_continuidade_salva_e_le_de_volta(tmp_path):
    pasta = tmp_path / "meu-livro"
    salvar_continuidade(pasta, FICHA, "o resumo até aqui")
    assert ler_continuidade(pasta) == (FICHA, "o resumo até aqui")
    assert "até" in (pasta / "continuidade.json").read_text(encoding="utf-8")


def test_continuidade_ausente_ou_corrompida_da_ficha_vazia(tmp_path):
    assert ler_continuidade(tmp_path) == (Ficha(), "")
    (tmp_path / "continuidade.json").write_text("{quebrado", encoding="utf-8")
    assert ler_continuidade(tmp_path) == (Ficha(), "")
    (tmp_path / "continuidade.json").write_text(json.dumps([1, 2]), encoding="utf-8")
    assert ler_continuidade(tmp_path) == (Ficha(), "")


def test_ler_ficha_com_aninhamento_absurdo_mantem_a_anterior_e_avisa():
    anterior = Ficha(fatos=["a torre caiu"])
    nova, aviso = ler_ficha("[" * 100000, anterior)
    assert nova == anterior and aviso != ""
    nova, aviso = ler_ficha('{"a":' + "[" * 100000, anterior)
    assert nova == anterior and aviso != ""


def test_ler_ficha_com_resposta_que_nao_e_texto_mantem_a_anterior_e_avisa():
    anterior = Ficha(fatos=["a torre caiu"])
    nova, aviso = ler_ficha(None, anterior)
    assert nova == anterior and aviso != ""


def test_continuidade_com_aninhamento_absurdo_da_ficha_vazia(tmp_path):
    (tmp_path / "continuidade.json").write_text("[" * 100000, encoding="utf-8")
    assert ler_continuidade(tmp_path) == (Ficha(), "")


def test_pendencia_resolvida_some_da_ficha():
    anterior = Ficha(pendencias=["quem matou o rei", "onde está o mapa"])
    nova, aviso = ler_ficha('{"pendencias": ["onde está o mapa"]}', anterior)
    assert nova.pendencias == ["onde está o mapa"] and aviso == ""


def test_lista_vazia_de_pendencias_fecha_tudo():
    nova, _ = ler_ficha('{"pendencias": []}', Ficha(pendencias=["quem matou o rei"]))
    assert nova.pendencias == []


def test_pendencias_ausente_mantem_a_lista_anterior():
    nova, _ = ler_ficha('{"fatos": ["a torre caiu"]}', Ficha(pendencias=["quem matou o rei"]))
    assert nova.pendencias == ["quem matou o rei"]


def test_pendencias_que_nao_e_lista_mantem_a_anterior_e_avisa():
    nova, aviso = ler_ficha('{"pendencias": "nada"}', Ficha(pendencias=["quem matou o rei"]))
    assert nova.pendencias == ["quem matou o rei"] and aviso != ""


def test_pendencias_novas_substituem_e_itens_que_nao_sao_texto_avisam():
    nova, aviso = ler_ficha('{"pendencias": ["a", 3, "a", "b"]}', Ficha(pendencias=["velha"]))
    assert nova.pendencias == ["a", "b"] and aviso != ""


def test_fatos_continuam_acumulando_mesmo_quando_pendencias_substitui():
    anterior = Ficha(fatos=["a torre caiu"], pendencias=["x"])
    nova, _ = ler_ficha('{"fatos": ["o rei morreu"], "pendencias": []}', anterior)
    assert nova.fatos == ["a torre caiu", "o rei morreu"]
    assert nova.pendencias == []


def test_prompt_da_ficha_manda_pendencias_so_com_o_que_segue_aberto():
    texto = carregar_prompt("ficha")
    assert "ainda em aberto" in texto and "resolveu" in texto


# --- C: o pedido do capítulo diz como entregar, e em que idioma ------------------------------------

def test_prompt_do_capitulo_existe_e_diz_o_que_a_resposta_pode_ter():
    texto = carregar_prompt("capitulo")
    for trecho in ("título", "Capítulo N", "linha em branco", "##", "- ", "1. ", "> ", "---",
                   "**negrito**", "*itálico*", "tabelas", "código", "links", "imagens", "{idioma}"):
        assert trecho in texto, trecho


@pytest.mark.parametrize("idioma,nome", [("pt", "português"), ("en", "English"), ("es", "español")])
def test_pedido_do_capitulo_leva_as_regras_e_o_idioma_do_livro(idioma, nome):
    livro = _livro(2)
    livro.idioma = idioma
    sistema = montar_mensagens(livro, 2, "r", FICHA)[0]["texto"]
    assert "linha em branco" in sistema and nome in sistema and "{idioma}" not in sistema


@pytest.mark.parametrize("idioma,nome", [("pt", "português"), ("en", "English"), ("es", "español")])
def test_resumo_e_ficha_pedem_o_idioma_do_livro(idioma, nome):
    for mensagens in (mensagens_de_resumo("r", "t", idioma=idioma), mensagens_de_ficha(FICHA, "t", idioma=idioma)):
        assert nome in mensagens[0]["texto"] and "{idioma}" not in mensagens[0]["texto"]
