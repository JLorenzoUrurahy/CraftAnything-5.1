#!/usr/bin/env python3
"""Linha de comando do ArkenBook: novo, sumario, modelos, escrever, status, verificar, exportar.

Códigos de saída: 0 deu certo; 3 o verificar achou algo a conferir ou não pôde conferir tudo;
2 erro de uso (argumento, arquivo, pasta, chave, opção desconhecida, nada a fazer, outro escrever
rodando na mesma pasta); 1 falha do provedor ou da impressão; 130 interrompido (Ctrl-C). A saída
normal vai para o stdout e cada erro para o stderr, em uma linha. Nunca imprime o valor de uma
variável de ambiente. Só biblioteca padrão.
"""
import argparse
import dataclasses
import json
import sys
import unicodedata
from pathlib import Path

# `python3 -I` não põe a pasta do script no sys.path: os módulos irmãos entram por aqui.
PASTA_DOS_SCRIPTS = Path(__file__).resolve().parent
if str(PASTA_DOS_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(PASTA_DOS_SCRIPTS))

import briefing  # noqa: E402
import provedores  # noqa: E402
from continuidade import ARQUIVO_CONTINUIDADE, Ficha, ler_memoria, salvar_continuidade  # noqa: E402
from escrever import (ARQUIVO_AVISOS, ARQUIVO_TRAVA, AVISO_CAPITULO_CORTADO, ERRO_LIMITE_SEM_TEXTO,  # noqa: E402
                      LivroOcupado, PromptsInvalidos, escrever_livro, trava)
from imprimir import FalhaNaImpressao, aviso_de_medianiz, contar_paginas, imprimir_pdf  # noqa: E402
from livro import IDIOMAS, Capitulo, Livro, carregar, caminho_capitulo, salvar  # noqa: E402
from montar_html import FORMATOS, NIVEIS, montar  # noqa: E402
from verificar import SEM_A_MEMORIA, separar, verificar  # noqa: E402

PASTA_DOS_ESTILOS = PASTA_DOS_SCRIPTS.parent / "estilos"


class ErroDeUso(Exception):
    """O usuário pediu algo que não dá para fazer: vira uma linha no stderr e código 2."""


# --- apoio --------------------------------------------------------------------------------

def _estilos_existentes() -> list[str]:
    if not PASTA_DOS_ESTILOS.is_dir():
        return []
    return sorted(p.name for p in PASTA_DOS_ESTILOS.iterdir() if p.is_dir())


def _ler_arquivo(caminho: str, o_que: str) -> str:
    try:
        return Path(caminho).read_text(encoding="utf-8-sig")   # aceita o BOM de editores no Windows
    except FileNotFoundError:
        raise ErroDeUso(f"{o_que} não encontrado: {caminho}") from None
    except (OSError, UnicodeDecodeError) as erro:
        raise ErroDeUso(f"não consegui ler {o_que} {caminho}: {erro.__class__.__name__}") from None


def _carregar_livro(pasta: str):
    if not (Path(pasta) / "livro.json").is_file():
        raise ErroDeUso(f"não há livro.json em {pasta}; crie o livro com o subcomando novo")
    try:
        return carregar(Path(pasta))
    except OSError:
        raise   # o main explica: pasta sem permissão, arquivo que sumiu, etc.
    except Exception as erro:   # JSON inválido ou fora do formato esperado, seja qual for o tipo do erro
        raise ErroDeUso(f"o livro.json de {pasta} está ilegível ({erro.__class__.__name__})") from None


def _chave(titulo: str) -> str:
    return titulo.strip().casefold()


def _numerar(capitulos: list[tuple[str, str]]) -> list[str]:
    return [f"  {n}. {titulo}" for n, (titulo, _) in enumerate(capitulos, start=1)]


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _criar_provedor(nome: str):
    try:
        return provedores.criar(nome)
    except ValueError as erro:
        raise ErroDeUso(str(erro)) from None
    except provedores.ChaveAusente as erro:
        raise ErroDeUso(str(erro)) from None


