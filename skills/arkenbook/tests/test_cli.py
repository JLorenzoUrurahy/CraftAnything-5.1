"""Testes da linha de comando. Nenhum toca a rede: o provedor é trocado por um falso."""
import json

import pytest

import arkenbook
import provedores
from livro import Capitulo, Livro, caminho_capitulo, carregar, salvar


def rodar(*args):
    """Chama o main do arkenbook.py e devolve o código de saída."""
    try:
        return arkenbook.main(list(args))
    except SystemExit as saida:   # o argparse sai assim em erro de uso
        return saida.code


def _livro_de_exemplo():
    return Livro(
        titulo="T", autor="A", idioma="pt", estilo="editorial-classico", formato="celular",
        briefing="tom leve",
        capitulos=[
            Capitulo(1, "Um", "fale do um", "pronto", texto="# Um\n\nTexto do primeiro capítulo."),
            Capitulo(2, "Dois", "fale do dois", "pendente"),
        ])


@pytest.fixture
def livro_em_tmp(tmp_path):
    salvar(_livro_de_exemplo(), tmp_path)
    return tmp_path


class ProvedorFalso:
    def __init__(self, falhar_no=None):
        self.chamadas = []
        self.falhar_no = falhar_no

    def listar_modelos(self):
        return ["zeta", "alfa"]

    def gerar(self, modelo, mensagens, max_tokens):
        self.chamadas.append(modelo)
        if self.falhar_no is not None and len(self.chamadas) == self.falhar_no:
            raise provedores.FalhaDoProvedor("429 do provedor")
        return "texto gerado"


# --- os cinco testes do brief -------------------------------------------------------------

def test_novo_cria_livro_json_com_os_capitulos_do_briefing(tmp_path):
    (tmp_path / "b.md").write_text("tom leve\n#CAP1 Um\na\n#CAP2 Dois\nb", encoding="utf-8")
    assert rodar("novo", str(tmp_path), "--briefing", str(tmp_path / "b.md"),
                 "--titulo", "T", "--autor", "A") == 0
    livro = carregar(tmp_path)
    assert livro.briefing == "tom leve"
    assert [c.titulo for c in livro.capitulos] == ["Um", "Dois"]


def test_novo_sem_marcador_avisa_que_falta_sumario(tmp_path, capsys):
    (tmp_path / "b.md").write_text("um livro sobre bolos", encoding="utf-8")
    rodar("novo", str(tmp_path), "--briefing", str(tmp_path / "b.md"), "--titulo", "T", "--autor", "A")
    assert carregar(tmp_path).capitulos == []
    assert "sumario" in capsys.readouterr().out.lower()


@pytest.mark.usefixtures("livro_em_tmp")
def test_status_mostra_a_mensagem_de_erro_do_capitulo_que_falhou(tmp_path, capsys):
    livro = carregar(tmp_path)
    livro.capitulos[0].estado, livro.capitulos[0].erro = "erro", "429 do provedor"
    salvar(livro, tmp_path)
    rodar("status", str(tmp_path))
    assert "429 do provedor" in capsys.readouterr().out


def test_erro_de_uso_sai_com_codigo_2(tmp_path):
    assert rodar("novo", str(tmp_path), "--briefing", str(tmp_path / "nao-existe.md")) == 2


@pytest.mark.usefixtures("livro_em_tmp")
def test_exportar_pdf_gera_o_arquivo(tmp_path):
    assert rodar("exportar", str(tmp_path), "--pdf") == 0
    assert (tmp_path / "livro.pdf").read_bytes().startswith(b"%PDF-")


# --- novo ---------------------------------------------------------------------------------

def _briefing(tmp_path, texto="tom leve\n#CAP1 Um\na\n#CAP2 Dois\nb"):
    arquivo = tmp_path / "b.md"
    arquivo.write_text(texto, encoding="utf-8")
    return str(arquivo)


def test_novo_lista_os_capitulos_detectados(tmp_path, capsys):
    pasta = tmp_path / "livro"
    assert rodar("novo", str(pasta), "--briefing", _briefing(tmp_path), "--titulo", "T", "--autor", "A") == 0
    saida = capsys.readouterr().out
    assert "2 capítulos" in saida
    assert "Um" in saida and "Dois" in saida


def test_novo_usa_os_padroes(tmp_path):
    pasta = tmp_path / "livro"
    rodar("novo", str(pasta), "--briefing", _briefing(tmp_path), "--titulo", "T", "--autor", "A")
    livro = carregar(pasta)
    assert (livro.estilo, livro.formato, livro.idioma) == ("editorial-classico", "celular", "pt")


