import json
from dataclasses import asdict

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


def test_falha_ao_resumir_para_a_rodada_com_o_capitulo_pronto_e_sem_tocar_na_memoria(tmp_path):
    class SemResumo(ProvedorBom):
        def gerar(self, modelo, mensagens, max_tokens):
            if _tipo(mensagens) == "resumo":
                raise FalhaDoProvedor("HTTP 500")
            return super().gerar(modelo, mensagens, max_tokens)

    with pytest.raises(FalhaDoProvedor, match="HTTP 500"):
        escrever_livro(tmp_path, SemResumo(), "m")
    assert [c.estado for c in carregar(tmp_path).capitulos] == ["pronto", "pendente", "pendente", "pendente"]
    assert not (tmp_path / "continuidade.json").exists()
    assert not (tmp_path / "avisos.log").exists()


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


# --- o que já se esperava e faltava testar -----------------------------------------------------

def test_resumo_vazio_mantem_o_anterior_e_avisa(tmp_path):
    class ResumoVazioNoDois(ProvedorBom):
        def gerar(self, modelo, mensagens, max_tokens):
            if _tipo(mensagens) == "resumo" and "texto do capitulo 2" in mensagens[-1]["texto"]:
                return "   "
            return super().gerar(modelo, mensagens, max_tokens)

    vistos = []

    class Espia(ResumoVazioNoDois):
        def gerar(self, modelo, mensagens, max_tokens):
            if _tipo(mensagens) == "capitulo" and _numero(mensagens) == 3:
                vistos.append(ler_continuidade(tmp_path)[1])
            return super().gerar(modelo, mensagens, max_tokens)

    escrever_livro(tmp_path, Espia(), "m")
    assert vistos == ["resumo novo"]   # o do capítulo 1 ficou
    assert "capítulo 2: resumo vazio" in (tmp_path / "avisos.log").read_text(encoding="utf-8")


def test_ficha_malformada_mantem_a_ficha_anterior(tmp_path):
    class QuebraNaSegunda(ProvedorBom):
        def gerar(self, modelo, mensagens, max_tokens):
            if _tipo(mensagens) == "ficha" and "texto do capitulo 1" not in mensagens[-1]["texto"]:
                return "isto não é JSON {{{"
            return super().gerar(modelo, mensagens, max_tokens)

    escrever_livro(tmp_path, QuebraNaSegunda(), "m")
    ficha, _ = ler_continuidade(tmp_path)
    assert ficha.personagens == {"Marina": "a capitã"} and ficha.fatos == ["a torre caiu"]


def test_aviso_no_avisos_log_sai_numa_linha_sem_caractere_de_controle(tmp_path):
    from escrever import _avisar
    for _ in range(4):
        _avisar(tmp_path, 1, "erro\x1b[2J com\nduas linhas‮")
    linhas = (tmp_path / "avisos.log").read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 4
    assert all("\x1b" not in l and "‮" not in l for l in linhas)
    assert "erro[2J com duas linhas" in linhas[0]


# --- B1: o limite do modelo ---------------------------------------------------------------------

class Cortador(ProvedorBom):
    """Diz, como um provedor de verdade, se a última resposta parou no limite de tokens."""

    def __init__(self, cortar=(), capitulos=None):
        self.cortar = set(cortar)
        self.capitulos = capitulos   # só estes números de capítulo vêm cortados
        self.cortado = False

    def gerar(self, modelo, mensagens, max_tokens):
        tipo = _tipo(mensagens)
        self.cortado = tipo in self.cortar and (
            self.capitulos is None or tipo != "capitulo" or _numero(mensagens) in self.capitulos)
        if self.cortado and tipo == "resumo":
            return "resumo pela met"
        if self.cortado and tipo == "ficha":
            return '{"personagens": {"Rui": "o irmão"}}'
        return super().gerar(modelo, mensagens, max_tokens)


