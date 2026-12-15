#!/usr/bin/env python3
"""Verificação mecânica de coerência do livro (projeto, 9.7): sem rede, sem modelo.

Compara o texto dos capítulos prontos com a ficha de continuidade e com o resumo corrido
e devolve uma lista de registros. Cada um é um achado (algo a conferir: o verificar sai com 3)
ou uma observação (nome que não está na ficha: só informa, não muda o código de saída). O texto e a ficha vêm do modelo: são só dado. Nunca se
executa nada deles, e nenhuma expressão regular é montada a partir deles. Todo o trabalho
é linear no tamanho do livro. Este módulo não lê arquivo nem imprime.

Só biblioteca padrão.
"""
import difflib
import json
import re
import statistics
import unicodedata
from dataclasses import asdict, dataclass

from continuidade import Ficha
from livro import Livro

# --- limites -------------------------------------------------------------------------------
TETO_FICHA_CARACTERES = 12000        # a ficha em JSON não pode passar disso
RESUMO_MAXIMO_PALAVRAS = 800         # acima disso o resumo corrido deixou de condensar
RESUMO_MINIMO_PALAVRAS = 400         # abaixo disso, com capítulos suficientes, está curto demais
CAPITULOS_PARA_EXIGIR_RESUMO_MINIMO = 3
TAMANHO_MINIMO = 0.7                 # fração da mediana de palavras por capítulo
TAMANHO_MAXIMO = 1.3
CAPITULOS_PARA_AVALIAR_TAMANHO = 3
MAXIMO_DE_PALAVRAS_DO_TERMO = 12     # termos maiores que isso não são procurados no texto
TERMINADORES_DE_FRASE = ".!?…:"
PARECENCA_MINIMA = 0.7               # difflib: a partir daqui um nome lembra uma chave da ficha
LETRAS_PARA_COMPARAR = 3             # palavra mais curta que isso não é comparada

ACHADOS = ("nome-parecido-com-a-ficha", "termo-grafado-diferente", "pendencia-aberta",
           "tamanho-fora-do-alvo", "resumo-fora-do-tamanho", "ficha-grande-demais",
           "capitulo-cortado", "capitulo-sem-texto")
OBSERVACOES = ("nome-fora-da-ficha",)
TIPOS = ACHADOS + OBSERVACOES
# o que não depende da ficha nem do resumo: vale mesmo sem o continuidade.json
SEM_A_MEMORIA = ("tamanho-fora-do-alvo", "capitulo-cortado", "capitulo-sem-texto")

_PALAVRA = re.compile(r"[^\W_]+")
_LIGA_NOME = re.compile(r"[ \t ]+|-")
_LIGA_TERMO = re.compile(r"[ \t\u00a0'’-]+")   # o que pode separar as palavras de um termo
# chave que entra na regra E: palavras ligadas só por espaço, hífen ou apóstrofo
_CHAVE_DE_TERMO = re.compile(r"[^\W_]+(?:[ \t\u00a0'’-]+[^\W_]+)*")


@dataclass(frozen=True)
class Achado:
    tipo: str
    capitulo: int   # 0 quando o achado é sobre o livro inteiro
    detalhe: str


# --- apoio --------------------------------------------------------------------------------

def _reduzir(palavra: str) -> str:
    """Minúscula e sem acento."""
    decomposta = unicodedata.normalize("NFKD", palavra.casefold())
    return "".join(c for c in decomposta if not unicodedata.combining(c))


def _palavras_de(texto: str) -> list[str]:
    return [_reduzir(p) for p in _PALAVRA.findall(texto)]


def _capitulos_examinados(livro: Livro) -> list:
    """Só capítulo pronto e com texto entra na verificação, em ordem de número."""
    return sorted((c for c in livro.capitulos if c.estado == "pronto" and c.texto.strip()),
                  key=lambda c: c.numero)


def _contar_palavras(texto: str) -> int:
    return len(texto.split())


def _chaves_da_ficha(ficha: Ficha) -> list[str]:
    return [*ficha.personagens, *ficha.lugares, *ficha.termos]


def _capitalizada(palavra: str) -> bool:
    """Começa em maiúscula, tem mais de uma letra e não é sigla (tudo em maiúsculas)."""
    return len(palavra) > 1 and palavra[0].isupper() and not palavra.isupper()


# --- nome-fora-da-ficha e nome-parecido-com-a-ficha --------------------------------------------

def _nomes_do_texto(texto: str):
    """Gera (forma_escrita, palavras_reduzidas) de cada sequência de palavras capitalizadas."""
    for linha in texto.splitlines():
        if linha.lstrip().startswith("#"):
            continue
        corrente: list[re.Match] = []
        abre_frase = False
        anterior_fim = 0
        for indice, achada in enumerate(_PALAVRA.finditer(linha)):
            lacuna = linha[anterior_fim:achada.start()]
            anterior_fim = achada.end()
            inicio = indice == 0 or any(t in lacuna for t in TERMINADORES_DE_FRASE)
            if not _capitalizada(achada.group()):
                yield from _fechar(linha, corrente, abre_frase)
                corrente = []
                continue
            if corrente and not inicio and _LIGA_NOME.fullmatch(lacuna):
                corrente.append(achada)
                continue
            yield from _fechar(linha, corrente, abre_frase)
            corrente, abre_frase = [achada], inicio
        yield from _fechar(linha, corrente, abre_frase)