@pytest.mark.parametrize("opcao,valor", [("--formato", "a3"), ("--idioma", "fr"), ("--estilo", "inexistente")])
def test_novo_recusa_opcao_invalida(tmp_path, capsys, opcao, valor):
    pasta = tmp_path / "livro"
    assert rodar("novo", str(pasta), "--briefing", _briefing(tmp_path), "--titulo", "T",
                 "--autor", "A", opcao, valor) == 2
    assert not (pasta / "livro.json").exists()
    assert capsys.readouterr().err.strip()


def test_novo_nao_sobrescreve_um_livro(livro_em_tmp, capsys):
    antes = (livro_em_tmp / "livro.json").read_bytes()
    assert rodar("novo", str(livro_em_tmp), "--briefing", _briefing(livro_em_tmp),
                 "--titulo", "Outro", "--autor", "A") == 2
    assert (livro_em_tmp / "livro.json").read_bytes() == antes


# --- sumario ------------------------------------------------------------------------------

def test_sumario_mostra_numero_titulo_e_estado(livro_em_tmp, capsys):
    assert rodar("sumario", str(livro_em_tmp)) == 0
    saida = capsys.readouterr().out
    assert "1" in saida and "Um" in saida and "pronto" in saida
    assert "Dois" in saida and "pendente" in saida


def test_sumario_de_substitui_a_lista_antes_de_escrever_algo(tmp_path):
    (tmp_path / "b.md").write_text("tom\n#CAP1 Um\na", encoding="utf-8")
    rodar("novo", str(tmp_path), "--briefing", str(tmp_path / "b.md"), "--titulo", "T", "--autor", "A")
    (tmp_path / "s.md").write_text("ignorado\n## Alfa\npa\n## Beta\npb\n## Gama\npc", encoding="utf-8")
    assert rodar("sumario", str(tmp_path), "--de", str(tmp_path / "s.md")) == 0
    livro = carregar(tmp_path)
    assert [c.titulo for c in livro.capitulos] == ["Alfa", "Beta", "Gama"]
    assert [c.numero for c in livro.capitulos] == [1, 2, 3]
    assert {c.estado for c in livro.capitulos} == {"pendente"}
    assert livro.briefing == "tom"   # o texto antes do primeiro marcador do arquivo é ignorado


def test_sumario_de_avisa_do_texto_antes_do_primeiro_marcador(livro_em_tmp, capsys):
    (livro_em_tmp / "s.md").write_text("conversa solta\n## Um\npa\n## Dois\npb", encoding="utf-8")
    assert rodar("sumario", str(livro_em_tmp), "--de", str(livro_em_tmp / "s.md")) == 0
    assert "ignorado" in capsys.readouterr().out


def _arquivo_de_sumario(pasta, *titulos):
    arquivo = pasta / "novo-sumario.md"
    arquivo.write_text("".join(f"## {t}\nprompt de {t}\n" for t in titulos), encoding="utf-8")
    return str(arquivo)


def test_sumario_de_renomeia_no_lugar_e_mantem_o_texto(livro_em_tmp, capsys):
    velho = caminho_capitulo(carregar(livro_em_tmp).capitulos[0], livro_em_tmp)
    assert velho.exists()
    assert rodar("sumario", str(livro_em_tmp), "--de", _arquivo_de_sumario(livro_em_tmp, "Um novo", "Dois")) == 0
    livro = carregar(livro_em_tmp)
    assert livro.capitulos[0].titulo == "Um novo"
    assert livro.capitulos[0].estado == "pronto"
    assert livro.capitulos[0].texto == "# Um\n\nTexto do primeiro capítulo."
    assert livro.capitulos[0].prompt == "prompt de Um novo"
    assert not velho.exists()
    assert caminho_capitulo(livro.capitulos[0], livro_em_tmp).exists()
    assert 'capítulo 1: título mudou de "Um" para "Um novo", texto mantido' in capsys.readouterr().out


