import json

import pytest

from escrever import escrever_livro
from livro import Capitulo, Livro, carregar, salvar
from continuidade import ler_continuidade
from provedores import FalhaDoProvedor

FICHA_BOA = json.dumps({"personagens": {"Marina": "a capitã"}, "fatos": ["a torre caiu"]})


def _tipo(mensagens):
    """Diz o que o laço está pedindo, pela mensagem do usuário: capitulo, resumo ou ficha."""
    texto = mensagens[-1]["texto"]
    if texto.startswith("RESUMO ATUAL"):
        return "resumo"
    if texto.startswith("FICHA ATUAL"):
        return "ficha"
    return "capitulo"


def _numero(mensagens):
    # "Escreva o capítulo 3, ..."
    return int(mensagens[-1]["texto"].split()[3].rstrip(","))


class ProvedorBom:
    def gerar(self, modelo, mensagens, max_tokens):
        tipo = _tipo(mensagens)
        if tipo == "capitulo":
            return f"texto do capitulo {_numero(mensagens)}"
        if tipo == "resumo":
            return "resumo novo"
        return FICHA_BOA


class ProvedorQueFalhaNoTerceiro(ProvedorBom):
    def __init__(self):
        self.capitulos_pedidos = 0

    def gerar(self, modelo, mensagens, max_tokens):
        if _tipo(mensagens) == "capitulo":
            self.capitulos_pedidos += 1
            if self.capitulos_pedidos == 3:
                raise FalhaDoProvedor("HTTP 429: limite de uso excedido")
        return super().gerar(modelo, mensagens, max_tokens)


class ContadorDeChamadas:
    def __init__(self, interno):
        self.interno = interno
        self.capitulos_escritos = []

    def gerar(self, modelo, mensagens, max_tokens):
        if _tipo(mensagens) == "capitulo":
            self.capitulos_escritos.append(_numero(mensagens))
        return self.interno.gerar(modelo, mensagens, max_tokens)


class ProvedorQueDevolve(ProvedorBom):
    def __init__(self, texto):
        self.texto = texto

    def gerar(self, modelo, mensagens, max_tokens):
        if _tipo(mensagens) == "capitulo":
            return self.texto
        return super().gerar(modelo, mensagens, max_tokens)


class ProvedorComFichaQuebrada(ProvedorBom):
    def gerar(self, modelo, mensagens, max_tokens):
        if _tipo(mensagens) == "ficha":
            return "isto não é JSON {{{"
        return super().gerar(modelo, mensagens, max_tokens)


@pytest.fixture
def provedor_bom():
    return ProvedorBom()


@pytest.fixture
def provedor_que_falha_no_3():
    return ProvedorQueFalhaNoTerceiro()


@pytest.fixture
def provedor_com_ficha_quebrada():
    return ProvedorComFichaQuebrada()


@pytest.fixture
def provedor_que_devolve():
    return ProvedorQueDevolve


@pytest.fixture(autouse=True)
def livro_de_quatro(tmp_path):
    titulos = ["Um", "Dois", "Três", "Quatro"]
    capitulos = [Capitulo(i, t, f"escreva o capítulo {i}", "pendente") for i, t in enumerate(titulos, 1)]
    salvar(Livro("Título", "Autora", "pt", "editorial-classico", "6x9", "briefing", capitulos), tmp_path)


def test_grava_cada_capitulo_antes_de_comecar_o_proximo(tmp_path):
    vistos = []

    class Conferente(ProvedorBom):
        def gerar(self, modelo, mensagens, max_tokens):
            if _tipo(mensagens) == "capitulo":
                vistos.append(sorted(q.name for q in (tmp_path / "capitulos").glob("*.md")))
            return super().gerar(modelo, mensagens, max_tokens)

    escrever_livro(tmp_path, Conferente(), "m")
    assert vistos[0] == [] and vistos[1] == ["01-um.md"] and vistos[2] == ["01-um.md", "02-dois.md"]


def test_falha_no_meio_preserva_os_anteriores_e_marca_so_o_que_falhou(tmp_path, provedor_que_falha_no_3):
    escrever_livro(tmp_path, provedor_que_falha_no_3, "m")
    livro = carregar(tmp_path)
    assert [c.estado for c in livro.capitulos] == ["pronto", "pronto", "erro", "pendente"]
    assert "429" in livro.capitulos[2].erro
    assert livro.capitulos[0].texto == "texto do capitulo 1"


def test_rodar_de_novo_retoma_e_nao_reescreve_o_que_ja_estava_pronto(tmp_path, provedor_que_falha_no_3,
                                                                       provedor_bom):
    escrever_livro(tmp_path, provedor_que_falha_no_3, "m")
    contador = ContadorDeChamadas(provedor_bom)
    escrever_livro(tmp_path, contador, "m")
    assert contador.capitulos_escritos == [3, 4]
    livro = carregar(tmp_path)
    assert [c.estado for c in livro.capitulos] == ["pronto"] * 4
    assert livro.capitulos[2].erro == ""
    assert livro.capitulos[0].texto == "texto do capitulo 1"


def test_capitulo_vazio_ou_so_espacos_vira_erro_e_nao_pronto(tmp_path, provedor_que_devolve):
    escrever_livro(tmp_path, provedor_que_devolve("   \n  "), "m")
    livro = carregar(tmp_path)
    assert livro.capitulos[0].estado == "erro"
    assert livro.capitulos[0].erro
    assert [c.estado for c in livro.capitulos[1:]] == ["pendente"] * 3


