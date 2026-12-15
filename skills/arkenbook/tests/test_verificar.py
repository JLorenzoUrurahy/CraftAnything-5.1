"""Testes da verificação mecânica de coerência. Nenhum toca a rede nem o disco."""
import json
from dataclasses import asdict

import pytest

from continuidade import Ficha
from livro import Capitulo, Livro
from verificar import (CAPITULOS_PARA_EXIGIR_RESUMO_MINIMO, RESUMO_MAXIMO_PALAVRAS,
                       RESUMO_MINIMO_PALAVRAS, TETO_FICHA_CARACTERES, Achado, verificar)

CAPITULOS_DO_LIVRO_BOM = [
    ("A partida", """# A partida

Marina acordou antes do sol e ouviu o mar batendo nas pedras do Porto Velho. Na cozinha, Teodoro já mexia o café, com a pressa de quem não dormiu.

— Você devia ter me chamado — disse ela. — Hoje a maré não espera ninguém.

— Chamei duas vezes — respondeu Teodoro. — A senhora virou para a parede e continuou sonhando.

Ela riu, pegou a caneca quente e olhou pela janela. Lá fora, os barcos balançavam devagar, amarrados uns aos outros como bois cansados. Ninguém no cais falava do Vale-Cinza, mas todos pensavam nele. Era para lá que o mapa apontava, e era lá que o velho Farol-Mãe ainda acendia sozinho todas as noites, sem que nenhum faroleiro o visse.

Marina guardou o mapa no casaco e saiu."""),
    ("O desfiladeiro", """# O desfiladeiro

Três dias depois, a estrada deixou de ser estrada. Inês Duarte, a cartógrafa, caminhava na frente com a bússola na palma da mão, e Marina vinha logo atrás, contando os passos em voz baixa.

— Aqui o mapa mente — disse Inês. — Ele mostra um rio, mas só vejo pedra seca.

— Então o rio mudou de lugar — respondeu Marina.

— Rios não mudam de lugar, capitã. As pessoas é que mudam de ideia sobre onde ele corre.

Teodoro, que carregava as cordas, soltou uma risada curta. Quando a noite caiu, acenderam uma pequena fogueira junto a um paredão cinzento. Ninguém quis dizer em voz alta que aquele era o começo do Vale-Cinza, mas a poeira fina nas botas já contava a história inteira. Dormiram em turnos, com o Farol-Mãe brilhando ao longe como uma estrela teimosa."""),
    ("A névoa", """# A névoa

Na manhã seguinte, a névoa subiu do chão como leite fervendo. Marina amarrou uma corda na cintura de cada um, para que ninguém se perdesse, e mandou que Teodoro fosse o último da fila.

— Se eu soltar a corda, grite — pediu Inês.

— Se você soltar a corda, eu vou ouvir antes — disse ele. — Conheço o seu passo.

Andaram por horas sem ver o próprio nariz. De vez em quando, uma sombra grande passava por cima deles, e ninguém perguntava o que era. No fim da tarde, a névoa se abriu de repente, e o Vale-Cinza apareceu inteiro: um longo vazio de pedra e poeira, com o Farol-Mãe no centro, muito maior do que parecia de longe.

Marina sentiu o coração bater forte. Depois de tantos anos, ali estava a resposta que o pai nunca quis dar."""),
    ("O farol", """# O farol

A porta do farol estava aberta, e isso era pior do que se estivesse trancada. Marina entrou primeiro, com a lanterna erguida, e a luz tremeu nas paredes cobertas de nomes riscados a faca.

— Alguém morou aqui — sussurrou Inês.

— Alguém ainda mora — corrigiu Teodoro, apontando para uma xícara que fumegava sobre a mesa.

Subiram a escada em espiral, degrau por degrau, até a sala da lâmpada. Lá, de costas para eles, havia um homem velho remendando uma rede, tranquilo como se esperasse visitas. Ele se virou devagar e sorriu.

— Demoraram — disse o faroleiro. — Eu já ia desistir do Vale-Cinza e voltar para o Porto Velho.

Marina baixou a lanterna. Pela primeira vez em muitos dias, não soube o que dizer."""),
    ("A volta", """# A volta

O faroleiro chamava-se Aurélio e falou até o café esfriar. Contou que o Farol-Mãe nunca se apagara, que a lâmpada era alimentada por uma fonte de óleo escondida sob o vale, e que o pai de Marina sabia disso desde o primeiro dia.

— Ele queria que a senhora descobrisse sozinha — disse Aurélio.

— Isso é a cara dele — murmurou ela.

Na volta, Teodoro cantava baixinho, e Inês riscava no mapa o rio que não existia. Marina caminhava em silêncio, mas leve, como quem deixa uma mala pesada na beira da estrada. Quando o Porto Velho surgiu entre as colinas, o sol nascia outra vez, e os barcos pareciam esperar por ela."""),
]