def test_sumario_de_com_capitulo_inserido_mantem_cada_texto_no_seu_titulo(livro_em_tmp):
    livro = carregar(livro_em_tmp)
    livro.capitulos[1].estado, livro.capitulos[1].texto = "pronto", "texto do dois"
    salvar(livro, livro_em_tmp)
    assert rodar("sumario", str(livro_em_tmp), "--de",
                 _arquivo_de_sumario(livro_em_tmp, "Um", "Meio", "dois")) == 0
    novo = carregar(livro_em_tmp)
    assert [(c.numero, c.titulo, c.estado) for c in novo.capitulos] == [
        (1, "Um", "pronto"), (2, "Meio", "pendente"), (3, "dois", "pronto")]
    assert novo.capitulos[0].texto == "# Um\n\nTexto do primeiro capítulo."
    assert novo.capitulos[2].texto == "texto do dois"
    nomes = sorted(p.name for p in (livro_em_tmp / "capitulos").glob("*.md"))
    assert nomes == ["01-um.md", "03-dois.md"]   # o 02-dois.md velho foi removido


def test_sumario_de_recusa_apagar_capitulo_escrito(livro_em_tmp, capsys):
    json_antes = (livro_em_tmp / "livro.json").read_bytes()
    md = caminho_capitulo(carregar(livro_em_tmp).capitulos[0], livro_em_tmp)
    md_antes = md.read_bytes()
    assert rodar("sumario", str(livro_em_tmp), "--de", _arquivo_de_sumario(livro_em_tmp, "Dois")) == 2
    assert (livro_em_tmp / "livro.json").read_bytes() == json_antes
    assert md.read_bytes() == md_antes
    erro = capsys.readouterr().err
    assert "Um" in erro and "--descartar" in erro


def test_sumario_de_descartar_apaga_o_texto_e_o_arquivo(livro_em_tmp, capsys):
    md = caminho_capitulo(carregar(livro_em_tmp).capitulos[0], livro_em_tmp)
    assert rodar("sumario", str(livro_em_tmp), "--de", _arquivo_de_sumario(livro_em_tmp, "Dois"),
                 "--descartar") == 0
    assert not md.exists()
    assert [c.titulo for c in carregar(livro_em_tmp).capitulos] == ["Dois"]
    assert "Um" in capsys.readouterr().out


def test_sumario_de_nao_apaga_o_que_nao_e_arquivo_de_capitulo(livro_em_tmp):
    estranho = livro_em_tmp / "capitulos" / "anotacoes.md"
    estranho.write_text("minhas notas", encoding="utf-8")
    fora = livro_em_tmp / "07-fora.md"
    fora.write_text("fora da pasta", encoding="utf-8")
    assert rodar("sumario", str(livro_em_tmp), "--de", _arquivo_de_sumario(livro_em_tmp, "Um", "Dois")) == 0
    assert estranho.exists() and fora.exists()


# --- modelos ------------------------------------------------------------------------------

def test_modelos_lista_em_ordem(monkeypatch, capsys):
    monkeypatch.setattr(provedores, "criar", lambda nome: ProvedorFalso())
    assert rodar("modelos", "--provedor", "openai") == 0
    assert capsys.readouterr().out.split() == ["alfa", "zeta"]


def test_modelos_sem_chave_diz_qual_variavel_definir(monkeypatch, capsys):
    monkeypatch.delenv("ARKENBOOK_CHAVE_OPENAI", raising=False)
    assert rodar("modelos", "--provedor", "openai") == 2
    assert "ARKENBOOK_CHAVE_OPENAI" in capsys.readouterr().err


def test_provedor_desconhecido_sai_com_2_e_lista_os_validos(monkeypatch, capsys):
    assert rodar("modelos", "--provedor", "xpto") == 2
    assert "openai" in capsys.readouterr().err


# --- escrever -----------------------------------------------------------------------------

def test_escrever_escreve_os_pendentes_e_imprime_o_progresso(livro_em_tmp, monkeypatch, capsys):
    falso = ProvedorFalso()
    monkeypatch.setattr(provedores, "criar", lambda nome: falso)
    assert rodar("escrever", str(livro_em_tmp), "--provedor", "openai", "--modelo", "m") == 0
    livro = carregar(livro_em_tmp)
    assert [c.estado for c in livro.capitulos] == ["pronto", "pronto"]
    assert livro.capitulos[1].texto == "texto gerado"
    assert livro.capitulos[0].texto.startswith("# Um")   # o que estava pronto não foi reescrito
    assert "capítulo 2 de 2" in capsys.readouterr().out


