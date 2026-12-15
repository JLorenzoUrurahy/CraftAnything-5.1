"""Um livro que sobrevive a ser interrompido: a marca da continuidade, a gravação atômica, a trava
de um escrever por vez e a recusa antes de pagar. Nenhum teste toca a rede."""
import json
import os
import re
import subprocess
import sys

import pytest

import arkenbook
import continuidade
import provedores
from continuidade import ler_continuidade
from escrever import ARQUIVO_TRAVA, escrever_livro
from livro import Capitulo, Livro, carregar, salvar


def _tipo(mensagens):
    texto = mensagens[-1]["texto"]
    if texto.startswith("RESUMO ATUAL"):
        return "resumo"
    if texto.startswith("FICHA ATUAL"):
        return "ficha"
    return "capitulo"


def _resumo_no_pedido(mensagens):
    """O resumo que o pedido de um capítulo levou ao modelo."""
    sistema = mensagens[0]["texto"]
    return sistema.partition("RESUMO DO QUE JÁ FOI ESCRITO\n")[2].partition("\n\nFICHA DE CONTINUIDADE")[0]


class Falso:
    """Capítulo: 'Texto de <título>.'; resumo: o atual mais '[<título>]'; ficha: só o fato do capítulo.

    O resumo diz, então, exatamente quais capítulos ele cobre e em que ordem. `cair_em=(tipo, título)`
    levanta KeyboardInterrupt nessa chamada, como um processo morto no meio dela."""

    def __init__(self, cair_em=None):
        self.cair_em = cair_em
        self.chamadas = []          # (tipo, título)
        self.resumos_pedidos = {}   # título do capítulo -> resumo que o pedido levou

    def gerar(self, modelo, mensagens, max_tokens):
        tipo = _tipo(mensagens)
        if tipo == "capitulo":
            titulo = re.match(r'Escreva o capítulo \d+, "(.+)"\.', mensagens[-1]["texto"]).group(1)
            self.resumos_pedidos[titulo] = _resumo_no_pedido(mensagens)
        else:
            novo = mensagens[-1]["texto"].partition("\n\nCAPÍTULO NOVO\n")[2]
            titulo = re.fullmatch(r"Texto de (.+)\.", novo).group(1)
        self.chamadas.append((tipo, titulo))
        if (tipo, titulo) == self.cair_em:
            raise KeyboardInterrupt
        if tipo == "capitulo":
            return f"Texto de {titulo}."
        if tipo == "resumo":
            atual = mensagens[-1]["texto"].partition("\n\nCAPÍTULO NOVO")[0].removeprefix("RESUMO ATUAL\n")
            atual = "" if atual == "(vazio)" else atual
            return f"{atual} [{titulo}]".strip()
        return json.dumps({"fatos": [f"fato de {titulo}"]})


def _livro(pasta, n=4):
    capitulos = [Capitulo(i, f"C{i}", f"escreva C{i}", "pendente") for i in range(1, n + 1)]
    salvar(Livro("T", "A", "pt", "editorial-classico", "6x9", "briefing", capitulos), pasta)
    return pasta


def _rodar_cli(pasta, falso, monkeypatch, *extra):
    monkeypatch.setattr(provedores, "criar", lambda nome: falso)
    try:
        return arkenbook.main(["escrever", str(pasta), "--provedor", "openai", "--modelo", "m", *extra])
    except SystemExit as saida:
        return saida.code


def _marca(pasta):
    return json.loads((pasta / "continuidade.json").read_text(encoding="utf-8"))["ate_capitulo"]


# --- A2: a marca e o laço único --------------------------------------------------------------

def test_escrever_grava_a_marca_depois_de_cada_capitulo(tmp_path):
    _livro(tmp_path)
    vistas = []

    class Espia(Falso):
        def gerar(self, modelo, mensagens, max_tokens):
            if _tipo(mensagens) == "capitulo" and (tmp_path / "continuidade.json").exists():
                vistas.append(_marca(tmp_path))
            return super().gerar(modelo, mensagens, max_tokens)

    escrever_livro(tmp_path, Espia(), "m")
    assert vistas == [1, 2, 3] and _marca(tmp_path) == 4
    assert ler_continuidade(tmp_path)[1] == "[C1] [C2] [C3] [C4]"


