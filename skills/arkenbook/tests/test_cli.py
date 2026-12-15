"""Testes da linha de comando. Nenhum toca a rede: o provedor é trocado por um falso."""
import pytest

import arkenbook
import provedores
from continuidade import Ficha, salvar_continuidade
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



def test_novo_le_briefing_com_bom_e_titulo_com_separador(tmp_path):
    (tmp_path / "b.md").write_text("tom leve\n#CAP1: Um\na\n#CAP2 - Dois\nb", encoding="utf-8-sig")
    assert rodar("novo", str(tmp_path), "--briefing", str(tmp_path / "b.md"),
                 "--titulo", "T", "--autor", "A") == 0
    livro = carregar(tmp_path)
    assert livro.briefing == "tom leve"
    assert [c.titulo for c in livro.capitulos] == ["Um", "Dois"]


def test_sumario_de_arquivo_com_bom(livro_em_tmp):
    (livro_em_tmp / "s.md").write_text("#CAP1 Um\na\n#CAP2 Dois\nb\n#CAP3 Três\nc", encoding="utf-8-sig")
    assert rodar("sumario", str(livro_em_tmp), "--de", str(livro_em_tmp / "s.md"), "--descartar") == 0
    assert [c.titulo for c in carregar(livro_em_tmp).capitulos] == ["Um", "Dois", "Três"]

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


@pytest.mark.pdf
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


def test_novo_com_briefing_inexistente_sai_com_2_e_nomeia_o_arquivo(tmp_path, capsys):
    assert rodar("novo", str(tmp_path / "livro"), "--briefing", str(tmp_path / "nao-existe.md"),
                 "--titulo", "T", "--autor", "A") == 2
    assert "nao-existe.md" in capsys.readouterr().err


def test_novo_em_pasta_que_e_um_arquivo_sai_com_2_numa_linha(tmp_path, capsys):
    arquivo = tmp_path / "arquivo"
    arquivo.write_text("x", encoding="utf-8")
    assert rodar("novo", str(arquivo), "--briefing", _briefing(tmp_path), "--titulo", "T", "--autor", "A") == 2
    erro = capsys.readouterr().err
    assert erro.startswith("erro: ") and len(erro.strip().splitlines()) == 1


def test_erro_de_argumento_e_uma_linha_em_portugues(tmp_path, capsys):
    assert rodar("novo", str(tmp_path), "--briefing", "b.md", "--autor", "A") == 2
    erro = capsys.readouterr().err
    assert len(erro.strip().splitlines()) == 1
    assert erro.startswith("erro de uso:") and "--titulo" in erro and "--help" in erro


def test_subcomando_inexistente_tambem_e_uma_linha(capsys):
    assert rodar("voar") == 2
    erro = capsys.readouterr().err
    assert len(erro.strip().splitlines()) == 1 and erro.startswith("erro de uso:")


@pytest.mark.parametrize("conteudo", ["[]", "{}", '{"titulo": "T"}', "isto não é json",
                                      '{"titulo": "T", "autor": "A", "idioma": "pt", "estilo": "e", '
                                      '"formato": "celular", "briefing": "", "capitulos": [1]}'])
def test_livro_json_malformado_sai_com_2_numa_linha(tmp_path, capsys, conteudo):
    (tmp_path / "livro.json").write_text(conteudo, encoding="utf-8")
    assert rodar("status", str(tmp_path)) == 2
    erro = capsys.readouterr().err
    assert erro.startswith("erro: ") and "livro.json" in erro and len(erro.strip().splitlines()) == 1


def test_novo_nao_sobrescreve_um_livro(livro_em_tmp):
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
    saida = capsys.readouterr().out
    assert 'capítulo 1: "Um" virou "Um novo" e o texto já escrito foi mantido sob o novo título' in saida
    assert "arquivo removido: capitulos/01-um.md" in saida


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
    assert 'texto descartado: capítulo 1 "Um"' in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize("titulos,args_extra", [
    (("Um novo", "Dois"), []),            # renomeação
    (("Dois",), ["--descartar"]),         # descarte
])
def test_sumario_de_so_apaga_arquivos_que_eram_capitulos_do_livro(livro_em_tmp, titulos, args_extra):
    estranho = livro_em_tmp / "capitulos" / "10-ideias.md"
    estranho.write_text("minhas ideias", encoding="utf-8")
    anotacoes = livro_em_tmp / "capitulos" / "anotacoes.md"
    anotacoes.write_text("notas", encoding="utf-8")
    fora = livro_em_tmp / "07-fora.md"
    fora.write_text("fora da pasta", encoding="utf-8")
    velho = caminho_capitulo(carregar(livro_em_tmp).capitulos[0], livro_em_tmp)
    assert rodar("sumario", str(livro_em_tmp), "--de", _arquivo_de_sumario(livro_em_tmp, *titulos), *args_extra) == 0
    assert estranho.read_text(encoding="utf-8") == "minhas ideias"
    assert anotacoes.exists() and fora.exists()
    assert not velho.exists()