# --- novo ---------------------------------------------------------------------------------

def comando_novo(args) -> int:
    pasta = Path(args.pasta)
    if (pasta / "livro.json").exists():
        raise ErroDeUso(f"já existe um livro em {pasta}; escolha outra pasta (um livro nunca é sobrescrito)")
    if args.formato not in FORMATOS:
        raise ErroDeUso(f"formato desconhecido: {args.formato} (use {', '.join(FORMATOS)})")
    if args.idioma not in IDIOMAS:
        raise ErroDeUso(f"idioma desconhecido: {args.idioma} (use {', '.join(IDIOMAS)})")
    estilos = _estilos_existentes()
    if args.estilo not in estilos:
        raise ErroDeUso(f"estilo desconhecido: {args.estilo} (use {', '.join(estilos)})")

    geral, capitulos = briefing.separar(_ler_arquivo(args.briefing, "arquivo de briefing"))
    livro = Livro(titulo=args.titulo, autor=args.autor, idioma=args.idioma, estilo=args.estilo,
                  formato=args.formato, briefing=geral,
                  capitulos=[Capitulo(n, titulo, prompt, "pendente")
                             for n, (titulo, prompt) in enumerate(capitulos, start=1)])
    salvar(livro, pasta)

    if not capitulos:
        print("Nenhum capítulo detectado: o briefing não tem marcador de capítulo. "
              "Falta o sumário; rode: sumario PASTA --de ARQ (veja o formato do marcador no SKILL.md).")
        return 0
    print(f"{_plural(len(capitulos), 'capítulo detectado', 'capítulos detectados')}:")
    print("\n".join(_numerar(capitulos)))
    return 0


# --- sumario ------------------------------------------------------------------------------

def _casar(antigos: list[Capitulo], novos: list[tuple[str, str]]):
    """Liga cada capítulo antigo a um novo. Devolve (par, renomeados): `par[i]` é o índice em
    `novos` do antigo `i` (ou None) e `renomeados` lista os índices ligados só por posição."""
    par: list[int | None] = [None] * len(antigos)
    usados: set[int] = set()
    for i, antigo in enumerate(antigos):          # primeiro, o mesmo título (cada um uma vez, em ordem)
        for j, (titulo, _) in enumerate(novos):
            if j not in usados and _chave(titulo) == _chave(antigo.titulo):
                par[i] = j
                usados.add(j)
                break
    renomeados = []
    for i, antigo in enumerate(antigos):          # depois, o que sobrou na mesma posição é renomeação
        j = antigo.numero - 1
        if par[i] is None and 0 <= j < len(novos) and j not in usados:
            par[i] = j
            usados.add(j)
            renomeados.append(i)
    return par, renomeados


def _apagar_arquivos_substituidos(livro: Livro, pasta: Path, caminhos_antigos: list[Path]) -> None:
    """Remove só os arquivos que eram de um capítulo antigo e que nenhum capítulo atual com texto
    usa. Qualquer outro arquivo, mesmo em capitulos/, não é do livro e nunca é tocado."""
    em_uso = {caminho_capitulo(c, pasta) for c in livro.capitulos if c.texto}
    for arquivo in caminhos_antigos:
        if arquivo.is_file() and arquivo not in em_uso:
            arquivo.unlink()
            print(f"arquivo removido: {arquivo.relative_to(pasta).as_posix()}")


def _livro_ocupado(ocupado: LivroOcupado, pasta: Path, o_que_fazer: str) -> str:
    """Uma linha: quem tem a trava, o que fazer, e que apagar a trava resolve se nada estiver rodando."""
    quem = f"o processo {ocupado.pid}" if ocupado.pid else "outro processo"
    return (f"{quem} está usando este livro (outro comando do ArkenBook, como o escrever ou o sumario --de); "
            f"{o_que_fazer}. Se nenhum escrever estiver rodando, apague o arquivo {pasta / ARQUIVO_TRAVA} e rode de novo")