@pytest.mark.parametrize("onde", ["resumo", "ficha"])
def test_queda_na_memoria_do_capitulo_2_e_dobrada_antes_do_3(tmp_path, onde):
    _livro(tmp_path)
    with pytest.raises(KeyboardInterrupt):
        escrever_livro(tmp_path, Falso(cair_em=(onde, "C2")), "m")
    assert [c.estado for c in carregar(tmp_path).capitulos] == ["pronto", "pronto", "pendente", "pendente"]
    assert _marca(tmp_path) == 1

    falso = Falso()
    escrever_livro(tmp_path, falso, "m")
    assert falso.chamadas[:3] == [("resumo", "C2"), ("ficha", "C2"), ("capitulo", "C3")]
    assert falso.resumos_pedidos["C3"] == "[C1] [C2]"
    assert ("capitulo", "C2") not in falso.chamadas
    assert ler_continuidade(tmp_path)[1] == "[C1] [C2] [C3] [C4]"


def test_queda_na_memoria_do_ultimo_capitulo_e_retomada_sem_capitulo(tmp_path, monkeypatch, capsys):
    _livro(tmp_path)
    with pytest.raises(KeyboardInterrupt):
        escrever_livro(tmp_path, Falso(cair_em=("resumo", "C4")), "m")
    assert all(c.estado == "pronto" for c in carregar(tmp_path).capitulos)

    falso = Falso()
    assert _rodar_cli(tmp_path, falso, monkeypatch) == 0
    assert falso.chamadas == [("resumo", "C4"), ("ficha", "C4")]
    assert _marca(tmp_path) == 4

    terceiro = Falso()
    capsys.readouterr()
    assert _rodar_cli(tmp_path, terceiro, monkeypatch) == 0
    assert terceiro.chamadas == []
    assert "nada foi escrito" in capsys.readouterr().out


def test_capitulo_abaixo_da_marca_voltado_a_pendente_refaz_a_memoria(tmp_path, monkeypatch, capsys):
    _livro(tmp_path)
    escrever_livro(tmp_path, Falso(), "m")
    livro = carregar(tmp_path)
    livro.capitulos[1].estado = "pendente"
    salvar(livro, tmp_path, textos=False)

    falso = Falso()
    capsys.readouterr()
    assert _rodar_cli(tmp_path, falso, monkeypatch) == 0
    assert falso.chamadas == [("resumo", "C1"), ("ficha", "C1"), ("capitulo", "C2"), ("resumo", "C2"),
                              ("ficha", "C2"), ("resumo", "C3"), ("ficha", "C3"), ("resumo", "C4"),
                              ("ficha", "C4")]
    assert falso.resumos_pedidos["C2"] == "[C1]"
    assert ler_continuidade(tmp_path)[1] == "[C1] [C2] [C3] [C4]"
    linha = next(l for l in capsys.readouterr().out.splitlines() if "memória" in l)
    assert "3 capítulos" in linha and "duas chamadas" in linha


def test_continuidade_apagada_com_capitulos_prontos_refaz_a_memoria(tmp_path, monkeypatch, capsys):
    _livro(tmp_path)
    with pytest.raises(KeyboardInterrupt):
        escrever_livro(tmp_path, Falso(cair_em=("capitulo", "C3")), "m")
    (tmp_path / "continuidade.json").unlink()

    falso = Falso()
    capsys.readouterr()
    assert _rodar_cli(tmp_path, falso, monkeypatch) == 0
    assert falso.chamadas[:5] == [("resumo", "C1"), ("ficha", "C1"), ("resumo", "C2"), ("ficha", "C2"),
                                  ("capitulo", "C3")]
    assert falso.resumos_pedidos["C3"] == "[C1] [C2]"
    saida = capsys.readouterr().out
    assert any("memória" in l and "2 capítulos" in l and "duas chamadas" in l for l in saida.splitlines())


def test_tudo_pronto_sem_continuidade_refaz_a_memoria_em_vez_de_dizer_nada(tmp_path, monkeypatch, capsys):
    capitulos = [Capitulo(i, f"C{i}", "p", "pronto", f"Texto de C{i}.") for i in (1, 2)]
    salvar(Livro("T", "A", "pt", "editorial-classico", "6x9", "b", capitulos), tmp_path)
    falso = Falso()
    assert _rodar_cli(tmp_path, falso, monkeypatch) == 0
    assert falso.chamadas == [("resumo", "C1"), ("ficha", "C1"), ("resumo", "C2"), ("ficha", "C2")]
    assert "nada foi escrito" not in capsys.readouterr().out