def test_ficha_malformada_nao_derruba_o_capitulo(tmp_path, provedor_com_ficha_quebrada):
    escrever_livro(tmp_path, provedor_com_ficha_quebrada, "m")
    livro = carregar(tmp_path)
    assert livro.capitulos[0].estado == "pronto"
    assert [c.estado for c in livro.capitulos] == ["pronto"] * 4
    assert (tmp_path / "avisos.log").read_text(encoding="utf-8").strip() != ""


def test_ao_progredir_e_chamado_uma_vez_por_capitulo(tmp_path, provedor_bom):
    chamadas = []
    escrever_livro(tmp_path, provedor_bom, "m", ao_progredir=lambda n, t, e: chamadas.append((n, t, e)))
    assert chamadas == [(1, 4, "pronto"), (2, 4, "pronto"), (3, 4, "pronto"), (4, 4, "pronto")]


def test_falha_ao_resumir_mantem_o_capitulo_e_o_resumo_anterior(tmp_path):
    class SemResumo(ProvedorBom):
        def gerar(self, modelo, mensagens, max_tokens):
            if _tipo(mensagens) == "resumo":
                raise FalhaDoProvedor("HTTP 500")
            return super().gerar(modelo, mensagens, max_tokens)

    escrever_livro(tmp_path, SemResumo(), "m")
    assert [c.estado for c in carregar(tmp_path).capitulos] == ["pronto"] * 4
    ficha, resumo = ler_continuidade(tmp_path)
    assert resumo == "" and ficha.personagens == {"Marina": "a capitã"}
    assert "HTTP 500" in (tmp_path / "avisos.log").read_text(encoding="utf-8")


def test_retoma_capitulo_que_ficou_escrevendo_e_continua_do_resumo_em_disco(tmp_path, provedor_bom):
    escrever_livro(tmp_path, provedor_bom, "m")
    livro = carregar(tmp_path)
    livro.capitulos[3].estado = "escrevendo"
    salvar(livro, tmp_path)
    contador = ContadorDeChamadas(provedor_bom)
    escrever_livro(tmp_path, contador, "m")
    assert contador.capitulos_escritos == [4]
    assert ler_continuidade(tmp_path)[1] == "resumo novo"


def test_ao_progredir_recebe_erro_quando_o_capitulo_falha(tmp_path, provedor_que_falha_no_3):
    chamadas = []
    escrever_livro(tmp_path, provedor_que_falha_no_3, "m", ao_progredir=lambda n, t, e: chamadas.append((n, e)))
    assert chamadas == [(1, "pronto"), (2, "pronto"), (3, "erro")]


def test_capitulo_pronto_vai_a_disco_antes_do_resumo(tmp_path):
    class CaiNoResumo(ProvedorBom):
        def gerar(self, modelo, mensagens, max_tokens):
            if _tipo(mensagens) == "resumo":
                raise KeyboardInterrupt  # simula queda do processo
            return super().gerar(modelo, mensagens, max_tokens)

    with pytest.raises(KeyboardInterrupt):
        escrever_livro(tmp_path, CaiNoResumo(), "m")
    primeiro = carregar(tmp_path).capitulos[0]
    assert primeiro.estado == "pronto" and primeiro.texto == "texto do capitulo 1"


class ProvedorGravador(ProvedorBom):
    """Guarda as mensagens recebidas em cada um dos três tipos de chamada."""

    def __init__(self):
        self.recebidas = {"capitulo": [], "resumo": [], "ficha": []}

    def gerar(self, modelo, mensagens, max_tokens):
        self.recebidas[_tipo(mensagens)].append(mensagens)
        return super().gerar(modelo, mensagens, max_tokens)


def test_retomada_entrega_ao_modelo_o_resumo_e_a_ficha_que_estavam_em_disco(tmp_path):
    from continuidade import Ficha, salvar_continuidade
    salvar_continuidade(tmp_path, Ficha(personagens={"Zeferino": "o faroleiro cego"}),
                        "RESUMO-SEMENTE-QUE-SO-EXISTE-EM-DISCO")
    gravador = ProvedorGravador()
    escrever_livro(tmp_path, gravador, "m")
    junto = "\n".join(m["texto"] for m in gravador.recebidas["capitulo"][0])
    assert "RESUMO-SEMENTE-QUE-SO-EXISTE-EM-DISCO" in junto
    assert "Zeferino" in junto and "o faroleiro cego" in junto


def test_escrevendo_chega_ao_disco_antes_da_chamada_do_capitulo(tmp_path):
    vistos = []

    class ConfereEstado(ProvedorBom):
        def gerar(self, modelo, mensagens, max_tokens):
            if _tipo(mensagens) == "capitulo":
                numero = _numero(mensagens)
                dados = json.loads((tmp_path / "livro.json").read_text(encoding="utf-8"))
                vistos.append((numero, dados["capitulos"][numero - 1]["estado"]))
            return super().gerar(modelo, mensagens, max_tokens)

    escrever_livro(tmp_path, ConfereEstado(), "m")
    assert vistos == [(1, "escrevendo"), (2, "escrevendo"), (3, "escrevendo"), (4, "escrevendo")]