def test_escrever_com_falha_do_provedor_sai_com_1_e_mostra_o_erro(livro_em_tmp, monkeypatch, capsys):
    monkeypatch.setattr(provedores, "criar", lambda nome: ProvedorFalso(falhar_no=1))
    assert rodar("escrever", str(livro_em_tmp), "--provedor", "openai", "--modelo", "m") == 1
    assert "429 do provedor" in capsys.readouterr().err
    assert carregar(livro_em_tmp).capitulos[1].estado == "erro"


def test_escrever_sem_chave_sai_com_2_sem_vazar_nada(livro_em_tmp, monkeypatch, capsys):
    monkeypatch.delenv("ARKENBOOK_CHAVE_ANTHROPIC", raising=False)
    assert rodar("escrever", str(livro_em_tmp), "--provedor", "anthropic", "--modelo", "m") == 2
    assert "ARKENBOOK_CHAVE_ANTHROPIC" in capsys.readouterr().err


def test_modelos_nunca_imprime_o_valor_da_chave(monkeypatch, capsys):
    monkeypatch.setenv("ARKENBOOK_CHAVE_OPENAI", "segredo-12345")
    monkeypatch.setattr(provedores.OpenAI, "listar_modelos", lambda self: ["a"])
    rodar("modelos", "--provedor", "openai")
    saida = capsys.readouterr()
    assert "segredo-12345" not in saida.out + saida.err


def test_escrever_sem_capitulos_manda_rodar_o_sumario(tmp_path, monkeypatch, capsys):
    (tmp_path / "b.md").write_text("um livro", encoding="utf-8")
    rodar("novo", str(tmp_path), "--briefing", str(tmp_path / "b.md"), "--titulo", "T", "--autor", "A")
    monkeypatch.setattr(provedores, "criar", lambda nome: ProvedorFalso())
    assert rodar("escrever", str(tmp_path), "--provedor", "openai", "--modelo", "m") == 2
    assert "sumario" in capsys.readouterr().err


def test_escrever_com_tudo_pronto_sai_com_0_sem_chamar_o_provedor(tmp_path, monkeypatch, capsys):
    livro = _livro_de_exemplo()
    livro.capitulos[1].estado, livro.capitulos[1].texto = "pronto", "texto do dois"
    salvar(livro, tmp_path)
    falso = ProvedorFalso()
    monkeypatch.setattr(provedores, "criar", lambda nome: falso)
    assert rodar("escrever", str(tmp_path), "--provedor", "openai", "--modelo", "m") == 0
    assert falso.chamadas == []
    assert "nada foi escrito" in capsys.readouterr().out


def test_escrever_sem_livro_na_pasta_sai_com_2(tmp_path, capsys):
    assert rodar("escrever", str(tmp_path), "--provedor", "openai", "--modelo", "m") == 2
    assert "livro.json" in capsys.readouterr().err


# --- status -------------------------------------------------------------------------------

def test_status_conta_prontos_e_pendentes(livro_em_tmp, capsys):
    assert rodar("status", str(livro_em_tmp)) == 0
    saida = capsys.readouterr().out
    assert "1 pronto" in saida and "1 pendente" in saida


def test_status_sem_livro_sai_com_2(tmp_path):
    assert rodar("status", str(tmp_path)) == 2


# --- exportar -----------------------------------------------------------------------------

def test_exportar_sem_pdf_sai_com_2(livro_em_tmp):
    assert rodar("exportar", str(livro_em_tmp)) == 2


def test_exportar_sem_capitulo_pronto_sai_com_2(tmp_path, capsys):
    livro = _livro_de_exemplo()
    livro.capitulos[0].estado, livro.capitulos[0].texto = "pendente", ""
    salvar(livro, tmp_path)
    assert rodar("exportar", str(tmp_path), "--pdf") == 2
    assert not (tmp_path / "livro.pdf").exists()


@pytest.mark.parametrize("opcao,valor", [("--variacao", "inexistente"), ("--nivel", "gigante")])
def test_exportar_recusa_variacao_ou_nivel_desconhecido(livro_em_tmp, capsys, opcao, valor):
    assert rodar("exportar", str(livro_em_tmp), "--pdf", opcao, valor) == 2
    assert capsys.readouterr().err.strip()


def test_exportar_diz_as_paginas_e_aceita_impressao(livro_em_tmp, capsys):
    assert rodar("exportar", str(livro_em_tmp), "--pdf", "--variacao", "marfim",
                 "--nivel", "grande", "--impressao") == 0
    assert "páginas" in capsys.readouterr().out
    assert (livro_em_tmp / "livro.pdf").exists()