def _livro_bom():
    capitulos = [Capitulo(n, titulo, f"escreva {titulo}", "pronto", texto)
                 for n, (titulo, texto) in enumerate(CAPITULOS_DO_LIVRO_BOM, start=1)]
    return Livro("A Travessia do Vale-Cinza", "Helena Prado", "pt", "editorial-classico",
                 "celular", "uma aventura de mar e poeira", capitulos)


def _ficha_do_livro_bom():
    return Ficha(
        personagens={"Marina": "a capitã", "Teodoro": "o imediato", "Inês Duarte": "a cartógrafa",
                     "Aurélio": "o faroleiro"},
        lugares={"Porto Velho": "o porto de onde partem", "Vale-Cinza": "o vale de pedra e poeira"},
        termos={"Farol-Mãe": "o farol que acende sozinho"},
        fatos=["o pai de Marina sabia do óleo sob o vale"])


def _livro_com(*textos, estados=None):
    capitulos = [Capitulo(n, f"Cap {n}", "p", (estados[n - 1] if estados else "pronto"), t)
                 for n, t in enumerate(textos, start=1)]
    return Livro("Livro", "Autora", "pt", "editorial-classico", "celular", "b", capitulos)


def _tipos(achados, tipo):
    return [a for a in achados if a.tipo == tipo]


@pytest.fixture
def livro():
    """Três capítulos curtos em que só Marina aparece: dá espaço para plantar um defeito."""
    return _livro_com("Marina acordou cedo e olhou o mar.", "Marina juntou as cordas no cais.",
                      "Marina fechou a porta da casa.")


@pytest.fixture
def livro_bom():
    return _livro_bom()


@pytest.fixture
def ficha_do_livro_bom():
    return _ficha_do_livro_bom()


@pytest.fixture
def ficha(ficha_do_livro_bom):
    return ficha_do_livro_bom


@pytest.fixture
def livro_completo_sem_resposta():
    return _livro_bom()