def test_marca_acima_do_numero_de_capitulos_refaz_a_memoria(tmp_path):
    _livro(tmp_path, n=2)
    escrever_livro(tmp_path, Falso(), "m")
    dados = json.loads((tmp_path / "continuidade.json").read_text(encoding="utf-8"))
    dados["ate_capitulo"] = 7
    (tmp_path / "continuidade.json").write_text(json.dumps(dados), encoding="utf-8")
    falso = Falso()
    escrever_livro(tmp_path, falso, "m")
    assert falso.chamadas == [("resumo", "C1"), ("ficha", "C1"), ("resumo", "C2"), ("ficha", "C2")]
    assert _marca(tmp_path) == 2


def test_arquivo_antigo_sem_marca_cobre_os_prontos_do_comeco(tmp_path):
    _livro(tmp_path)
    with pytest.raises(KeyboardInterrupt):
        escrever_livro(tmp_path, Falso(cair_em=("capitulo", "C3")), "m")
    dados = json.loads((tmp_path / "continuidade.json").read_text(encoding="utf-8"))
    del dados["ate_capitulo"]
    (tmp_path / "continuidade.json").write_text(json.dumps(dados), encoding="utf-8")
    falso = Falso()
    escrever_livro(tmp_path, falso, "m")
    assert falso.chamadas[0] == ("capitulo", "C3")       # sem refazer nada
    assert falso.resumos_pedidos["C3"] == "[C1] [C2]"


def test_ficha_ilegivel_avanca_a_marca_e_nao_e_paga_de_novo(tmp_path):
    _livro(tmp_path, n=2)

    class FichaRuim(Falso):
        def gerar(self, modelo, mensagens, max_tokens):
            resposta = super().gerar(modelo, mensagens, max_tokens)
            return "não é json" if _tipo(mensagens) == "ficha" else resposta

    escrever_livro(tmp_path, FichaRuim(), "m")
    assert _marca(tmp_path) == 2 and (tmp_path / "avisos.log").exists()
    falso = Falso()
    escrever_livro(tmp_path, falso, "m")
    assert falso.chamadas == []


def test_capitulo_inserido_no_meio_de_livro_pronto_e_escrito_com_o_resumo_de_antes(tmp_path, monkeypatch, capsys):
    _livro(tmp_path, n=8)
    escrever_livro(tmp_path, Falso(), "m")
    novo = tmp_path / "novo-sumario.md"
    titulos = ["C1", "C2", "Novo", "C3", "C4", "C5", "C6", "C7", "C8"]
    novo.write_text("".join(f"## {t}\nescreva {t}\n" for t in titulos), encoding="utf-8")
    capsys.readouterr()
    assert arkenbook.main(["sumario", str(tmp_path), "--de", str(novo)]) == 0
    assert "memória" in capsys.readouterr().out
    assert _marca(tmp_path) == 0

    falso = Falso()
    assert _rodar_cli(tmp_path, falso, monkeypatch) == 0
    assert falso.resumos_pedidos["Novo"] == "[C1] [C2]"
    assert [t for tipo, t in falso.chamadas if tipo == "capitulo"] == ["Novo"]
    assert ler_continuidade(tmp_path)[1] == "[C1] [C2] [Novo] [C3] [C4] [C5] [C6] [C7] [C8]"


def test_sumario_que_so_renomeia_no_lugar_nao_mexe_na_memoria(tmp_path, capsys):
    _livro(tmp_path, n=3)
    escrever_livro(tmp_path, Falso(), "m")
    novo = tmp_path / "novo-sumario.md"
    novo.write_text("## C1\na\n## Outro nome\nb\n## C3\nc\n", encoding="utf-8")
    capsys.readouterr()
    assert arkenbook.main(["sumario", str(tmp_path), "--de", str(novo)]) == 0
    assert "memória" not in capsys.readouterr().out
    assert _marca(tmp_path) == 3