def test_sumario_de_cita_cada_arquivo_apagado(livro_em_tmp, capsys):
    rodar("sumario", str(livro_em_tmp), "--de", _arquivo_de_sumario(livro_em_tmp, "Dois"), "--descartar")
    assert "arquivo removido: capitulos/01-um.md" in capsys.readouterr().out.splitlines()


def test_sumario_de_renomeacao_por_posicao_diz_o_que_aconteceu(livro_em_tmp, capsys):
    livro = carregar(livro_em_tmp)
    livro.capitulos[1].estado, livro.capitulos[1].texto = "pronto", "texto do dois"
    salvar(livro, livro_em_tmp)
    assert rodar("sumario", str(livro_em_tmp), "--de", _arquivo_de_sumario(livro_em_tmp, "C", "Dois")) == 0
    novo = carregar(livro_em_tmp)
    assert (novo.capitulos[0].titulo, novo.capitulos[0].estado) == ("C", "pronto")
    assert novo.capitulos[0].texto == "# Um\n\nTexto do primeiro capítulo."
    assert novo.capitulos[1].texto == "texto do dois"
    linha = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("capítulo 1:"))
    assert '"Um"' in linha and '"C"' in linha and "--descartar" in linha


def test_sumario_de_sem_marcador_sai_com_2_sem_alterar_nada(livro_em_tmp, capsys):
    json_antes = (livro_em_tmp / "livro.json").read_bytes()
    (livro_em_tmp / "s.md").write_text("só conversa, sem capítulo", encoding="utf-8")
    assert rodar("sumario", str(livro_em_tmp), "--de", str(livro_em_tmp / "s.md")) == 2
    assert (livro_em_tmp / "livro.json").read_bytes() == json_antes
    assert "marcador" in capsys.readouterr().err


def test_sumario_de_reordenado_leva_cada_texto_com_o_seu_titulo(livro_em_tmp):
    livro = carregar(livro_em_tmp)
    livro.capitulos[1].estado, livro.capitulos[1].texto = "pronto", "texto do dois"
    salvar(livro, livro_em_tmp)
    assert rodar("sumario", str(livro_em_tmp), "--de", _arquivo_de_sumario(livro_em_tmp, "Dois", "Um")) == 0
    novo = carregar(livro_em_tmp)
    assert [(c.titulo, c.texto) for c in novo.capitulos] == [
        ("Dois", "texto do dois"), ("Um", "# Um\n\nTexto do primeiro capítulo.")]
    assert sorted(p.name for p in (livro_em_tmp / "capitulos").iterdir()) == ["01-dois.md", "02-um.md"]


def _livro_com_titulos_repetidos(pasta):
    livro = _livro_de_exemplo()
    livro.capitulos = [Capitulo(1, "X", "p", "pronto", texto="texto a"),
                       Capitulo(2, "X", "p", "pronto", texto="texto b")]
    salvar(livro, pasta)


def test_sumario_de_titulos_repetidos_mantem_os_dois_textos_em_ordem(tmp_path):
    _livro_com_titulos_repetidos(tmp_path)
    assert rodar("sumario", str(tmp_path), "--de", _arquivo_de_sumario(tmp_path, "X", "X")) == 0
    assert [c.texto for c in carregar(tmp_path).capitulos] == ["texto a", "texto b"]


def test_sumario_de_titulo_repetido_que_some_e_recusado(tmp_path):
    _livro_com_titulos_repetidos(tmp_path)
    antes = (tmp_path / "livro.json").read_bytes()
    assert rodar("sumario", str(tmp_path), "--de", _arquivo_de_sumario(tmp_path, "X")) == 2
    assert (tmp_path / "livro.json").read_bytes() == antes
    assert [c.texto for c in carregar(tmp_path).capitulos] == ["texto a", "texto b"]