def _trocar_sumario(pasta: Path, livro: Livro, arquivo: str, descartar: bool) -> int:
    try:
        with trava(pasta, ao_avisar=print):   # o escrever grava o livro.json enquanto roda
            livro = _carregar_livro(str(pasta))
            return _trocar_sumario_travado(pasta, livro, arquivo, descartar)
    except LivroOcupado as ocupado:
        raise ErroDeUso(_livro_ocupado(ocupado, pasta, "espere ele terminar para trocar o sumário")) from None


def _trocar_sumario_travado(pasta: Path, livro: Livro, arquivo: str, descartar: bool) -> int:
    texto = _ler_arquivo(arquivo, "arquivo de sumário")
    marcadores = briefing.MARCADOR.search(texto)
    novos = briefing.separar(texto)[1]
    if not novos:
        raise ErroDeUso(f"nenhum marcador de capítulo em {arquivo}; a lista de capítulos não foi alterada")

    antigos = livro.capitulos
    caminhos_antigos = [caminho_capitulo(c, pasta) for c in antigos]   # os únicos arquivos que podem sair
    par, renomeados = _casar(antigos, novos)
    perdidos = [c for c, j in zip(antigos, par) if j is None and c.texto]
    if perdidos and not descartar:
        nomes = ", ".join(f'{c.numero} "{c.titulo}"' for c in perdidos)
        raise ErroDeUso(f"o novo sumário apagaria texto já escrito: capítulo {nomes}; "
                        "mantenha esses títulos ou rode de novo com --descartar")

    capitulos = [Capitulo(n, titulo, prompt, "pendente") for n, (titulo, prompt) in enumerate(novos, start=1)]
    for antigo, j in zip(antigos, par):
        if j is not None:
            capitulos[j].estado, capitulos[j].texto, capitulos[j].erro = antigo.estado, antigo.texto, antigo.erro
            capitulos[j].cortado = antigo.cortado
    # a memória cobre os capítulos prontos em ordem: se um deles saiu ou mudou de número, ela não vale mais
    memoria_mudou = any(antigo.estado == "pronto" and (j is None or j != antigo.numero - 1)
                        for antigo, j in zip(antigos, par))
    livro.capitulos = capitulos
    salvar(livro, pasta)
    if memoria_mudou:
        salvar_continuidade(pasta, Ficha(), "", ate_capitulo=0)

    if marcadores and texto[:marcadores.start()].strip():
        print(f"O texto antes do primeiro marcador de {arquivo} foi ignorado.")
    for i in renomeados:
        if antigos[i].texto:
            print(f'capítulo {antigos[i].numero}: "{antigos[i].titulo}" virou "{novos[par[i]][0]}" e o texto '
                  f'já escrito foi mantido sob o novo título. Se "{novos[par[i]][0]}" é um capítulo novo e '
                  f'não o mesmo com outro nome, tire-o do arquivo e rode de novo com --descartar (isso apaga '
                  f'o texto); depois rode mais uma vez com ele no arquivo.')
    for capitulo in perdidos:
        print(f'texto descartado: capítulo {capitulo.numero} "{capitulo.titulo}"')
    _apagar_arquivos_substituidos(livro, pasta, caminhos_antigos)
    if memoria_mudou:
        print("Os capítulos já escritos mudaram de lugar ou saíram: o próximo escrever vai refazer a memória "
              "do livro (resumo e ficha), com duas chamadas curtas ao modelo por capítulo pronto.")
    print(f"{_plural(len(capitulos), 'capítulo', 'capítulos')} no sumário.")
    return 0


def comando_sumario(args) -> int:
    pasta = Path(args.pasta)
    livro = _carregar_livro(args.pasta)
    if args.de:
        return _trocar_sumario(pasta, livro, args.de, args.descartar)
    if args.descartar:
        raise ErroDeUso("--descartar só vale junto com --de")
    if not livro.capitulos:
        print("Nenhum capítulo no livro. Rode: sumario PASTA --de ARQ")
        return 0
    for capitulo in livro.capitulos:
        print(f"{capitulo.numero}. {capitulo.titulo} [{capitulo.estado}]")
    return 0