@pytest.mark.parametrize("titulos,extra", [(["C2", "C1", "C3"], []), (["C1", "C3"], ["--descartar"])])
def test_sumario_que_reordena_ou_descarta_zera_a_marca(tmp_path, capsys, titulos, extra):
    _livro(tmp_path, n=3)
    escrever_livro(tmp_path, Falso(), "m")
    novo = tmp_path / "novo-sumario.md"
    novo.write_text("".join(f"## {t}\nx\n" for t in titulos), encoding="utf-8")
    capsys.readouterr()
    assert arkenbook.main(["sumario", str(tmp_path), "--de", str(novo), *extra]) == 0
    linhas = [l for l in capsys.readouterr().out.splitlines() if "memória" in l]
    assert len(linhas) == 1 and "escrever" in linhas[0]
    assert _marca(tmp_path) == 0


# --- rodada 2: a chamada do resumo ou da ficha que falha não avança a marca -------------------

class FalhaNaMemoria(Falso):
    """Como o Falso, mas levanta FalhaDoProvedor nas chamadas em que `falhar(tipo, título)` é verdade."""

    def __init__(self, falhar):
        super().__init__()
        self.falhar = falhar

    def gerar(self, modelo, mensagens, max_tokens):
        resposta = super().gerar(modelo, mensagens, max_tokens)
        if self.falhar(*self.chamadas[-1]):
            raise provedores.FalhaDoProvedor("HTTP 429: limite de uso excedido")
        return resposta


def _memoria(pasta):
    return json.loads((pasta / "continuidade.json").read_text(encoding="utf-8"))


def test_falha_do_provedor_ao_refazer_a_memoria_nao_avanca_a_marca(tmp_path, monkeypatch, capsys):
    _livro(tmp_path)
    escrever_livro(tmp_path, Falso(), "m")
    livro = carregar(tmp_path)
    livro.capitulos[2].estado = "pendente"
    salvar(livro, tmp_path, textos=False)

    capsys.readouterr()
    falhando = FalhaNaMemoria(lambda tipo, titulo: tipo != "capitulo")
    assert _rodar_cli(tmp_path, falhando, monkeypatch) == 1
    captura = capsys.readouterr()
    linhas_de_erro = [l for l in captura.err.splitlines() if l.strip()]
    assert len(linhas_de_erro) <= 2 and "HTTP 429" in linhas_de_erro[0]
    assert "Todos os capítulos estão prontos" not in captura.out
    assert _marca(tmp_path) == 0
    assert falhando.chamadas == [("resumo", "C1")]

    falso = Falso()
    assert _rodar_cli(tmp_path, falso, monkeypatch) == 0
    assert falso.chamadas == [("resumo", "C1"), ("ficha", "C1"), ("resumo", "C2"), ("ficha", "C2"),
                              ("capitulo", "C3"), ("resumo", "C3"), ("ficha", "C3"), ("resumo", "C4"),
                              ("ficha", "C4")]
    assert falso.resumos_pedidos["C3"] == "[C1] [C2]"
    assert ler_continuidade(tmp_path)[1] == "[C1] [C2] [C3] [C4]" and _marca(tmp_path) == 4


def test_continuidade_apagada_e_provedor_falhando_sai_com_1(tmp_path, monkeypatch, capsys):
    _livro(tmp_path)
    escrever_livro(tmp_path, Falso(), "m")
    (tmp_path / "continuidade.json").unlink()

    capsys.readouterr()
    assert _rodar_cli(tmp_path, FalhaNaMemoria(lambda tipo, titulo: True), monkeypatch) == 1
    assert "Todos os capítulos estão prontos" not in capsys.readouterr().out
    assert not (tmp_path / "continuidade.json").exists() or _marca(tmp_path) < 4

    assert _rodar_cli(tmp_path, Falso(), monkeypatch) == 0
    ficha, resumo = ler_continuidade(tmp_path)
    assert resumo == "[C1] [C2] [C3] [C4]" and ficha.fatos and _marca(tmp_path) == 4


