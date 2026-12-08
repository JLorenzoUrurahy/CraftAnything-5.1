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