# --- modelos ------------------------------------------------------------------------------

def comando_modelos(args) -> int:
    provedor = _criar_provedor(args.provedor)
    try:
        modelos = provedor.listar_modelos()
    except provedores.FalhaDoProvedor as falha:
        print(f"erro: {falha}", file=sys.stderr)
        return 1
    print("\n".join(sorted(modelos)))
    return 0


# --- escrever -----------------------------------------------------------------------------

def comando_escrever(args) -> int:
    pasta = Path(args.pasta)
    livro = _carregar_livro(args.pasta)
    provedor = _criar_provedor(args.provedor)
    if not livro.capitulos:
        raise ErroDeUso("o livro não tem capítulos; rode sumario PASTA --de ARQ")

    def dizer(linha: str, **kwargs) -> None:
        print(linha, flush=True, **kwargs)   # o comando roda em segundo plano e é lido enquanto roda

    def ao_progredir(numero: int, total: int, estado: str) -> None:
        if estado == "pronto":
            dizer(f"capítulo {numero} de {total}")
        elif estado == "memoria":
            dizer(f"capítulo {numero} de {total}: já estava pronto, entrou na memória do livro")

    try:
        with trava(pasta, ao_avisar=dizer):
            resultado = escrever_livro(pasta, provedor, args.modelo, ao_progredir,
                                       modelo_auxiliar=args.modelo_auxiliar, ao_avisar=dizer)
    except LivroOcupado as ocupado:
        raise ErroDeUso(_livro_ocupado(ocupado, pasta, "acompanhe com status e não rode dois escrever "
                                                        "na mesma pasta")) from None
    except PromptsInvalidos as erro:
        raise ErroDeUso(f"{erro} Nada foi pedido ao modelo.") from None
    except provedores.FalhaDoProvedor as falha:
        dizer(f"erro: {falha}", file=sys.stderr)
        return 1

    livro = carregar(pasta)
    if not resultado.escritos and not resultado.dobrados and all(c.estado == "pronto" for c in livro.capitulos):
        dizer(f"Os {len(livro.capitulos)} capítulos já estão prontos; nada foi escrito.")
        return 0
    com_erro = [c for c in livro.capitulos if c.estado == "erro"]
    for capitulo in com_erro:
        dizer(f"erro no capítulo {capitulo.numero}: {capitulo.erro}", file=sys.stderr)
    if com_erro:
        if all(c.erro == ERRO_LIMITE_SEM_TEXTO for c in com_erro):
            dizer("Escolha outro modelo com o comando modelos e rode escrever com ele no --modelo.",
                  file=sys.stderr)
        else:
            dizer("Rode escrever de novo para continuar de onde parou.", file=sys.stderr)
        return 1
    dizer("Todos os capítulos estão prontos.")
    return 0


# --- status -------------------------------------------------------------------------------

def comando_status(args) -> int:
    livro = _carregar_livro(args.pasta)
    contagem = {estado: sum(1 for c in livro.capitulos if c.estado == estado)
                for estado in ("pronto", "pendente", "escrevendo", "erro")}
    partes = [_plural(contagem["pronto"], "pronto", "prontos"),
              _plural(contagem["pendente"], "pendente", "pendentes")]
    if contagem["escrevendo"]:
        partes.append(f"{contagem['escrevendo']} interrompido(s) no meio")
    partes.append(f"{contagem['erro']} com erro")
    print(f"{livro.titulo}: " + ", ".join(partes))
    for capitulo in livro.capitulos:
        if capitulo.estado == "erro":
            print(f"capítulo {capitulo.numero} {capitulo.titulo}: {capitulo.erro}")
        elif capitulo.estado == "pronto" and capitulo.cortado:
            print(f"capítulo {capitulo.numero} {capitulo.titulo}: cortado pelo limite de tokens do modelo; "
                  "o fim pode estar faltando")
    return 0