def test_falha_so_na_ficha_nao_grava_nem_o_resumo_do_capitulo(tmp_path, monkeypatch):
    _livro(tmp_path)
    falhando = FalhaNaMemoria(lambda tipo, titulo: (tipo, titulo) == ("ficha", "C2"))
    assert _rodar_cli(tmp_path, falhando, monkeypatch) == 1
    assert [c.estado for c in carregar(tmp_path).capitulos] == ["pronto", "pronto", "pendente", "pendente"]
    memoria = _memoria(tmp_path)
    assert memoria["ate_capitulo"] == 1 and memoria["resumo"] == "[C1]"
    assert memoria["ficha"]["fatos"] == ["fato de C1"]

    falso = Falso()
    assert _rodar_cli(tmp_path, falso, monkeypatch) == 0
    assert falso.chamadas[:3] == [("resumo", "C2"), ("ficha", "C2"), ("capitulo", "C3")]
    assert falso.chamadas.count(("resumo", "C2")) == 1 and falso.chamadas.count(("ficha", "C2")) == 1
    assert ("capitulo", "C2") not in falso.chamadas
    assert ler_continuidade(tmp_path)[1] == "[C1] [C2] [C3] [C4]"


def test_refazer_a_memoria_que_falha_no_capitulo_3_guarda_o_que_fez_ate_o_2(tmp_path, monkeypatch, capsys):
    _livro(tmp_path, n=5)
    escrever_livro(tmp_path, Falso(), "m")
    (tmp_path / "continuidade.json").unlink()

    falhando = FalhaNaMemoria(lambda tipo, titulo: (tipo, titulo) == ("resumo", "C3"))
    assert _rodar_cli(tmp_path, falhando, monkeypatch) == 1
    memoria = _memoria(tmp_path)
    assert memoria["ate_capitulo"] == 2 and memoria["resumo"] == "[C1] [C2]"
    assert memoria["ficha"]["fatos"] == ["fato de C1", "fato de C2"]

    capsys.readouterr()
    falso = Falso()
    assert _rodar_cli(tmp_path, falso, monkeypatch) == 0
    assert falso.chamadas == [("resumo", "C3"), ("ficha", "C3"), ("resumo", "C4"), ("ficha", "C4"),
                              ("resumo", "C5"), ("ficha", "C5")]
    assert "refeita" not in capsys.readouterr().out
    assert ler_continuidade(tmp_path)[1] == "[C1] [C2] [C3] [C4] [C5]"


# --- A1: só o que mudou, e texto do provedor sempre gravável ---------------------------------

def test_edicao_a_mao_de_um_capitulo_pronto_durante_a_escrita_sobrevive(tmp_path):
    _livro(tmp_path)

    class Edita(Falso):
        def gerar(self, modelo, mensagens, max_tokens):
            if mensagens[-1]["texto"].startswith('Escreva o capítulo 3,'):
                (tmp_path / "capitulos" / "01-c1.md").write_text("REVISADO PELA AUTORA", encoding="utf-8")
            return super().gerar(modelo, mensagens, max_tokens)

    escrever_livro(tmp_path, Edita(), "m")
    assert (tmp_path / "capitulos" / "01-c1.md").read_text(encoding="utf-8") == "REVISADO PELA AUTORA"


def test_substituto_solitario_na_resposta_do_provedor_nao_estraga_nada(tmp_path, monkeypatch):
    _livro(tmp_path, n=2)
    monkeypatch.setenv("ARKENBOOK_CHAVE_OPENAI", "k")

    def pedir(url, corpo, cabecalhos):
        usuario = corpo["messages"][-1]["content"]
        if usuario.startswith("FICHA ATUAL"):
            conteudo = json.loads('"{\\"fatos\\": [\\"emoji quebrado \\ud83d aqui\\"]}"')
        elif usuario.startswith("RESUMO ATUAL"):
            conteudo = "resumo"
        else:
            conteudo = json.loads('"texto com \\ud83d solto"')
        return {"choices": [{"message": {"content": conteudo}, "finish_reason": "stop"}]}

    monkeypatch.setattr(provedores, "_pedir", pedir)
    escrever_livro(tmp_path, provedores.criar("openai"), "m")
    livro = carregar(tmp_path)
    assert [c.estado for c in livro.capitulos] == ["pronto", "pronto"]
    for capitulo in livro.capitulos:
        assert capitulo.texto.startswith("texto com ") and "�" in capitulo.texto
    dados = json.loads((tmp_path / "continuidade.json").read_text(encoding="utf-8"))
    assert dados["ficha"]["fatos"] and dados["resumo"] == "resumo"