def _fechar(linha: str, sequencia: list, abre_frase: bool):
    """A primeira palavra de uma sequência que abre frase não conta: toda frase começa em maiúscula."""
    palavras = sequencia[1:] if abre_frase else sequencia
    if palavras:
        yield (linha[palavras[0].start():palavras[-1].end()],
               tuple(_reduzir(p.group()) for p in palavras))


def _palavras_das_chaves(ficha: Ficha) -> dict[str, str]:
    """Cada palavra reduzida das chaves da ficha, com a chave (como escrita) de onde veio."""
    origem: dict[str, str] = {}
    for chave in _chaves_da_ficha(ficha):
        for palavra in _palavras_de(chave):
            if len(palavra) >= LETRAS_PARA_COMPARAR:
                origem.setdefault(palavra, chave)
    return origem


def _chave_parecida(palavras: tuple[str, ...], conhecidas: set[str],
                    das_chaves: dict[str, str]) -> str | None:
    """A chave da ficha que uma palavra desconhecida do nome lembra (mesma primeira letra e
    parecença de pelo menos PARECENCA_MINIMA), ou None."""
    for palavra in palavras:
        if palavra in conhecidas or len(palavra) < LETRAS_PARA_COMPARAR:
            continue
        comparador = difflib.SequenceMatcher(b=palavra, autojunk=False)
        melhor, chave = 0.0, None
        for candidata, origem in das_chaves.items():
            if candidata[0] != palavra[0]:
                continue
            comparador.set_seq1(candidata)
            if comparador.real_quick_ratio() < PARECENCA_MINIMA or comparador.quick_ratio() < PARECENCA_MINIMA:
                continue
            parecenca = comparador.ratio()
            if parecenca >= PARECENCA_MINIMA and parecenca > melhor:
                melhor, chave = parecenca, origem
        if chave is not None:
            return chave
    return None


def _nomes_fora_da_ficha(livro: Livro, ficha: Ficha, capitulos: list) -> list[Achado]:
    # Heurística: não distingue nome próprio de qualquer outra palavra capitalizada que não
    # abre frase (dias da semana, meses, gentílicos e títulos em inglês, substantivos em
    # alemão, palavras em caixa alta de ênfase, uma frase que continua depois de uma
    # abreviatura com ponto). Só enxerga o que está na ficha, no título e no autor do livro.
    # Também deixa passar nomes: depois de uma abreviatura como "Sr." ou "Dr." a palavra
    # seguinte conta como começo de frase e nunca é conferida ("Sr. Teodósio"), e a própria
    # abreviatura ("Sr") é reportada como se fosse um nome.
    # Um nome desconhecido que lembra uma chave da ficha (Teodósio e Teodoro) é achado; os
    # demais são só observação: um livro de não ficção cita marcas, lugares e instituições
    # que nenhuma ficha lista.
    conhecidas = set(_palavras_de(" ".join([*_chaves_da_ficha(ficha), livro.titulo, livro.autor])))
    das_chaves = _palavras_das_chaves(ficha)
    vistos: set[tuple[str, ...]] = set()
    achados = []
    for capitulo in capitulos:
        for escrito, palavras in _nomes_do_texto(capitulo.texto):
            if palavras in vistos or all(p in conhecidas for p in palavras):
                continue
            vistos.add(palavras)
            chave = _chave_parecida(palavras, conhecidas, das_chaves)
            if chave is None:
                achados.append(Achado("nome-fora-da-ficha", capitulo.numero, escrito))
            else:
                achados.append(Achado("nome-parecido-com-a-ficha", capitulo.numero,
                                      f'"{escrito}" lembra "{chave}"'))
    return achados


# --- termo-grafado-diferente ----------------------------------------------------------------

def _primeira_minuscula(texto: str) -> str:
    """Para comparar grafias: a caixa da primeira letra e o tipo de apóstrofo não contam."""
    texto = texto.replace("’", "'")
    return texto[:1].lower() + texto[1:]