def test_capitulo_cortado_fica_pronto_marcado_e_avisado(tmp_path):
    avisos = []
    escrever_livro(tmp_path, Cortador(cortar={"capitulo"}, capitulos={2}), "m", ao_avisar=avisos.append)
    livro = carregar(tmp_path)
    assert [c.estado for c in livro.capitulos] == ["pronto"] * 4
    assert [c.cortado for c in livro.capitulos] == [False, True, False, False]
    assert livro.capitulos[1].texto == "texto do capitulo 2"
    dados = json.loads((tmp_path / "livro.json").read_text(encoding="utf-8"))
    assert dados["capitulos"][1]["cortado"] is True and "cortado" not in dados["capitulos"][0]
    assert len(avisos) == 1 and "capítulo 2" in avisos[0] and "limite" in avisos[0]
    assert "capítulo 2:" in (tmp_path / "avisos.log").read_text(encoding="utf-8")


def test_capitulo_reescrito_sem_corte_perde_a_marca_de_cortado(tmp_path):
    escrever_livro(tmp_path, Cortador(cortar={"capitulo"}, capitulos={4}), "m")
    livro = carregar(tmp_path)
    livro.capitulos[3].estado = "pendente"
    salvar(livro, tmp_path, textos=False)
    escrever_livro(tmp_path, ProvedorBom(), "m")
    assert carregar(tmp_path).capitulos[3].cortado is False


def test_livro_json_antigo_sem_o_campo_cortado_carrega(tmp_path):
    dados = json.loads((tmp_path / "livro.json").read_text(encoding="utf-8"))
    assert all("cortado" not in c for c in dados["capitulos"])
    assert all(c.cortado is False for c in carregar(tmp_path).capitulos)


@pytest.mark.parametrize("tipo", ["resumo", "ficha"])
def test_resumo_ou_ficha_cortados_mantem_o_anterior_e_avisam(tmp_path, tipo):
    escrever_livro(tmp_path, Cortador(cortar={tipo}), "m")
    ficha, resumo = ler_continuidade(tmp_path)
    if tipo == "resumo":
        assert resumo == ""
    else:
        assert ficha.personagens == {}
    log = (tmp_path / "avisos.log").read_text(encoding="utf-8")
    assert log.count("cortado pelo limite") == 4


def test_cada_chamada_manda_o_seu_limite_de_tokens(tmp_path):
    vistos = {}

    class Mede(ProvedorBom):
        def gerar(self, modelo, mensagens, max_tokens):
            vistos.setdefault(_tipo(mensagens), set()).add(max_tokens)
            return super().gerar(modelo, mensagens, max_tokens)

    escrever_livro(tmp_path, Mede(), "m")
    assert vistos == {"capitulo": {8000}, "resumo": {2000}, "ficha": {3000}}


# --- B3: um modelo mais barato para a memória ----------------------------------------------------

def test_modelo_auxiliar_faz_o_resumo_e_a_ficha_inclusive_ao_refazer(tmp_path):
    modelos = []

    class Anota(ProvedorBom):
        def gerar(self, modelo, mensagens, max_tokens):
            modelos.append((_tipo(mensagens), modelo))
            return super().gerar(modelo, mensagens, max_tokens)

    escrever_livro(tmp_path, Anota(), "grande", modelo_auxiliar="pequeno")
    assert {m for t, m in modelos if t == "capitulo"} == {"grande"}
    assert {m for t, m in modelos if t != "capitulo"} == {"pequeno"}
    (tmp_path / "continuidade.json").unlink()
    modelos.clear()
    escrever_livro(tmp_path, Anota(), "grande", modelo_auxiliar="pequeno")
    assert len(modelos) == 8 and {m for _, m in modelos} == {"pequeno"}


def test_sem_modelo_auxiliar_tudo_usa_o_modelo(tmp_path):
    modelos = set()

    class Anota(ProvedorBom):
        def gerar(self, modelo, mensagens, max_tokens):
            modelos.add(modelo)
            return super().gerar(modelo, mensagens, max_tokens)

    escrever_livro(tmp_path, Anota(), "grande")
    assert modelos == {"grande"}


# --- B2: a ficha pede só o que mudou --------------------------------------------------------------