# --- A3: um escrever por vez, e a interrupção limpa ----------------------------------------------

def test_segundo_escrever_na_mesma_pasta_sai_com_2_e_nomeia_o_pid(tmp_path, monkeypatch, capsys):
    _livro(tmp_path)
    (tmp_path / ARQUIVO_TRAVA).write_text(str(os.getpid()), encoding="utf-8")
    falso = Falso()
    assert _rodar_cli(tmp_path, falso, monkeypatch) == 2
    erro = capsys.readouterr().err
    assert len(erro.strip().splitlines()) == 1 and str(os.getpid()) in erro
    assert falso.chamadas == []
    assert (tmp_path / ARQUIVO_TRAVA).exists()   # a trava é do outro processo: não é tocada


def test_trava_de_processo_morto_e_trocada_com_um_aviso(tmp_path, monkeypatch, capsys):
    _livro(tmp_path, n=1)
    morto = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"],
                           capture_output=True, text=True, check=True).stdout.strip()
    (tmp_path / ARQUIVO_TRAVA).write_text(morto, encoding="utf-8")
    assert _rodar_cli(tmp_path, Falso(), monkeypatch) == 0
    saida = capsys.readouterr().out
    assert any(morto in l and "trava" in l for l in saida.splitlines())
    assert not (tmp_path / ARQUIVO_TRAVA).exists()


def test_a_trava_existe_durante_a_escrita_e_some_depois(tmp_path, monkeypatch):
    _livro(tmp_path, n=1)
    vistas = []

    class Olha(Falso):
        def gerar(self, modelo, mensagens, max_tokens):
            vistas.append((tmp_path / ARQUIVO_TRAVA).read_text(encoding="utf-8"))
            return super().gerar(modelo, mensagens, max_tokens)

    assert _rodar_cli(tmp_path, Olha(), monkeypatch) == 0
    assert vistas and set(vistas) == {str(os.getpid())}
    assert not (tmp_path / ARQUIVO_TRAVA).exists()


def test_interrupcao_sai_com_130_numa_linha_e_solta_a_trava(tmp_path, monkeypatch, capsys):
    _livro(tmp_path)
    assert _rodar_cli(tmp_path, Falso(cair_em=("capitulo", "C2")), monkeypatch) == 130
    erro = capsys.readouterr().err
    assert erro.strip() == "interrompido; rode o mesmo comando para retomar"
    assert not (tmp_path / ARQUIVO_TRAVA).exists()


def test_cada_linha_de_progresso_e_despejada_na_hora(tmp_path, monkeypatch):
    _livro(tmp_path, n=2)
    impressas = []

    def espia(*args, **kwargs):
        impressas.append((" ".join(map(str, args)), kwargs.get("flush", False)))

    monkeypatch.setattr(arkenbook, "print", espia, raising=False)
    assert _rodar_cli(tmp_path, Falso(), monkeypatch) == 0
    assert impressas and all(flush for _, flush in impressas), impressas


def test_mensagem_de_livro_ocupado_nomeia_a_trava_e_diz_como_soltar(tmp_path, monkeypatch, capsys):
    _livro(tmp_path)
    (tmp_path / ARQUIVO_TRAVA).write_text(str(os.getpid()), encoding="utf-8")
    assert _rodar_cli(tmp_path, Falso(), monkeypatch) == 2
    erro = capsys.readouterr().err.strip()
    assert len(erro.splitlines()) == 1
    assert ARQUIVO_TRAVA in erro and "apague" in erro and "nenhum escrever" in erro


def test_no_windows_trava_existente_e_tida_como_ocupada_sem_chamar_os_kill(tmp_path, monkeypatch, capsys):
    import escrever
    _livro(tmp_path)
    morto = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"],
                           capture_output=True, text=True, check=True).stdout.strip()
    (tmp_path / ARQUIVO_TRAVA).write_text(morto, encoding="utf-8")

    def proibido(*args):
        raise AssertionError("no Windows os.kill(pid, 0) mata o processo")

    class OsDoWindows:
        """O os que o escrever vê: name "nt" e kill proibido; o resto é o os de verdade (o pathlib
        desta máquina não aceita os.name trocado no módulo inteiro)."""
        name = "nt"
        kill = staticmethod(proibido)

        def __getattr__(self, nome):
            return getattr(os, nome)

    monkeypatch.setattr(escrever, "os", OsDoWindows())
    with pytest.raises(escrever.LivroOcupado):
        with escrever.trava(tmp_path):
            pass
    monkeypatch.undo()
    assert (tmp_path / ARQUIVO_TRAVA).read_text(encoding="utf-8") == morto   # não foi trocada