# --- verificar ----------------------------------------------------------------------------

CODIGO_COM_ACHADOS = 3
TETO_DO_TEXTO_NA_TELA = 200   # texto escrito por modelo nunca passa disso numa linha

# uma frase para cada tipo de verificar.TIPOS (um teste confere que nenhum fica sem)
_FRASES_DOS_ACHADOS = {
    "nome-fora-da-ficha": "{}",   # observação: os nomes vão juntos numa linha por capítulo
    "nome-parecido-com-a-ficha": "nome que não está na ficha e se parece com um que está: {}; "
                                 "confira se é o mesmo escrito de outro jeito",
    "termo-grafado-diferente": "grafia diferente da que a ficha fixou: {}",
    "pendencia-aberta": "o livro acabou e esta pendência não foi fechada: {}",
    "tamanho-fora-do-alvo": "capítulo fora do tamanho dos demais: {}",
    "resumo-fora-do-tamanho": "{}",
    "ficha-grande-demais": "{}",
    "capitulo-cortado": 'o modelo parou no limite de tokens ao escrever "{}": o fim pode estar faltando; '
                        'leia o final do capítulo',
    "capitulo-sem-texto": 'o capítulo "{}" está pronto mas sem texto (o .md sumiu ou está vazio): '
                          'no PDF ele teria só a abertura',
}


def _frase_do_achado(achado) -> str:
    return _FRASES_DOS_ACHADOS[achado.tipo].format(_limpar(achado.detalhe))


def _linhas_de_avisos(pasta: str) -> list[str]:
    try:
        texto = (Path(pasta) / ARQUIVO_AVISOS).read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    return [linha for linha in texto.splitlines() if linha.strip()]


def _limpar(texto: str) -> str:
    """Texto escrito por modelo, seguro para o terminal: uma linha, sem caracteres de controle
    ou de formatação (ESC, inversão de direção), no máximo TETO_DO_TEXTO_NA_TELA caracteres."""
    limpo = " ".join(texto.split())
    limpo = "".join(c for c in limpo if unicodedata.category(c) not in ("Cc", "Cf"))
    if len(limpo) > TETO_DO_TEXTO_NA_TELA:
        limpo = limpo[:TETO_DO_TEXTO_NA_TELA - 1] + "…"
    return limpo


def _imprimir_achados(achados) -> None:
    print(f"{_plural(len(achados), 'ponto a conferir', 'pontos a conferir')}:")
    capitulo_atual = None
    for achado in achados:
        if achado.capitulo != capitulo_atual:
            capitulo_atual = achado.capitulo
            print("O livro inteiro:" if capitulo_atual == 0 else f"Capítulo {capitulo_atual}:")
        print(f"  - {_frase_do_achado(achado)}")


def _imprimir_observacoes(observacoes) -> None:
    """Nomes fora da ficha: uma linha por capítulo, sem mudar o código de saída."""
    if not observacoes:
        return
    print("Nomes que não estão na ficha (só para conferir; não contam como problema):")
    por_capitulo: dict[int, list[str]] = {}
    for observacao in observacoes:
        por_capitulo.setdefault(observacao.capitulo, []).append(_limpar(observacao.detalhe))
    for numero, nomes in por_capitulo.items():
        print(f"  Capítulo {numero}: {', '.join(nomes)}")


def _imprimir_avisos(pasta: str) -> None:
    avisos = _linhas_de_avisos(pasta)
    cortes = [linha for linha in avisos if AVISO_CAPITULO_CORTADO in linha]
    memoria = [linha for linha in avisos if AVISO_CAPITULO_CORTADO not in linha]
    if cortes:
        print(f"{ARQUIVO_AVISOS}: {_plural(len(cortes), 'capítulo cortado', 'capítulos cortados')} pelo limite "
              "de tokens ao escrever (o fim pode estar faltando):")
        for linha in cortes:
            print(f"  {_limpar(linha)}")
    if memoria:
        print(f"{ARQUIVO_AVISOS}: {_plural(len(memoria), 'atualização falhou', 'atualizações falharam')} "
              "ao escrever (resumo ou ficha):")
        for linha in memoria:
            print(f"  {_limpar(linha)}")


