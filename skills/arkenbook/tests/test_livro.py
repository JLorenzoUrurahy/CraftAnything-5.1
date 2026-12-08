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