@pytest.fixture
def livro_com_capitulo_4_curto():
    livro = _livro_bom()
    palavras = livro.capitulos[3].texto.split()
    livro.capitulos[3].texto = " ".join(palavras[:len(palavras) * 3 // 10])
    return livro


# --- os cinco testes do brief -------------------------------------------------------------

def test_nome_proprio_que_nao_esta_na_ficha_vira_achado(livro):
    livro.capitulos[2].texto = "Marina olhou para Teodoro."
    ficha = Ficha(personagens={"Marina": "a capitã"})
    assert Achado("nome-fora-da-ficha", 3, "Teodoro") in verificar(livro, ficha)


def test_termo_grafado_diferente_do_que_a_ficha_fixou(livro):
    livro.capitulos[1].texto = "atravessaram o Vale Cinza"
    ficha = Ficha(termos={"Vale-Cinza": "o desfiladeiro ao norte"})
    assert any(a.tipo == "termo-grafado-diferente" for a in verificar(livro, ficha))


def test_pendencia_que_atravessa_o_livro_todo_sem_fechar(livro_completo_sem_resposta):
    ficha = Ficha(pendencias=["dizer quem matou o rei"])
    achados = verificar(livro_completo_sem_resposta, ficha)
    assert any(a.tipo == "pendencia-aberta" for a in achados)


def test_capitulo_30_por_cento_menor_que_os_outros_vira_achado(livro_com_capitulo_4_curto, ficha):
    assert any(a.tipo == "tamanho-fora-do-alvo" and a.capitulo == 4
               for a in verificar(livro_com_capitulo_4_curto, ficha))


def test_livro_coerente_nao_gera_achado_nenhum(livro_bom, ficha_do_livro_bom):
    assert verificar(livro_bom, ficha_do_livro_bom) == []


# --- nome-fora-da-ficha -------------------------------------------------------------------

def test_o_achado_do_nome_e_exatamente_o_do_brief(livro):
    livro.capitulos[2].texto = "Marina olhou para Teodoro."
    achados = _tipos(verificar(livro, Ficha(personagens={"Marina": "a capitã"})), "nome-fora-da-ficha")
    assert Achado("nome-fora-da-ficha", 3, "Teodoro") in achados


def test_nome_novo_e_reportado_uma_so_vez_no_primeiro_capitulo_onde_aparece():
    livro = _livro_com("nada", "Ela viu Teodoro ali.", "Depois, Teodoro riu.", "E Teodoro saiu.")
    achados = _tipos(verificar(livro, Ficha()), "nome-fora-da-ficha")
    assert achados == [Achado("nome-fora-da-ficha", 2, "Teodoro")]


def test_nome_que_esta_na_ficha_nunca_e_reportado():
    livro = _livro_com("Ela viu Marina ali.", "Depois, Marina riu.", "O Porto Velho dormia.")
    ficha = Ficha(personagens={"Marina": "a capitã"}, lugares={"Porto Velho": "o porto"})
    assert _tipos(verificar(livro, ficha), "nome-fora-da-ficha") == []


def test_nome_so_no_comeco_de_frase_nao_e_reportado():
    livro = _livro_com("Teodoro chegou. Teodoro riu! Teodoro? Teodoro… Disse: Teodoro voltou.\nTeodoro dormiu.")
    assert _tipos(verificar(livro, Ficha()), "nome-fora-da-ficha") == []


@pytest.mark.parametrize("texto", [
    '"Teodoro chegou", disse ela. "Teodoro riu."',
    "Ela parou. (Teodoro chegou). (Teodoro riu).",
    "Ela parou. — Teodoro chegou.",
    "Ela parou. – Teodoro chegou.",
    "Ela parou. - Teodoro chegou.",
    "Ela parou: “Teodoro chegou”.",
    "Ela parou. («Teodoro chegou»).",
])
def test_aspas_parenteses_e_travessao_depois_do_ponto_ainda_abrem_frase(texto):
    assert _tipos(verificar(_livro_com(texto), Ficha()), "nome-fora-da-ficha") == []


def test_nome_no_meio_da_frase_depois_de_virgula_e_reportado():
    achados = _tipos(verificar(_livro_com("Ele disse, Teodoro voltou."), Ficha()), "nome-fora-da-ficha")
    assert [a.detalhe for a in achados] == ["Teodoro"]


def test_sequencia_de_palavras_capitalizadas_e_um_nome_so():
    livro = _livro_com("Eles cruzaram o Vale Cinza ontem.")
    achados = _tipos(verificar(livro, Ficha()), "nome-fora-da-ficha")
    assert [a.detalhe for a in achados] == ["Vale Cinza"]


def test_sequencia_com_uma_palavra_desconhecida_e_reportada_inteira():
    livro = _livro_com("Ela encontrou Marina Alves.")
    achados = _tipos(verificar(livro, Ficha(personagens={"Marina": "a capitã"})), "nome-fora-da-ficha")
    assert [a.detalhe for a in achados] == ["Marina Alves"]


def test_as_palavras_da_chave_composta_ficam_todas_conhecidas():
    livro = _livro_com("Ela viu Marina, depois Alves, depois Alves Marina.")
    ficha = Ficha(personagens={"Marina Alves": "a capitã"})
    assert _tipos(verificar(livro, ficha), "nome-fora-da-ficha") == []


def test_palavras_do_titulo_e_do_autor_do_livro_sao_conhecidas():
    livro = _livro_com("Ela leu Helena Prado e depois falou do Vale Cinza.")
    livro.titulo, livro.autor = "A Travessia do Vale-Cinza", "Helena Prado"
    assert _tipos(verificar(livro, Ficha(termos={"Vale-Cinza": "x"})), "nome-fora-da-ficha") == []


def test_a_comparacao_do_nome_ignora_maiuscula_e_acento():
    livro = _livro_com("Ela chamou Ines, depois chamou Aurelio.")
    ficha = Ficha(personagens={"INÊS": "a cartógrafa", "aurélio": "o faroleiro"})
    assert _tipos(verificar(livro, ficha), "nome-fora-da-ficha") == []


def test_linha_de_titulo_em_markdown_nao_conta_como_nome():
    livro = _livro_com("# O Regresso de Teodoro\n\nNada de nomes aqui.")
    assert _tipos(verificar(livro, Ficha()), "nome-fora-da-ficha") == []


def test_letra_solta_e_sigla_nao_sao_nomes():
    livro = _livro_com("Ela disse que I think a NASA e a ONU ligaram para a OTAN.")
    assert _tipos(verificar(livro, Ficha()), "nome-fora-da-ficha") == []


def test_so_capitulos_prontos_e_com_texto_sao_examinados():
    livro = _livro_com("Ela viu Teodoro.", "Ela viu Rui.", "Ela viu Lia.", "",
                       estados=["pronto", "pendente", "erro", "pronto"])
    achados = _tipos(verificar(livro, Ficha()), "nome-fora-da-ficha")
    assert [a.detalhe for a in achados] == ["Teodoro"]


# --- termo-grafado-diferente --------------------------------------------------------------

def test_grafia_diferente_do_termo_e_achado_e_nao_e_nome_desconhecido():
    livro = _livro_com("Atravessaram o Vale Cinza ao amanhecer.")
    ficha = Ficha(termos={"Vale-Cinza": "o desfiladeiro"})
    achados = verificar(livro, ficha)
    assert [a.tipo for a in achados] == ["termo-grafado-diferente"]
    assert achados[0].capitulo == 1
    assert "Vale Cinza" in achados[0].detalhe and "Vale-Cinza" in achados[0].detalhe


def test_grafia_igual_a_da_ficha_nao_e_achado():
    livro = _livro_com("Atravessaram o Vale-Cinza ao amanhecer.")
    assert verificar(livro, Ficha(termos={"Vale-Cinza": "x"})) == []


def test_diferenca_so_na_primeira_letra_nao_conta():
    livro = _livro_com("o vale-Cinza era frio. Depois, o Vale-Cinza era quente.")
    assert _tipos(verificar(livro, Ficha(termos={"Vale-Cinza": "x"})), "termo-grafado-diferente") == []
    livro = _livro_com("a farinha e a Farinha.")
    assert _tipos(verificar(livro, Ficha(termos={"farinha": "x"})), "termo-grafado-diferente") == []


def test_acento_e_caixa_no_meio_do_termo_contam_como_grafia_diferente():
    livro = _livro_com("Ela amava a Ines Duarte, e a INES duarte.")
    ficha = Ficha(personagens={"Inês Duarte": "a cartógrafa"})
    achados = _tipos(verificar(livro, ficha), "termo-grafado-diferente")
    assert len(achados) == 2


def test_uma_grafia_errada_por_capitulo_mesmo_se_repetida():
    livro = _livro_com("Vale Cinza, Vale Cinza, Vale Cinza e vale cinza.", "Vale Cinza de novo.")
    achados = _tipos(verificar(livro, Ficha(termos={"Vale-Cinza": "x"})), "termo-grafado-diferente")
    assert sorted((a.capitulo, a.detalhe) for a in achados) == sorted(
        [(1, 'escrito "Vale Cinza", a ficha fixou "Vale-Cinza"'),
         (1, 'escrito "vale cinza", a ficha fixou "Vale-Cinza"'),
         (2, 'escrito "Vale Cinza", a ficha fixou "Vale-Cinza"')])


def test_termo_so_casa_em_limite_de_palavra():
    livro = _livro_com("A cerimônia foi solene, e o Sol nasceu. Ele disse: Solar, solo, sol.")
    assert _tipos(verificar(livro, Ficha(termos={"sol": "a estrela"})), "termo-grafado-diferente") == []


def test_termos_de_personagens_e_lugares_tambem_sao_conferidos():
    livro = _livro_com("Teo Dor chegou ao Porto-Velho.")
    ficha = Ficha(personagens={"Teo-Dor": "x"}, lugares={"Porto Velho": "y"})
    achados = _tipos(verificar(livro, ficha), "termo-grafado-diferente")
    assert len(achados) == 2


def test_termo_nao_casa_atravessando_pontuacao_ou_linha():
    livro = _livro_com("Fim do Vale.\nCinza, disse ele. Vale, Cinza.")
    assert _tipos(verificar(livro, Ficha(termos={"Vale-Cinza": "x"})), "termo-grafado-diferente") == []


@pytest.mark.parametrize("chave, texto", [
    ("Marina (capitã)", "Marina, capitã, chegou. Marina capitã também."),
    ("C++", "Ele escreveu em C e em C++."),
    ("[x]", "Marque o x e depois [x]."),
    ("Dr. Silva", "O Dr. Silva chegou; o Dr Silva não; o dr. silva sim."),
])
def test_chave_com_pontuacao_fica_fora_da_regra_de_grafia(chave, texto):
    achados = verificar(_livro_com(texto), Ficha(termos={chave: "x"}))
    assert _tipos(achados, "termo-grafado-diferente") == []


def test_chave_com_pontuacao_ainda_alimenta_os_nomes_conhecidos():
    livro = _livro_com("Ela encontrou Silva.")
    assert _tipos(verificar(livro, Ficha(termos={"Dr. Silva": "x"})), "nome-fora-da-ficha") == []


def test_apostrofo_reto_e_tipografico_sao_o_mesmo_caractere():
    livro = _livro_com("Ela viu d\u2019Ávila e depois d'Ávila.")
    for chave in ("d'Ávila", "d\u2019Ávila"):
        assert _tipos(verificar(livro, Ficha(personagens={chave: "x"})), "termo-grafado-diferente") == []


def test_virgula_entre_as_palavras_do_texto_nao_e_candidata_a_termo():
    livro = _livro_com("Fim do Vale, Cinza, disse ele. Vale. Cinza.")
    assert _tipos(verificar(livro, Ficha(termos={"Vale-Cinza": "x"})), "termo-grafado-diferente") == []


def test_espaco_no_lugar_do_hifen_continua_sendo_achado():
    livro = _livro_com("Atravessaram o Vale Cinza.")
    achados = _tipos(verificar(livro, Ficha(termos={"Vale-Cinza": "x"})), "termo-grafado-diferente")
    assert len(achados) == 1


# --- pendencia-aberta ---------------------------------------------------------------------

def test_pendencia_cada_uma_vira_um_achado_no_ultimo_capitulo(livro_bom, ficha_do_livro_bom):
    ficha_do_livro_bom.pendencias = ["quem matou o rei", "onde está o mapa"]
    achados = _tipos(verificar(livro_bom, ficha_do_livro_bom), "pendencia-aberta")
    assert achados == [Achado("pendencia-aberta", 5, "onde está o mapa"),
                       Achado("pendencia-aberta", 5, "quem matou o rei")]


def test_pendencia_em_livro_inacabado_e_o_estado_normal(livro_bom, ficha_do_livro_bom):
    livro_bom.capitulos[4].estado = "pendente"
    ficha_do_livro_bom.pendencias = ["quem matou o rei"]
    assert _tipos(verificar(livro_bom, ficha_do_livro_bom), "pendencia-aberta") == []


def test_livro_sem_capitulos_nao_tem_pendencia_aberta():
    livro = Livro("L", "A", "pt", "e", "celular", "b", [])
    assert verificar(livro, Ficha(pendencias=["x"])) == []


# --- tamanho-fora-do-alvo -----------------------------------------------------------------

def _livro_de_tamanhos(*tamanhos):
    return _livro_com(*[" ".join(["palavra"] * n) for n in tamanhos])


def test_tamanho_usa_a_mediana_e_o_corte_de_70_e_130_por_cento():
    livro = _livro_de_tamanhos(100, 100, 100, 69, 131, 70, 130)
    achados = _tipos(verificar(livro, Ficha()), "tamanho-fora-do-alvo")
    assert [a.capitulo for a in achados] == [4, 5]
    assert "69" in achados[0].detalhe and "100" in achados[0].detalhe


def test_alvo_e_a_mediana_e_nao_a_media():
    # mediana 100, média 130,7: o capítulo 6 (135) está fora da mediana e dentro da média,
    # o capítulo 7 (80) está dentro da mediana e fora da média
    livro = _livro_de_tamanhos(100, 100, 100, 100, 300, 135, 80)
    achados = _tipos(verificar(livro, Ficha()), "tamanho-fora-do-alvo")
    assert [a.capitulo for a in achados] == [5, 6]
    assert "alvo é 100" in achados[0].detalhe


def test_capitulo_pronto_sem_texto_ou_so_com_espacos_so_vira_capitulo_sem_texto():
    livro = _livro_com(*[" ".join(["palavra"] * 100)] * 3, "", "  \n\t ")
    assert verificar(livro, Ficha()) == [Achado("capitulo-sem-texto", 4, "Cap 4"),
                                         Achado("capitulo-sem-texto", 5, "Cap 5")]


def test_menos_de_tres_capitulos_nao_gera_achado_de_tamanho():
    assert verificar(_livro_de_tamanhos(10, 1000), Ficha()) == []
    assert _tipos(verificar(_livro_de_tamanhos(10, 100, 100), Ficha()), "tamanho-fora-do-alvo") != []


def test_capitulos_que_nao_estao_prontos_nao_entram_na_mediana():
    livro = _livro_de_tamanhos(100, 100, 100, 1)
    livro.capitulos[3].estado = "pendente"
    assert _tipos(verificar(livro, Ficha()), "tamanho-fora-do-alvo") == []


# --- resumo-fora-do-tamanho ---------------------------------------------------------------

def _palavras(n):
    return " ".join(["fio"] * n)


def test_resumo_so_e_conferido_quando_e_dado(livro_bom, ficha_do_livro_bom):
    assert _tipos(verificar(livro_bom, ficha_do_livro_bom), "resumo-fora-do-tamanho") == []
    assert _tipos(verificar(livro_bom, ficha_do_livro_bom, resumo=_palavras(5000)),
                  "resumo-fora-do-tamanho") != []


def test_resumo_acima_de_800_palavras_e_achado_do_livro_todo(livro_bom, ficha_do_livro_bom):
    assert _tipos(verificar(livro_bom, ficha_do_livro_bom, _palavras(RESUMO_MAXIMO_PALAVRAS)),
                  "resumo-fora-do-tamanho") == []
    achados = _tipos(verificar(livro_bom, ficha_do_livro_bom, _palavras(RESUMO_MAXIMO_PALAVRAS + 1)),
                     "resumo-fora-do-tamanho")
    assert len(achados) == 1 and achados[0].capitulo == 0 and "801" in achados[0].detalhe


def test_resumo_abaixo_de_400_so_conta_com_tres_capitulos_prontos(livro_bom, ficha_do_livro_bom):
    assert _tipos(verificar(livro_bom, ficha_do_livro_bom, _palavras(RESUMO_MINIMO_PALAVRAS)),
                  "resumo-fora-do-tamanho") == []
    achados = _tipos(verificar(livro_bom, ficha_do_livro_bom, _palavras(RESUMO_MINIMO_PALAVRAS - 1)),
                     "resumo-fora-do-tamanho")
    assert len(achados) == 1 and achados[0].capitulo == 0 and "399" in achados[0].detalhe
    for c in livro_bom.capitulos[CAPITULOS_PARA_EXIGIR_RESUMO_MINIMO - 1:]:
        c.estado = "pendente"
    assert _tipos(verificar(livro_bom, ficha_do_livro_bom, _palavras(10)), "resumo-fora-do-tamanho") == []
    assert _tipos(verificar(livro_bom, ficha_do_livro_bom, _palavras(RESUMO_MAXIMO_PALAVRAS + 1)),
                  "resumo-fora-do-tamanho") != []


# --- ficha-grande-demais ------------------------------------------------------------------

def _ficha_de_tamanho(caracteres):
    base = len(json.dumps(asdict(Ficha(fatos=[""])), ensure_ascii=False))
    return Ficha(fatos=["x" * (caracteres - base)])


def test_ficha_no_teto_passa_e_um_caractere_a_mais_vira_achado(livro_bom):
    assert len(json.dumps(asdict(_ficha_de_tamanho(TETO_FICHA_CARACTERES)), ensure_ascii=False)) \
        == TETO_FICHA_CARACTERES
    livro = _livro_com("Nada aqui.")
    assert verificar(livro, _ficha_de_tamanho(TETO_FICHA_CARACTERES)) == []
    achados = verificar(livro, _ficha_de_tamanho(TETO_FICHA_CARACTERES + 1))
    assert len(achados) == 1
    assert achados[0].tipo == "ficha-grande-demais" and achados[0].capitulo == 0
    assert str(TETO_FICHA_CARACTERES + 1) in achados[0].detalhe


# --- ordem e determinismo -----------------------------------------------------------------

def test_a_lista_vem_ordenada_por_capitulo_tipo_e_detalhe():
    livro = _livro_com("Ela viu Zeca e Rui.", "Ela leu o Vale Cinza.", "Ela viu Ana.")
    ficha = Ficha(termos={"Vale-Cinza": "x"}, pendencias=["b", "a"])
    achados = verificar(livro, ficha, resumo="curto")
    chaves = [(a.capitulo, a.tipo, a.detalhe) for a in achados]
    assert chaves == sorted(chaves)
    assert [a.capitulo for a in achados][:2] == [0, 1]
    assert [(a.tipo, a.detalhe) for a in achados if a.capitulo == 1] == [
        ("nome-fora-da-ficha", "Rui"), ("nome-fora-da-ficha", "Zeca")]
    assert verificar(livro, ficha, resumo="curto") == achados


def test_livro_grande_e_verificado_sem_travar():
    texto = ("Ele disse a Teodoro e a Marina Alves que o Vale Cinza esperava. " * 40 + "\n") * 5
    livro = _livro_com(*[texto] * 300)
    ficha = Ficha(personagens={f"Pessoa{i} Sobrenome": "x" for i in range(300)},
                  termos={"Vale-Cinza": "x"})
    achados = verificar(livro, ficha)
    assert any(a.tipo == "termo-grafado-diferente" and a.capitulo == 300 for a in achados)


def test_capitulo_cortado_pelo_limite_vira_achado():
    livro = _livro_com("Marina olhou o mar.", "Marina viu o cais.")
    livro.capitulos[1].cortado = True
    achados = _tipos(verificar(livro, Ficha(personagens={"Marina": "x"})), "capitulo-cortado")
    assert [(a.capitulo, a.detalhe) for a in achados] == [(2, livro.capitulos[1].titulo)]


# --- observações e nome parecido com a ficha ------------------------------------------------

from verificar import ACHADOS, OBSERVACOES, TIPOS, separar  # noqa: E402

NAO_FICCAO = (
    "Quando a Ana abriu a confeitaria em São Paulo, em 2019, o Instagram ainda era o melhor canal. "
    "Hoje ela vende pelo WhatsApp e pelo iFood, usa o Pix e emite nota como MEI. No Natal e na Páscoa "
    "o movimento dobra. Segundo o Sebrae, metade dos negócios fecha em dois anos; a Receita Federal "
    "e o Simples Nacional explicam parte disso. Como diz Deus sabe quem, o Brasil não é para amadores. "
    "Ela leu O Poder do Hábito e aplicou o método Kanban, que conheceu num curso da Fundação Getulio Vargas.")


def _livro_de_nao_ficcao():
    return Livro("Doces que vendem", "Ana Souza", "pt", "editorial-classico", "celular", "b",
                 [Capitulo(i, f"Cap {i}", "p", "pronto", NAO_FICCAO + f" Parte {i}.") for i in (1, 2, 3)])


FICHA_DE_NAO_FICCAO = Ficha(personagens={"Ana": "a confeiteira"}, lugares={"São Paulo": "onde fica a loja"})


def test_nome_fora_da_ficha_e_observacao_e_nao_achado():
    assert "nome-fora-da-ficha" in OBSERVACOES and "nome-fora-da-ficha" not in ACHADOS
    assert set(TIPOS) == set(ACHADOS) | set(OBSERVACOES) and not set(ACHADOS) & set(OBSERVACOES)


def test_paragrafo_de_nao_ficcao_nao_gera_achado_so_observacao():
    achados, observacoes = separar(verificar(_livro_de_nao_ficcao(), FICHA_DE_NAO_FICCAO))
    assert achados == []
    assert observacoes and {o.capitulo for o in observacoes} == {1}
    assert "Instagram" in {o.detalhe for o in observacoes}


@pytest.mark.parametrize("ficha, escrito, chave", [
    (Ficha(personagens={"Teodoro": "o imediato"}), "Teodósio", "Teodoro"),
    (Ficha(personagens={"Marta": "a capitã"}), "Marina", "Marta"),
    (Ficha(personagens={"Inês Duarte": "a cartógrafa"}), "Duarthe", "Inês Duarte"),
])
def test_nome_parecido_com_uma_chave_da_ficha_e_achado(ficha, escrito, chave):
    livro = _livro_com("Nada aqui.", f"Ela viu {escrito} no cais.", f"Depois, {escrito} saiu.")
    achados, observacoes = separar(verificar(livro, ficha))
    parecidos = _tipos(achados, "nome-parecido-com-a-ficha")
    assert len(parecidos) == 1 and parecidos[0].capitulo == 2
    assert f'"{escrito}"' in parecidos[0].detalhe and f'"{chave}"' in parecidos[0].detalhe
    assert escrito not in {o.detalhe for o in observacoes}


def test_brasil_nao_e_parecido_com_marta():
    livro = _livro_com("Ela saiu do Brasil com a Marta.")
    achados, observacoes = separar(verificar(livro, Ficha(personagens={"Marta": "a capitã"})))
    assert achados == [] and [o.detalhe for o in observacoes] == ["Brasil"]


def test_nome_diferente_sem_parecenca_continua_so_observacao():
    livro = _livro_com("Ela viu Rui no cais.")
    achados, observacoes = separar(verificar(livro, Ficha(personagens={"Teodoro": "x"})))
    assert achados == [] and [o.detalhe for o in observacoes] == ["Rui"]


def test_capitulo_pronto_sem_texto_e_achado():
    livro = _livro_com("Marina olhou o mar.", "", "   \n", estados=["pronto", "pronto", "pendente"])
    achados = _tipos(verificar(livro, Ficha(personagens={"Marina": "x"})), "capitulo-sem-texto")
    assert achados == [Achado("capitulo-sem-texto", 2, "Cap 2")]


def test_todo_achado_produzido_tem_um_tipo_conhecido(livro_bom, ficha_do_livro_bom):
    livro_bom.capitulos[0].texto = livro_bom.capitulos[0].texto.replace("Teodoro", "Teodósio")
    livro_bom.capitulos[2].texto = ""
    livro_bom.capitulos[3].cortado = True
    tipos = {a.tipo for a in verificar(livro_bom, ficha_do_livro_bom, resumo="curto")}
    assert tipos <= set(TIPOS)
    assert {"nome-parecido-com-a-ficha", "capitulo-sem-texto", "capitulo-cortado"} <= tipos
