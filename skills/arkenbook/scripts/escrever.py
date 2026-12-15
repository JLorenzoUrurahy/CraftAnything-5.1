#!/usr/bin/env python3
"""Laço de escrita capítulo a capítulo, com retomada.

Cada capítulo é gravado em disco antes de o próximo começar; se o processo cair, rodar
de novo continua do primeiro capítulo que não está "pronto", com o resumo e a ficha
que estão em continuidade.json. Quem chama entrega um provedor já montado: este módulo
não abre conexão nem toca em chave.

Só biblioteca padrão.
"""
from pathlib import Path

from continuidade import (ler_continuidade, ler_ficha, mensagens_de_ficha, mensagens_de_resumo,
                          montar_mensagens, salvar_continuidade)
from livro import carregar, salvar
from provedores import FalhaDoProvedor

MAX_TOKENS_CAPITULO = 8000
MAX_TOKENS_RESUMO = 2000
MAX_TOKENS_FICHA = 3000

ARQUIVO_AVISOS = "avisos.log"


def _avisar(pasta: Path, numero: int, aviso: str) -> None:
    """Anota um aviso numa linha de avisos.log. Só para diagnóstico: o subcomando verificar mostra as linhas."""
    linha = " ".join(aviso.split())
    with (Path(pasta) / ARQUIVO_AVISOS).open("a", encoding="utf-8") as arquivo:
        arquivo.write(f"capítulo {numero}: {linha}\n")


def escrever_livro(pasta: Path, provedor, modelo: str, ao_progredir=None) -> None:
    """Escreve os capítulos que ainda não estão prontos, um por vez e em ordem."""
    pasta = Path(pasta)
    livro = carregar(pasta)
    ficha, resumo = ler_continuidade(pasta)
    total = len(livro.capitulos)

    for capitulo in sorted(livro.capitulos, key=lambda c: c.numero):
        if capitulo.estado == "pronto":
            continue

        capitulo.estado = "escrevendo"
        capitulo.erro = ""
        salvar(livro, pasta)

        try:
            texto = provedor.gerar(modelo, montar_mensagens(livro, capitulo.numero, resumo, ficha),
                                   MAX_TOKENS_CAPITULO)
            if not isinstance(texto, str) or not texto.strip():
                raise FalhaDoProvedor("o modelo devolveu o capítulo vazio")
        except FalhaDoProvedor as falha:
            capitulo.estado = "erro"
            capitulo.erro = str(falha)
            salvar(livro, pasta)
            if ao_progredir:
                ao_progredir(capitulo.numero, total, "erro")
            break  # o próximo capítulo depende deste: seguir deixaria um buraco no livro

        capitulo.texto = texto
        capitulo.estado = "pronto"
        salvar(livro, pasta)  # o capítulo é o que custou dinheiro: vai a disco antes do resto

        try:
            novo = provedor.gerar(modelo, mensagens_de_resumo(resumo, texto), MAX_TOKENS_RESUMO)
            if isinstance(novo, str) and novo.strip():
                resumo = novo.strip()
            else:
                _avisar(pasta, capitulo.numero, "resumo vazio; resumo anterior mantido")
        except FalhaDoProvedor as falha:
            _avisar(pasta, capitulo.numero, f"falha ao resumir ({falha}); resumo anterior mantido")

        try:
            bruto = provedor.gerar(modelo, mensagens_de_ficha(ficha, texto), MAX_TOKENS_FICHA)
            ficha, aviso = ler_ficha(bruto, ficha)
            if aviso:
                _avisar(pasta, capitulo.numero, aviso)
        except FalhaDoProvedor as falha:
            _avisar(pasta, capitulo.numero, f"falha ao atualizar a ficha ({falha}); ficha anterior mantida")

        salvar_continuidade(pasta, ficha, resumo)
        if ao_progredir:
            ao_progredir(capitulo.numero, total, "pronto")