def comando_verificar(args) -> int:
    livro = _carregar_livro(args.pasta)
    memoria = ler_memoria(Path(args.pasta))
    problema = memoria.problema
    if problema == "não existe" and not any(c.estado == "pronto" for c in livro.capitulos):
        print("Nada a verificar ainda: nenhum capítulo está pronto.")
        _imprimir_avisos(args.pasta)
        return 0
    if problema:
        print(f"O arquivo {ARQUIVO_CONTINUIDADE} {problema}: sem ele não dá para conferir nomes, "
              "termos, pendências nem o resumo; só o tamanho dos capítulos foi conferido.")
        achados = [a for a in verificar(livro, Ficha()) if a.tipo in SEM_A_MEMORIA]
        if achados:
            _imprimir_achados(achados)
        _imprimir_avisos(args.pasta)
        return CODIGO_COM_ACHADOS   # o livro não pôde ser verificado por inteiro
    achados, observacoes = separar(verificar(livro, memoria.ficha, memoria.resumo))
    if achados:
        _imprimir_achados(achados)
    else:
        print("O livro passou na verificação: nenhum ponto a conferir.")
    _imprimir_observacoes(observacoes)
    _imprimir_avisos(args.pasta)
    return CODIGO_COM_ACHADOS if achados else 0


# --- exportar -----------------------------------------------------------------------------

def comando_exportar(args) -> int:
    pasta = Path(args.pasta)
    livro = _carregar_livro(args.pasta)
    if not args.pdf:
        raise ErroDeUso("diga o formato de saída: --pdf")
    if args.nivel not in NIVEIS:
        raise ErroDeUso(f"nível desconhecido: {args.nivel} (use {', '.join(NIVEIS)})")
    if args.formato and args.formato not in FORMATOS:
        raise ErroDeUso(f"formato desconhecido: {args.formato} (use {', '.join(FORMATOS)})")
    if args.formato:   # só nesta exportação: livro.json não muda
        livro = dataclasses.replace(livro, formato=args.formato)
    if not any(c.estado == "pronto" for c in livro.capitulos):
        raise ErroDeUso("nenhum capítulo está pronto; rode escrever antes de exportar")

    arquivo = PASTA_DOS_ESTILOS / livro.estilo / "variacoes.json"
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dados = None
    if not isinstance(dados, dict) or not dados:
        raise ErroDeUso(f"as variações do estilo {livro.estilo} estão ausentes ou ilegíveis ({arquivo})")
    variacoes = list(dados)
    variacao = args.variacao or variacoes[0]
    if variacao not in variacoes:
        raise ErroDeUso(f"variação desconhecida: {variacao} (use {', '.join(variacoes)})")

    try:
        html = montar(livro, livro.estilo, variacao, PASTA_DOS_ESTILOS, args.nivel,
                      para_impressao=args.impressao, variacoes=dados)
    except ValueError as erro:
        raise ErroDeUso(str(erro)) from None
    destino = pasta / "livro.pdf"
    try:
        imprimir_pdf(html, destino)
        paginas = contar_paginas(destino)
    except FalhaNaImpressao as falha:
        print(f"erro: {falha}", file=sys.stderr)
        return 1
    print(f"{destino}: {_plural(paginas, 'página', 'páginas')}.")
    for capitulo in livro.capitulos:
        if capitulo.estado == "pronto" and not capitulo.texto.strip():
            print(f'aviso: o capítulo {capitulo.numero} "{_limpar(capitulo.titulo)}" está pronto mas sem texto '
                  f"(o .md sumiu ou está vazio): no PDF ele tem só a abertura")
    de_fora = sum(1 for c in livro.capitulos if c.estado != "pronto")
    if de_fora:
        print(f"{_plural(de_fora, 'capítulo ficou', 'capítulos ficaram')} de fora do PDF: "
              f"{'não está pronto' if de_fora == 1 else 'não estão prontos'}.")
    aviso = aviso_de_medianiz(livro.formato, paginas, args.nivel)
    if aviso:
        print(aviso)
    return 0


