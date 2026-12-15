from pathlib import Path

from livro import Capitulo, Livro, caminho_capitulo, carregar, salvar


def test_salvar_grava_texto_em_markdown_e_nao_no_json(tmp_path):
    livro = Livro("T", "A", "pt", "editorial-classico", "6x9", "briefing",
                  [Capitulo(1, "Começo", "escreva o começo", "pronto", "Era uma vez.")])
    salvar(livro, tmp_path)
    assert "Era uma vez." not in (tmp_path / "livro.json").read_text(encoding="utf-8")
    assert "Era uma vez." in (tmp_path / "capitulos" / "01-comeco.md").read_text(encoding="utf-8")


def test_carregar_devolve_o_que_salvar_gravou(tmp_path):
    original = Livro("T", "A", "pt", "editorial-classico", "6x9", "b",
                     [Capitulo(1, "Um", "p1", "pronto", "texto um"),
                      Capitulo(2, "Dois", "p2", "pendente")])
    salvar(original, tmp_path)
    assert carregar(tmp_path) == original


def test_slug_tira_acento_e_pontuacao():
    assert caminho_capitulo(Capitulo(3, "Ação & Reação!", "p", "pendente"), Path("/x")).name == "03-acao-reacao.md"


def test_salvar_nao_grava_arquivo_para_capitulo_sem_texto(tmp_path):
    livro = Livro("T", "A", "pt", "editorial-classico", "6x9", "b", [
        Capitulo(1, "Um", "p", "pronto", "texto escrito"),
        Capitulo(2, "Dois", "p", "pendente"),
    ])
    salvar(livro, tmp_path)
    assert sorted(q.name for q in (tmp_path / "capitulos").glob("*.md")) == ["01-um.md"]
    assert carregar(tmp_path).capitulos[1].texto == ""


def test_salvar_grava_os_md_antes_do_json(tmp_path, monkeypatch):
    import livro as modulo
    livro = Livro("T", "A", "pt", "editorial-classico", "6x9", "b", [
        Capitulo(1, "Um", "p", "pronto", "texto pago")])

    def quebra(*args, **kwargs):
        raise OSError("caiu antes de gravar o json")

    monkeypatch.setattr(modulo.json, "dumps", quebra)
    try:
        salvar(livro, tmp_path)
    except OSError:
        pass
    assert (tmp_path / "capitulos" / "01-um.md").read_text(encoding="utf-8") == "texto pago"
    assert not (tmp_path / "livro.json").exists()


# --- gravação atômica (A1) -----------------------------------------------------------------

def test_gravar_atomico_falha_no_replace_mantem_o_anterior_e_nao_deixa_temporario(tmp_path, monkeypatch):
    import livro as modulo
    destino = tmp_path / "livro.json"
    destino.write_text("anterior", encoding="utf-8")

    def quebra(*args):
        raise OSError("disco cheio")

    monkeypatch.setattr(modulo.os, "replace", quebra)
    try:
        modulo.gravar_atomico(destino, "novo")
    except OSError:
        pass
    assert destino.read_text(encoding="utf-8") == "anterior"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["livro.json"]


def test_gravar_atomico_texto_que_nao_codifica_nao_toca_no_disco(tmp_path):
    import livro as modulo
    destino = tmp_path / "01-um.md"
    destino.write_text("anterior", encoding="utf-8")
    try:
        modulo.gravar_atomico(destino, "texto com \ud83d solto")
    except UnicodeEncodeError:
        pass
    assert destino.read_text(encoding="utf-8") == "anterior"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["01-um.md"]


def test_salvar_sem_textos_grava_so_o_json(tmp_path):
    livro = Livro("T", "A", "pt", "editorial-classico", "6x9", "b",
                  [Capitulo(1, "Um", "p", "pronto", "texto em memória")])
    salvar(livro, tmp_path)
    (tmp_path / "capitulos" / "01-um.md").write_text("editado à mão", encoding="utf-8")
    livro.capitulos[0].erro = "x"
    salvar(livro, tmp_path, textos=False)
    assert (tmp_path / "capitulos" / "01-um.md").read_text(encoding="utf-8") == "editado à mão"
    assert carregar(tmp_path).capitulos[0].erro == "x"


def test_salvar_capitulo_grava_so_aquele_capitulo(tmp_path):
    from livro import salvar_capitulo
    capitulo = Capitulo(2, "Dois", "p", "pronto", "texto dois")
    salvar_capitulo(capitulo, tmp_path)
    assert (tmp_path / "capitulos" / "02-dois.md").read_text(encoding="utf-8") == "texto dois"