def _termos_grafados_diferente(ficha: Ficha, capitulos: list) -> list[Achado]:
    por_forma: dict[tuple[str, ...], list[str]] = {}
    for chave in _chaves_da_ficha(ficha):
        if not _CHAVE_DE_TERMO.fullmatch(chave.strip()):
            continue   # pontuação, símbolo ou chave vazia: a regra E não sabe comparar
        palavras = tuple(_palavras_de(chave))
        if len(palavras) <= MAXIMO_DE_PALAVRAS_DO_TERMO:
            por_forma.setdefault(palavras, []).append(chave)
    if not por_forma:
        return []
    tamanhos = sorted({len(p) for p in por_forma})
    achados = set()
    for capitulo in capitulos:
        texto = capitulo.texto
        achadas = list(_PALAVRA.finditer(texto))
        reduzidas = [_reduzir(a.group()) for a in achadas]
        # alcance[i]: quantas palavras seguidas, a partir de i, estão ligadas por espaço ou hífen
        alcance = [1] * len(achadas)
        for i in range(len(achadas) - 2, -1, -1):
            if _LIGA_TERMO.fullmatch(texto[achadas[i].end():achadas[i + 1].start()]):
                alcance[i] = alcance[i + 1] + 1
        for i in range(len(achadas)):
            for tamanho in tamanhos:
                if tamanho > alcance[i]:
                    break
                chaves = por_forma.get(tuple(reduzidas[i:i + tamanho]))
                if not chaves:
                    continue
                escrito = texto[achadas[i].start():achadas[i + tamanho - 1].end()]
                if any(_primeira_minuscula(escrito) == _primeira_minuscula(c) for c in chaves):
                    continue
                esperado = sorted(chaves)[0]
                achados.add(Achado("termo-grafado-diferente", capitulo.numero,
                                   f'escrito "{escrito}", a ficha fixou "{esperado}"'))
    return list(achados)


# --- pendencia-aberta -----------------------------------------------------------------------

def _pendencias_abertas(livro: Livro, ficha: Ficha) -> list[Achado]:
    if not livro.capitulos or any(c.estado != "pronto" for c in livro.capitulos):
        return []   # com o livro inacabado, fio solto é o estado normal
    ultimo = max(c.numero for c in livro.capitulos)
    return [Achado("pendencia-aberta", ultimo, pendencia) for pendencia in ficha.pendencias]


# --- tamanho-fora-do-alvo -------------------------------------------------------------------

def _tamanhos_fora_do_alvo(capitulos: list) -> list[Achado]:
    if len(capitulos) < CAPITULOS_PARA_AVALIAR_TAMANHO:
        return []
    contagens = [(c.numero, _contar_palavras(c.texto)) for c in capitulos]
    alvo = statistics.median(n for _, n in contagens)
    return [Achado("tamanho-fora-do-alvo", numero,
                   f"{n} palavras; o alvo é {alvo:g} (a mediana dos capítulos)")
            for numero, n in contagens
            if n < alvo * TAMANHO_MINIMO or n > alvo * TAMANHO_MAXIMO]


# --- resumo e ficha -------------------------------------------------------------------------

def _resumo_fora_do_tamanho(livro: Livro, resumo: str | None) -> list[Achado]:
    if resumo is None:
        return []
    palavras = _contar_palavras(resumo)
    prontos = sum(1 for c in livro.capitulos if c.estado == "pronto")
    if palavras > RESUMO_MAXIMO_PALAVRAS or (
            prontos >= CAPITULOS_PARA_EXIGIR_RESUMO_MINIMO and palavras < RESUMO_MINIMO_PALAVRAS):
        return [Achado("resumo-fora-do-tamanho", 0,
                       f"o resumo tem {palavras} palavras; o esperado é de "
                       f"{RESUMO_MINIMO_PALAVRAS} a {RESUMO_MAXIMO_PALAVRAS}")]
    return []


def _ficha_grande_demais(ficha: Ficha) -> list[Achado]:
    tamanho = len(json.dumps(asdict(ficha), ensure_ascii=False))
    if tamanho > TETO_FICHA_CARACTERES:
        return [Achado("ficha-grande-demais", 0,
                       f"a ficha tem {tamanho} caracteres; o teto é {TETO_FICHA_CARACTERES}")]
    return []


# --- capítulos que o limite do modelo cortou ---------------------------------------------------

def _capitulos_cortados(livro: Livro) -> list[Achado]:
    return [Achado("capitulo-cortado", c.numero, c.titulo)
            for c in livro.capitulos if c.estado == "pronto" and c.cortado]


def _capitulos_sem_texto(livro: Livro) -> list[Achado]:
    """Capítulo pronto cujo .md sumiu ou está vazio: o PDF teria só a abertura dele."""
    return [Achado("capitulo-sem-texto", c.numero, c.titulo)
            for c in livro.capitulos if c.estado == "pronto" and not c.texto.strip()]


# --- composição -----------------------------------------------------------------------------

def separar(registros: list[Achado]) -> tuple[list[Achado], list[Achado]]:
    """(achados, observações), cada lista na ordem em que veio."""
    return ([r for r in registros if r.tipo not in OBSERVACOES],
            [r for r in registros if r.tipo in OBSERVACOES])


def verificar(livro: Livro, ficha: Ficha, resumo: str | None = None) -> list[Achado]:
    """Todos os achados e observações mecânicos, ordenados por capítulo, tipo e detalhe."""
    capitulos = _capitulos_examinados(livro)
    achados = [
        *_nomes_fora_da_ficha(livro, ficha, capitulos),
        *_termos_grafados_diferente(ficha, capitulos),
        *_pendencias_abertas(livro, ficha),
        *_tamanhos_fora_do_alvo(capitulos),
        *_resumo_fora_do_tamanho(livro, resumo),
        *_ficha_grande_demais(ficha),
        *_capitulos_cortados(livro),
        *_capitulos_sem_texto(livro),
    ]
    return sorted(achados, key=lambda a: (a.capitulo, a.tipo, a.detalhe))