def test_sumario_descartar_sem_de_sai_com_2(livro_em_tmp):
    assert rodar("sumario", str(livro_em_tmp), "--descartar") == 2


# --- modelos ------------------------------------------------------------------------------

def test_modelos_lista_em_ordem(monkeypatch, capsys):
    monkeypatch.setattr(provedores, "criar", lambda nome: ProvedorFalso())
    assert rodar("modelos", "--provedor", "openai") == 0
    assert capsys.readouterr().out.split() == ["alfa", "zeta"]


def test_modelos_sem_chave_diz_qual_variavel_definir(monkeypatch, capsys):
    monkeypatch.delenv("ARKENBOOK_CHAVE_OPENAI", raising=False)
    assert rodar("modelos", "--provedor", "openai") == 2
    assert "ARKENBOOK_CHAVE_OPENAI" in capsys.readouterr().err


def test_provedor_desconhecido_sai_com_2_e_lista_os_validos(capsys):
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
    # o capítulo 1 está pronto e não há continuidade.json: as chamadas 1 e 2 refazem a memória dele,
    # a 3 é o capítulo 2
    monkeypatch.setattr(provedores, "criar", lambda nome: ProvedorFalso(falhar_no=3))
    assert rodar("escrever", str(livro_em_tmp), "--provedor", "openai", "--modelo", "m") == 1
    assert "429 do provedor" in capsys.readouterr().err
    assert carregar(livro_em_tmp).capitulos[1].estado == "erro"


def test_escrever_sem_chave_sai_com_2_sem_vazar_nada(livro_em_tmp, monkeypatch, capsys):
    monkeypatch.delenv("ARKENBOOK_CHAVE_ANTHROPIC", raising=False)
    assert rodar("escrever", str(livro_em_tmp), "--provedor", "anthropic", "--modelo", "m") == 2
    assert "ARKENBOOK_CHAVE_ANTHROPIC" in capsys.readouterr().err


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
    salvar_continuidade(tmp_path, Ficha(), "resumo", ate_capitulo=2)   # a memória cobre os dois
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


# --- verificar ----------------------------------------------------------------------------

def _livro_para_verificar(pasta, textos, ficha=None, resumo=""):
    capitulos = [Capitulo(n, f"Cap {n}", "p", "pronto", t) for n, t in enumerate(textos, start=1)]
    salvar(Livro("Livro", "Autora", "pt", "editorial-classico", "celular", "b", capitulos), pasta)
    salvar_continuidade(pasta, ficha or Ficha(), resumo)


def test_verificar_livro_coerente_sai_com_0_e_diz_que_passou(tmp_path, capsys):
    _livro_para_verificar(tmp_path, ["Marina olhou o mar.", "Marina viu o cais.", "Marina saiu do porto."],
                          Ficha(personagens={"Marina": "a capitã"}), resumo="fio " * 500)
    assert rodar("verificar", str(tmp_path)) == 0
    assert "passou" in capsys.readouterr().out


def test_verificar_com_achado_sai_com_3_e_agrupa_por_capitulo(tmp_path, capsys):
    _livro_para_verificar(
        tmp_path, ["Marina olhou o mar.", "Marina viu Teodoro e Rui.", "Marina viu Teodoro.", "Fim."],
        Ficha(personagens={"Marina": "a capitã"}, pendencias=["quem matou o rei"]),
        resumo="curto")
    assert rodar("verificar", str(tmp_path)) == 3
    saida = capsys.readouterr().out
    linhas = saida.splitlines()
    assert "Capítulo 4:" in saida and "quem matou o rei" in saida
    assert "O livro inteiro:" in saida and "resumo tem 1 palavras" in saida
    assert saida.index("O livro inteiro:") < saida.index("Capítulo 4:")
    # nomes fora da ficha são observação: depois dos achados, uma linha por capítulo
    titulo = next(i for i, l in enumerate(linhas) if l.startswith("Nomes que não estão na ficha"))
    assert titulo > linhas.index("Capítulo 4:")
    assert linhas[titulo + 1:] == ["  Capítulo 2: Rui, Teodoro"]   # Teodoro só no primeiro
    assert 'o nome "' not in saida