# --- argumentos ---------------------------------------------------------------------------

class _Parser(argparse.ArgumentParser):
    """Erro de uso em uma linha, em português, sem despejar o texto de uso."""

    def error(self, message):
        print(f"erro de uso: {' '.join(message.split())} (veja {self.prog} --help)", file=sys.stderr)
        sys.exit(2)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="arkenbook", description="Escreve um livro capítulo a capítulo e imprime em PDF.")
    sub = parser.add_subparsers(dest="comando", required=True)

    novo = sub.add_parser("novo", help="cria o livro a partir de um arquivo de briefing")
    novo.add_argument("pasta")
    novo.add_argument("--briefing", required=True, help="arquivo de texto com o briefing e os marcadores de capítulo")
    novo.add_argument("--titulo", required=True)
    novo.add_argument("--autor", required=True)
    novo.add_argument("--estilo", default="editorial-classico")
    novo.add_argument("--formato", default="celular")
    novo.add_argument("--idioma", default="pt")
    novo.set_defaults(funcao=comando_novo)

    sumario = sub.add_parser("sumario", help="mostra a lista de capítulos, ou a troca com --de")
    sumario.add_argument("pasta")
    sumario.add_argument("--de", metavar="ARQ", help="arquivo com a nova lista de capítulos")
    sumario.add_argument("--descartar", action="store_true", help="com --de: aceita apagar texto já escrito")
    sumario.set_defaults(funcao=comando_sumario)

    modelos = sub.add_parser("modelos", help="lista os modelos que a sua chave alcança")
    modelos.add_argument("--provedor", required=True)
    modelos.set_defaults(funcao=comando_modelos)

    escrever = sub.add_parser("escrever", help="escreve os capítulos que ainda não estão prontos")
    escrever.add_argument("pasta")
    escrever.add_argument("--provedor", required=True)
    escrever.add_argument("--modelo", required=True)
    escrever.add_argument("--modelo-auxiliar", metavar="M",
                          help="modelo do mesmo provedor para o resumo e a ficha (padrão: o --modelo)")
    escrever.set_defaults(funcao=comando_escrever)

    status = sub.add_parser("status", help="mostra quantos capítulos estão prontos e quais falharam")
    status.add_argument("pasta")
    status.set_defaults(funcao=comando_status)

    verificar_ = sub.add_parser("verificar", help="confere a coerência do livro com a ficha, sem usar a rede")
    verificar_.add_argument("pasta")
    verificar_.set_defaults(funcao=comando_verificar)

    exportar = sub.add_parser("exportar", help="monta o livro e imprime em PDF")
    exportar.add_argument("pasta")
    exportar.add_argument("--pdf", action="store_true")
    exportar.add_argument("--variacao")
    exportar.add_argument("--nivel", default="medio")
    exportar.add_argument("--impressao", action="store_true", help="página branca, para gráfica ou Amazon KDP")
    exportar.add_argument("--formato", help="outro formato só nesta exportação (o do livro não muda)")
    exportar.set_defaults(funcao=comando_exportar)
    return parser


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    try:
        return args.funcao(args)
    except KeyboardInterrupt:
        print("interrompido; rode o mesmo comando para retomar", file=sys.stderr, flush=True)
        return 130
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    except OSError as erro:   # problema do ambiente do usuário (permissão, pasta que é arquivo, disco)
        onde = f" ({erro.filename})" if erro.filename else ""
        print(f"erro: {erro.strerror or 'falha ao ler ou gravar um arquivo'}{onde}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
