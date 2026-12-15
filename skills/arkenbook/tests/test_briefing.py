import pytest

from briefing import separar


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

@pytest.mark.parametrize("linha, titulo", [
    ("#CAP1: A massa", "A massa"),
    ("#CAP1 - A massa", "A massa"),
    ("#CAP1 — A massa", "A massa"),
    ("#CAP1 – A massa", "A massa"),
    ("#CAP1. A massa", "A massa"),
    ("#CAP1) A massa", "A massa"),
    ("#Capítulo 1: A massa", "A massa"),
    ("#CAP1:", "Capítulo 1"),
    ("#CAP1 Pão-de-ló: a massa", "Pão-de-ló: a massa"),
    ("#CAP1 -ismos da confeitaria", "-ismos da confeitaria"),
])
def test_separador_no_comeco_do_titulo_sai(linha, titulo):
    _, caps = separar(f"{linha}\nfale de massas")
    assert caps == [(titulo, "fale de massas")]


def test_bom_no_comeco_do_texto_nao_engole_o_primeiro_capitulo():
    g, caps = separar("﻿#CAP1 Um\na\n#CAP2 Dois\nb")
    assert g == "" and [t for t, _ in caps] == ["Um", "Dois"]
