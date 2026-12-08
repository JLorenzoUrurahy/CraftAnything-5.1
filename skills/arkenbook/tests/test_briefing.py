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