def test_sumario_de_recusa_enquanto_um_escrever_roda(tmp_path, capsys):
    _livro(tmp_path, n=3)
    escrever_livro(tmp_path, Falso(), "m")
    (tmp_path / ARQUIVO_TRAVA).write_text(str(os.getpid()), encoding="utf-8")
    novo = tmp_path / "novo-sumario.md"
    novo.write_text("## C2\nx\n## C1\nx\n## C3\nx\n", encoding="utf-8")
    antes = (tmp_path / "livro.json").read_text(encoding="utf-8")
    capsys.readouterr()
    try:
        codigo = arkenbook.main(["sumario", str(tmp_path), "--de", str(novo)])
    except SystemExit as saida:
        codigo = saida.code
    assert codigo == 2
    erro = capsys.readouterr().err.strip()
    assert len(erro.splitlines()) == 1 and ARQUIVO_TRAVA in erro
    assert (tmp_path / "livro.json").read_text(encoding="utf-8") == antes
    assert _marca(tmp_path) == 3


def test_sumario_de_solta_a_trava_que_tomou(tmp_path):
    _livro(tmp_path, n=2)
    novo = tmp_path / "novo-sumario.md"
    novo.write_text("## C1\nx\n## C2\nx\n", encoding="utf-8")
    assert arkenbook.main(["sumario", str(tmp_path), "--de", str(novo)]) == 0
    assert not (tmp_path / ARQUIVO_TRAVA).exists()


# --- A4: falhar antes de pagar ----------------------------------------------------------------

def test_prompts_md_com_secao_quebrada_sai_com_2_sem_chamada_nenhuma(tmp_path, monkeypatch, capsys):
    _livro(tmp_path)
    ruim = tmp_path / "prompts-ruim.md"
    ruim.write_text("## PROMPT: resumo\nresuma\n\n## PROMPT ficha\nfaltou o dois-pontos\n", encoding="utf-8")
    monkeypatch.setattr(continuidade, "ARQUIVO_PROMPTS", ruim)
    falso = Falso()
    assert _rodar_cli(tmp_path, falso, monkeypatch) == 2
    erro = capsys.readouterr().err
    assert len(erro.strip().splitlines()) == 1 and "ficha" in erro
    assert falso.chamadas == []
    assert {c.estado for c in carregar(tmp_path).capitulos} == {"pendente"}


# --- rodada 3: o texto da falha repetida e a ordem do aviso da memória refeita -----------------

def test_aviso_da_memoria_refeita_sai_antes_da_primeira_gravacao(tmp_path, monkeypatch):
    import escrever
    _livro(tmp_path)
    escrever_livro(tmp_path, Falso(), "m")
    (tmp_path / "continuidade.json").unlink()
    eventos = []
    original = escrever.salvar_continuidade

    def espia(pasta, ficha, resumo, ate_capitulo=None):
        eventos.append(("grava", ate_capitulo))
        return original(pasta, ficha, resumo, ate_capitulo=ate_capitulo)

    monkeypatch.setattr(escrever, "salvar_continuidade", espia)
    escrever_livro(tmp_path, Falso(), "m", ao_avisar=lambda linha: eventos.append(("aviso", linha)))
    assert eventos[0][0] == "aviso" and "refeita" in eventos[0][1]
    assert eventos[1] == ("grava", 0)


def test_falha_na_memoria_diz_que_repetir_continua_e_que_o_erro_repetido_pede_outro_modelo_auxiliar(
        tmp_path, monkeypatch, capsys):
    _livro(tmp_path)
    falhando = FalhaNaMemoria(lambda tipo, titulo: tipo == "resumo")
    assert _rodar_cli(tmp_path, falhando, monkeypatch) == 1
    erro = capsys.readouterr().err.strip()
    assert len(erro.splitlines()) <= 2
    assert "--modelo-auxiliar" in erro and "de novo" in erro