def test_verificar_so_com_observacoes_sai_com_0(tmp_path, capsys):
    from test_verificar import NAO_FICCAO
    textos = [NAO_FICCAO + f" Parte {i}." for i in (1, 2, 3)]
    capitulos = [Capitulo(n, f"Cap {n}", "p", "pronto", t) for n, t in enumerate(textos, start=1)]
    salvar(Livro("Doces que vendem", "Ana Souza", "pt", "editorial-classico", "celular", "b", capitulos),
           tmp_path)
    salvar_continuidade(tmp_path, Ficha(personagens={"Ana": "a confeiteira"},
                                        lugares={"São Paulo": "onde fica a loja"}), "fio " * 500)
    assert rodar("verificar", str(tmp_path)) == 0
    linhas = capsys.readouterr().out.splitlines()
    assert linhas[0] == "O livro passou na verificação: nenhum ponto a conferir."
    observacoes = [l for l in linhas if l.startswith("  Capítulo ")]
    assert len(observacoes) == 1 and observacoes[0].startswith("  Capítulo 1: ")
    assert "Instagram" in observacoes[0]


def test_verificar_nome_parecido_com_a_ficha_sai_com_3_e_nomeia_a_chave(tmp_path, capsys):
    _livro_para_verificar(tmp_path, ["Marina olhou longe.", "Marina viu Teodósio.", "Fim do dia."],
                          Ficha(personagens={"Marina": "a capitã", "Teodoro": "o imediato"}),
                          resumo="fio " * 500)
    assert rodar("verificar", str(tmp_path)) == 3
    saida = capsys.readouterr().out
    assert "Capítulo 2:" in saida and '"Teodósio"' in saida and '"Teodoro"' in saida
    assert "Nomes que não estão na ficha" not in saida and "fora do tamanho" not in saida


def test_verificar_capitulo_pronto_sem_md_e_achado(tmp_path, capsys):
    _livro_para_verificar(tmp_path, ["Marina olhou o mar.", "Marina viu o cais.", "Marina saiu."],
                          Ficha(personagens={"Marina": "a capitã"}), resumo="fio " * 500)
    next((tmp_path / "capitulos").glob("02-*.md")).unlink()
    assert rodar("verificar", str(tmp_path)) == 3
    saida = capsys.readouterr().out
    assert "Capítulo 2:" in saida and "sem texto" in saida and "Cap 2" in saida


def test_todo_tipo_de_verificar_tem_frase_na_linha_de_comando():
    from verificar import TIPOS
    assert set(arkenbook._FRASES_DOS_ACHADOS) == set(TIPOS)


def test_verificar_mostra_as_linhas_do_avisos_log_sem_mudar_o_codigo(tmp_path, capsys):
    _livro_para_verificar(tmp_path, ["Marina olhou o mar."], Ficha(personagens={"Marina": "x"}))
    (tmp_path / "avisos.log").write_text("capítulo 1: resumo falhou\ncapítulo 2: ficha falhou\n",
                                         encoding="utf-8")
    assert rodar("verificar", str(tmp_path)) == 0
    saida = capsys.readouterr().out
    assert "2 atualizações falharam" in saida
    assert "capítulo 1: resumo falhou" in saida and "capítulo 2: ficha falhou" in saida


def test_verificar_sem_avisos_log_nao_fala_dele(tmp_path, capsys):
    _livro_para_verificar(tmp_path, ["Marina olhou o mar."], Ficha(personagens={"Marina": "x"}))
    (tmp_path / "avisos.log").write_text("", encoding="utf-8")
    assert rodar("verificar", str(tmp_path)) == 0
    assert "avisos.log" not in capsys.readouterr().out


def test_verificar_sem_livro_sai_com_2(tmp_path, capsys):
    assert rodar("verificar", str(tmp_path)) == 2
    assert "livro.json" in capsys.readouterr().err


def _tres_capitulos_um_curto(pasta):
    longo = " ".join(["palavra"] * 100)
    capitulos = [Capitulo(1, "Um", "p", "pronto", "Marina " + longo),
                 Capitulo(2, "Dois", "p", "pronto", "Marina " + longo),
                 Capitulo(3, "Tres", "p", "pronto", "Marina curto")]
    salvar(Livro("Livro", "Autora", "pt", "editorial-classico", "celular", "b", capitulos), pasta)


def test_verificar_sem_continuidade_json_nao_acusa_a_ficha_vazia(tmp_path, capsys):
    _tres_capitulos_um_curto(tmp_path)
    assert rodar("verificar", str(tmp_path)) == 3
    saida = capsys.readouterr().out
    assert "continuidade.json não existe" in saida and "não dá para conferir" in saida
    assert "o nome" not in saida and "resumo tem" not in saida
    assert "Capítulo 3:" in saida and "fora do tamanho" in saida   # o que não depende da ficha