def test_trinta_capitulos_de_ficha_por_diferenca_acumulam_tudo(tmp_path):
    from verificar import TETO_FICHA_CARACTERES, verificar
    capitulos = [Capitulo(i, f"Cap {i}", f"escreva {i}", "pendente") for i in range(1, 31)]
    salvar(Livro("T", "A", "pt", "editorial-classico", "6x9", "b", capitulos), tmp_path)
    tamanhos, abertas = [], []

    class SoADiferenca(ProvedorBom):
        def gerar(self, modelo, mensagens, max_tokens):
            tipo = _tipo(mensagens)
            if tipo != "ficha":
                return super().gerar(modelo, mensagens, max_tokens)
            atual = json.loads(mensagens[-1]["texto"].partition("\n\nCAPÍTULO NOVO\n")[0]
                               .removeprefix("FICHA ATUAL\n"))
            tamanhos.append(len(json.dumps(atual, ensure_ascii=False)))
            abertas.append(atual["pendencias"])
            n = int(mensagens[-1]["texto"].rsplit(" ", 1)[1])
            pendencias = [p for p in atual["pendencias"] if not (n == 25 and p == "o mapa roubado")]
            if n == 2:
                pendencias.append("o mapa roubado")
            return json.dumps({
                "fatos": [f"No capítulo {n}, fato {i}: a comitiva atravessou o desfiladeiro e perdeu "
                          f"duas mulas na travessia." for i in range(6)],
                "personagens": {f"Personagem {n}": "descrição curta com traços e estado atual"},
                "pendencias": pendencias,
            }, ensure_ascii=False)

    escrever_livro(tmp_path, SoADiferenca(), "m")
    ficha, _ = ler_continuidade(tmp_path)
    assert len(ficha.fatos) == 180 and len(ficha.personagens) == 30
    assert abertas[2] == ["o mapa roubado"] and abertas[24] == ["o mapa roubado"]   # antes dos caps. 3 e 25
    assert ficha.pendencias == []                                                   # fechada no 25
    achados = [a for a in verificar(carregar(tmp_path), ficha) if a.tipo == "ficha-grande-demais"]
    assert len(json.dumps(asdict(ficha), ensure_ascii=False)) > TETO_FICHA_CARACTERES
    assert len(achados) == 1
    assert tamanhos[1] < TETO_FICHA_CARACTERES   # no começo a ficha era pequena


def test_prompt_da_ficha_pede_so_o_que_o_capitulo_trouxe_e_as_pendencias_completas():
    from continuidade import carregar_prompt
    texto = carregar_prompt("ficha")
    assert "Não devolva apenas as diferenças" not in texto
    assert "somente o que este capítulo acrescentou ou mudou" in texto
    assert "lista completa" in texto


# --- rodada 2: capítulo vazio e cortado -----------------------------------------------------------

class GastaOLimitePensando(ProvedorBom):
    """O capítulo volta vazio e cortado: o modelo gastou o limite inteiro antes de escrever."""

    cortado = False

    def gerar(self, modelo, mensagens, max_tokens):
        self.cortado = _tipo(mensagens) == "capitulo"
        return "" if self.cortado else super().gerar(modelo, mensagens, max_tokens)


def test_capitulo_vazio_e_cortado_diz_que_o_modelo_gastou_o_limite_e_sugere_outro_modelo(tmp_path):
    escrever_livro(tmp_path, GastaOLimitePensando(), "m")
    capitulo = carregar(tmp_path).capitulos[0]
    assert capitulo.estado == "erro"
    assert "limite" in capitulo.erro and "outro modelo" in capitulo.erro and "pensando" in capitulo.erro
    assert "de novo" not in capitulo.erro


def test_capitulo_vazio_sem_corte_continua_sendo_resposta_vazia(tmp_path):
    escrever_livro(tmp_path, ProvedorQueDevolve(""), "m")
    capitulo = carregar(tmp_path).capitulos[0]
    assert capitulo.estado == "erro" and "vazio" in capitulo.erro and "outro modelo" not in capitulo.erro