@pytest.mark.parametrize("conteudo", ["{quebrado", "[1, 2]", '{"ficha": 3, "resumo": ""}'])
def test_verificar_com_continuidade_ilegivel_diz_isso_e_sai_com_3(tmp_path, capsys, conteudo):
    _tres_capitulos_um_curto(tmp_path)
    (tmp_path / "continuidade.json").write_text(conteudo, encoding="utf-8")
    assert rodar("verificar", str(tmp_path)) == 3
    saida = capsys.readouterr().out
    assert "continuidade.json está ilegível" in saida and "o nome" not in saida


def test_verificar_livro_sem_capitulo_pronto_e_sem_arquivo_nao_tem_o_que_reclamar(livro_em_tmp, capsys):
    livro = carregar(livro_em_tmp)
    livro.capitulos[0].estado = "pendente"
    salvar(livro, livro_em_tmp)
    assert rodar("verificar", str(livro_em_tmp)) == 0
    assert "Nada a verificar ainda" in capsys.readouterr().out


def test_verificar_limpa_o_texto_do_modelo_antes_de_imprimir(tmp_path, capsys):
    _livro_para_verificar(tmp_path, ["Marina olhou o mar."],
                          Ficha(personagens={"Marina": "x"}, pendencias=["fio\x1b[31m solto\ne\u202eperigoso"]))
    assert rodar("verificar", str(tmp_path)) == 3
    saida = capsys.readouterr().out
    assert "\x1b" not in saida and "\u202e" not in saida
    assert "  - o livro acabou e esta pendência não foi fechada: fio[31m solto eperigoso" in saida.splitlines()


def test_verificar_corta_texto_de_modelo_muito_longo(tmp_path, capsys):
    _livro_para_verificar(tmp_path, ["Marina olhou o mar."],
                          Ficha(personagens={"Marina": "x"}, pendencias=["longa " * 1000]))
    assert rodar("verificar", str(tmp_path)) == 3
    linha = next(l for l in capsys.readouterr().out.splitlines() if "não foi fechada" in l)
    detalhe = linha.split("não foi fechada: ", 1)[1]
    assert len(detalhe) == arkenbook.TETO_DO_TEXTO_NA_TELA and detalhe.endswith("…")


def test_verificar_limpa_as_linhas_do_avisos_log(tmp_path, capsys):
    _livro_para_verificar(tmp_path, ["Marina olhou o mar."], Ficha(personagens={"Marina": "x"}))
    (tmp_path / "avisos.log").write_text("capítulo 1: falhou\x1b[2J\x07 fim\n" + "y" * 5000 + "\n",
                                         encoding="utf-8")
    assert rodar("verificar", str(tmp_path)) == 0
    saida = capsys.readouterr().out
    assert "\x1b" not in saida and "\x07" not in saida and "capítulo 1: falhou[2J fim" in saida
    assert "y" * 300 not in saida


# --- exportar -----------------------------------------------------------------------------

def test_exportar_sem_pdf_sai_com_2(livro_em_tmp):
    assert rodar("exportar", str(livro_em_tmp)) == 2


def test_exportar_sem_capitulo_pronto_sai_com_2(tmp_path):
    livro = _livro_de_exemplo()
    livro.capitulos[0].estado, livro.capitulos[0].texto = "pendente", ""
    salvar(livro, tmp_path)
    assert rodar("exportar", str(tmp_path), "--pdf") == 2
    assert not (tmp_path / "livro.pdf").exists()


@pytest.mark.parametrize("opcao,valor", [("--variacao", "inexistente"), ("--nivel", "gigante")])
def test_exportar_recusa_variacao_ou_nivel_desconhecido(livro_em_tmp, capsys, opcao, valor):
    assert rodar("exportar", str(livro_em_tmp), "--pdf", opcao, valor) == 2
    assert capsys.readouterr().err.strip()


@pytest.mark.pdf
def test_exportar_diz_as_paginas_e_aceita_impressao(livro_em_tmp, capsys):
    assert rodar("exportar", str(livro_em_tmp), "--pdf", "--variacao", "marfim",
                 "--nivel", "grande", "--impressao") == 0
    assert "páginas" in capsys.readouterr().out
    assert (livro_em_tmp / "livro.pdf").exists()


@pytest.mark.pdf
def test_exportar_avisa_quantos_capitulos_ficaram_de_fora(livro_em_tmp, capsys):
    assert rodar("exportar", str(livro_em_tmp), "--pdf") == 0
    linhas = capsys.readouterr().out.splitlines()
    assert "1 capítulo ficou de fora do PDF: não está pronto." in linhas
    assert linhas.index("1 capítulo ficou de fora do PDF: não está pronto.") == 1   # logo após as páginas


@pytest.mark.pdf
def test_exportar_sem_capitulos_de_fora_nao_avisa(tmp_path, capsys):
    livro = _livro_de_exemplo()
    livro.capitulos[1].estado, livro.capitulos[1].texto = "pronto", "texto do dois"
    salvar(livro, tmp_path)
    assert rodar("exportar", str(tmp_path), "--pdf") == 0
    assert "de fora" not in capsys.readouterr().out


@pytest.mark.parametrize("conteudo", ["{}", "[]", '"texto"', "não é json"])
def test_exportar_com_variacoes_json_invalido_sai_com_2(livro_em_tmp, tmp_path_factory, monkeypatch, capsys, conteudo):
    estilos = tmp_path_factory.mktemp("estilos")
    (estilos / "editorial-classico").mkdir()
    (estilos / "editorial-classico" / "variacoes.json").write_text(conteudo, encoding="utf-8")
    monkeypatch.setattr(arkenbook, "PASTA_DOS_ESTILOS", estilos)
    assert rodar("exportar", str(livro_em_tmp), "--pdf") == 2
    erro = capsys.readouterr().err
    assert "variações" in erro and len(erro.strip().splitlines()) == 1
    assert not (livro_em_tmp / "livro.pdf").exists()


def test_exportar_com_arquivo_de_estilo_faltando_sai_com_2(livro_em_tmp, tmp_path_factory, monkeypatch, capsys):
    estilos = tmp_path_factory.mktemp("estilos")
    (estilos / "editorial-classico").mkdir()
    (estilos / "editorial-classico" / "variacoes.json").write_text(
        (arkenbook.PASTA_DOS_ESTILOS / "editorial-classico" / "variacoes.json").read_text(encoding="utf-8"),
        encoding="utf-8")
    monkeypatch.setattr(arkenbook, "PASTA_DOS_ESTILOS", estilos)   # sem base.css nem familia.css
    assert rodar("exportar", str(livro_em_tmp), "--pdf") == 2
    erro = capsys.readouterr().err
    assert erro.startswith("erro: ") and len(erro.strip().splitlines()) == 1


# --- o limite do modelo e o modelo auxiliar (B1, B3) ------------------------------------------------

class ProvedorQueCorta(ProvedorFalso):
    cortado = False

    def gerar(self, modelo, mensagens, max_tokens):
        self.cortado = mensagens[-1]["texto"].startswith("Escreva o capítulo")
        return super().gerar(modelo, mensagens, max_tokens)


def test_escrever_com_capitulo_cortado_diz_na_tela_e_status_e_verificar_marcam(tmp_path, monkeypatch, capsys):
    salvar(Livro("T", "A", "pt", "editorial-classico", "celular", "b",
                 [Capitulo(1, "Um", "p", "pendente")]), tmp_path)
    monkeypatch.setattr(provedores, "criar", lambda nome: ProvedorQueCorta())
    assert rodar("escrever", str(tmp_path), "--provedor", "openai", "--modelo", "m") == 0
    assert any("capítulo 1" in l and "limite" in l for l in capsys.readouterr().out.splitlines())
    assert rodar("status", str(tmp_path)) == 0
    assert any("capítulo 1" in l and "cortado" in l for l in capsys.readouterr().out.splitlines())
    assert rodar("verificar", str(tmp_path)) == 3
    assert "parou no limite" in capsys.readouterr().out


def test_escrever_passa_o_modelo_auxiliar_ao_resumo_e_a_ficha(livro_em_tmp, monkeypatch):
    falso = ProvedorFalso()
    monkeypatch.setattr(provedores, "criar", lambda nome: falso)
    assert rodar("escrever", str(livro_em_tmp), "--provedor", "openai", "--modelo", "grande",
                 "--modelo-auxiliar", "pequeno") == 0
    # capítulo 1 pronto sem memória: resumo e ficha dele, depois o capítulo 2 e os dois do 2
    assert falso.chamadas == ["pequeno", "pequeno", "grande", "pequeno", "pequeno"]


def test_novo_em_ingles_pede_o_capitulo_em_ingles(tmp_path, monkeypatch):
    pasta = tmp_path / "livro"
    assert rodar("novo", str(pasta), "--briefing", _briefing(tmp_path), "--titulo", "T", "--autor", "A",
                 "--idioma", "en") == 0
    vistos = []

    class Olha(ProvedorFalso):
        def gerar(self, modelo, mensagens, max_tokens):
            vistos.append(mensagens)
            return super().gerar(modelo, mensagens, max_tokens)

    monkeypatch.setattr(provedores, "criar", lambda nome: Olha())
    assert rodar("escrever", str(pasta), "--provedor", "openai", "--modelo", "m") == 0
    pedido = next(m for m in vistos if m[-1]["texto"].startswith("Escreva o capítulo"))
    assert "English" in pedido[0]["texto"]


# --- D3: detalhes do exportar ---------------------------------------------------------------------

@pytest.mark.pdf
def test_exportar_com_formato_troca_so_nesta_exportacao(livro_em_tmp, capsys):
    import imprimir
    assert rodar("exportar", str(livro_em_tmp), "--pdf", "--formato", "a4") == 0
    capsys.readouterr()
    import re
    larguras = re.findall(rb"/MediaBox\s*\[0 0 ([\d.]+)", (livro_em_tmp / "livro.pdf").read_bytes())
    assert larguras and all(590 <= float(l) <= 600 for l in larguras)   # 210mm = 595pt; o celular tem 255pt
    assert carregar(livro_em_tmp).formato == "celular"
    assert imprimir.contar_paginas(livro_em_tmp / "livro.pdf") >= 3


def test_exportar_com_formato_desconhecido_sai_com_2(livro_em_tmp, capsys):
    assert rodar("exportar", str(livro_em_tmp), "--pdf", "--formato", "b5") == 2
    assert "b5" in capsys.readouterr().err


@pytest.mark.pdf
def test_exportar_avisa_pelo_nome_capitulo_pronto_sem_texto(tmp_path, capsys):
    livro = _livro_de_exemplo()
    livro.capitulos[1].estado = "pronto"   # pronto, mas o .md nunca existiu
    salvar(livro, tmp_path)
    assert rodar("exportar", str(tmp_path), "--pdf") == 0
    linha = next(l for l in capsys.readouterr().out.splitlines() if "sem texto" in l)
    assert '2 "Dois"' in linha


def test_escrever_com_capitulo_vazio_e_cortado_sugere_outro_modelo_e_nao_rodar_de_novo(
        livro_em_tmp, monkeypatch, capsys):
    class Pensador(ProvedorFalso):
        cortado = False

        def gerar(self, modelo, mensagens, max_tokens):
            self.cortado = True
            return ""

    monkeypatch.setattr(provedores, "criar", lambda nome: Pensador())
    capsys.readouterr()
    assert rodar("escrever", str(livro_em_tmp), "--provedor", "openai", "--modelo", "m") == 1
    erro = capsys.readouterr().err
    assert "outro modelo" in erro and "limite" in erro
    assert "Rode escrever de novo" not in erro


def test_verificar_mostra_a_linha_de_capitulo_cortado_do_avisos_log_com_rotulo_proprio(tmp_path, capsys):
    from escrever import AVISO_CAPITULO_CORTADO
    _livro_para_verificar(tmp_path, ["Marina olhou o mar."], Ficha(personagens={"Marina": "x"}))
    (tmp_path / "avisos.log").write_text(
        f"capítulo 1: {AVISO_CAPITULO_CORTADO}\ncapítulo 1: resumo vazio; resumo anterior mantido\n",
        encoding="utf-8")
    assert rodar("verificar", str(tmp_path)) == 0
    linhas = capsys.readouterr().out.splitlines()
    rotulo_corte = next(i for i, l in enumerate(linhas) if "cortado" in l and l.startswith("avisos.log"))
    assert "atualiza" not in linhas[rotulo_corte]
    assert AVISO_CAPITULO_CORTADO in linhas[rotulo_corte + 1]
    rotulo_memoria = next(i for i, l in enumerate(linhas) if "1 atualização falhou" in l)
    assert "resumo vazio" in linhas[rotulo_memoria + 1]
    assert AVISO_CAPITULO_CORTADO not in "\n".join(linhas[rotulo_memoria:rotulo_memoria + 2])
