#!/usr/bin/env python3
"""Laço de escrita capítulo a capítulo, com retomada.

continuidade.json guarda o resumo corrido, a ficha e a marca `ate_capitulo`: resumo e ficha cobrem os
capítulos 1 até a marca. O laço percorre, em ordem, os capítulos acima da marca: escreve o que não está
pronto, dobra o capítulo na memória (resumo e ficha) e avança a marca. Cada passo vai a disco antes do
seguinte, então um processo morto em qualquer ponto perde no máximo a chamada que estava no ar, e rodar
de novo continua dali. Uma resposta ilegível ou cortada do resumo ou da ficha fica no avisos.log e a
marca avança; uma chamada que falhou (FalhaDoProvedor) para a rodada sem tocar na memória daquele
capítulo, e a próxima rodada refaz as duas chamadas dele. Quem chama entrega um provedor já montado: este módulo não abre conexão nem toca
em chave.

Só biblioteca padrão.
"""
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from continuidade import (Ficha, carregar_prompts, ler_ficha, ler_memoria, mensagens_de_ficha,
                          mensagens_de_resumo, montar_mensagens, salvar_continuidade)
from livro import carregar, salvar, salvar_capitulo, uma_linha
from provedores import FalhaDoProvedor

MAX_TOKENS_CAPITULO = 8000
MAX_TOKENS_RESUMO = 2000
MAX_TOKENS_FICHA = 3000

ARQUIVO_AVISOS = "avisos.log"
ARQUIVO_TRAVA = "escrever.trava"
# uma trava ainda sem PID e mais nova que isso é de quem acabou de criá-la
TRAVA_RECENTE_SEGUNDOS = 10
# a linha do avisos.log de um capítulo cortado (o verificar a mostra separada das do resumo e da ficha)
AVISO_CAPITULO_CORTADO = ("o modelo parou no limite de tokens e o texto pode ter ficado sem o fim; o capítulo "
                          "foi guardado assim mesmo")
# capítulo vazio E cortado: repetir com o mesmo modelo gasta o mesmo limite de novo
ERRO_LIMITE_SEM_TEXTO = ("o modelo gastou todo o limite de tokens antes de escrever qualquer texto (um modelo "
                         "que raciocina pode gastá-lo todo pensando); tente outro modelo")


class LivroOcupado(Exception):
    """Outro escrever está rodando nesta pasta. `pid` é o dele, ou None se ainda não deu para ler."""

    def __init__(self, pid: int | None):
        super().__init__(pid)
        self.pid = pid


class PromptsInvalidos(Exception):
    """referencias/prompts.md não tem uma seção que o escrever usa: nada foi pedido ao modelo."""


@dataclass
class Resultado:
    escritos: list[int] = field(default_factory=list)   # capítulos escritos agora
    dobrados: list[int] = field(default_factory=list)   # capítulos que entraram na memória agora


def _avisar(pasta: Path, numero: int, aviso: str) -> None:
    """Anota um aviso numa linha de avisos.log. Só para diagnóstico: o subcomando verificar mostra as linhas."""
    with (Path(pasta) / ARQUIVO_AVISOS).open("a", encoding="utf-8") as arquivo:
        arquivo.write(f"capítulo {numero}: {uma_linha(aviso)}\n")


# --- a trava: um escrever por pasta -----------------------------------------------------------

def _pid_vivo(pid: int) -> bool:
    if pid == os.getpid():
        return True
    if os.name == "nt":   # no Windows nativo os.kill(pid, 0) encerra o processo: não se pergunta
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:   # existe, mas é de outro usuário
        return True
    return True


def _ler_pid(caminho: Path) -> int | None:
    try:
        texto = caminho.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return int(texto) if texto.isdigit() and int(texto) > 0 else None


@contextmanager
def trava(pasta: Path, ao_avisar=None):
    """Cria a trava da pasta (O_EXCL, com o PID dentro) e a remove ao sair, aconteça o que acontecer.

    Trava de um processo que não existe mais é velha: é trocada, com um aviso. Trava de um processo vivo
    levanta LivroOcupado e não é tocada. No Windows nativo toda trava existente conta como ocupada.
    Um processo morto à força (kill -9) deixa o arquivo; a próxima rodada o troca."""
    caminho = Path(pasta) / ARQUIVO_TRAVA
    for tentativa in range(2):
        try:
            descritor = os.open(caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            pid = _ler_pid(caminho)
            # no Windows nativo não há como saber se o dono vive: a trava que existe está ocupada
            if tentativa or os.name == "nt" or (pid is not None and _pid_vivo(pid)):
                raise LivroOcupado(pid) from None
            if pid is None:
                try:
                    if time.time() - caminho.stat().st_mtime < TRAVA_RECENTE_SEGUNDOS:
                        raise LivroOcupado(None) from None
                except FileNotFoundError:
                    pass
            try:
                caminho.unlink()
            except FileNotFoundError:
                pass
            if ao_avisar:
                quem = f"do processo {pid}, que não existe mais" if pid else "sem um PID legível"
                ao_avisar(f"A trava {ARQUIVO_TRAVA} era {quem}: foi trocada por uma nova.")
            continue
        with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
            arquivo.write(str(os.getpid()))
        break
    try:
        yield
    finally:
        try:
            caminho.unlink()
        except FileNotFoundError:
            pass


# --- de onde a memória parte --------------------------------------------------------------------

def _prontos_do_comeco(capitulos) -> int:
    ate = 0
    for capitulo in capitulos:
        if capitulo.estado != "pronto":
            break
        ate = capitulo.numero
    return ate


def _ponto_de_partida(pasta: Path, capitulos, ao_avisar) -> tuple[Ficha, str, int]:
    """(ficha, resumo, marca) de onde o laço parte. Memória incoerente com o livro recomeça do zero."""
    memoria = ler_memoria(pasta)
    prontos = sum(1 for c in capitulos if c.estado == "pronto")
    if memoria.problema is None and memoria.ate_capitulo is None:   # arquivo antigo, sem a marca
        return memoria.ficha, memoria.resumo, _prontos_do_comeco(capitulos)
    ate = memoria.ate_capitulo or 0
    coerente = (memoria.problema is None and ate <= len(capitulos)
                and all(c.estado == "pronto" for c in capitulos if c.numero <= ate))
    if coerente and ate > 0:
        return memoria.ficha, memoria.resumo, ate
    if prontos:
        # A memória velha não vale mais: grava o ponto zero antes da primeira chamada, para que uma
        # falha no meio deixe a memória refeita até ali, e nunca uma memória vazia com a marca adiante.
        if ao_avisar:
            ao_avisar(f"A memória do livro (resumo e ficha) vai ser refeita desde o capítulo 1, relendo "
                      f"{prontos} {'capítulo pronto' if prontos == 1 else 'capítulos prontos'}: custa duas "
                      f"chamadas curtas ao modelo por capítulo.")
        salvar_continuidade(pasta, Ficha(), "", ate_capitulo=0)
    return Ficha(), "", 0


# --- o laço ---------------------------------------------------------------------------------------

def _parou_no_limite(provedor) -> bool:
    """O provedor diz, depois de cada gerar, se a resposta parou no limite de tokens."""
    return getattr(provedor, "cortado", False) is True


def _escrever_capitulo(pasta, livro, capitulo, provedor, modelo, resumo, ficha, prompts, ao_avisar) -> bool:
    """Escreve um capítulo. Devolve False se o provedor falhou (o capítulo fica em erro)."""
    capitulo.estado = "escrevendo"
    capitulo.erro = ""
    capitulo.cortado = False
    salvar(livro, pasta, textos=False)
    try:
        texto = provedor.gerar(modelo, montar_mensagens(livro, capitulo.numero, resumo, ficha,
                                                        prompt=prompts["capitulo"]),
                               MAX_TOKENS_CAPITULO)
        if not isinstance(texto, str) or not texto.strip():
            if _parou_no_limite(provedor):
                raise FalhaDoProvedor(ERRO_LIMITE_SEM_TEXTO)
            raise FalhaDoProvedor("o modelo devolveu o capítulo vazio")
    except FalhaDoProvedor as falha:
        capitulo.estado = "erro"
        capitulo.erro = str(falha)
        salvar(livro, pasta, textos=False)
        return False
    capitulo.texto = texto
    capitulo.estado = "pronto"
    capitulo.cortado = _parou_no_limite(provedor)
    salvar_capitulo(capitulo, pasta)      # o capítulo é o que custou dinheiro: vai a disco antes do resto
    salvar(livro, pasta, textos=False)
    if capitulo.cortado:
        _avisar(pasta, capitulo.numero, AVISO_CAPITULO_CORTADO)
        if ao_avisar:
            ao_avisar(f"capítulo {capitulo.numero}: {AVISO_CAPITULO_CORTADO}.")
    return True


class FalhaNaMemoria(FalhaDoProvedor):
    """A chamada do resumo ou da ficha falhou: a memória daquele capítulo não foi gravada."""


def _dobrar(pasta, idioma, capitulo, provedor, modelo, resumo, ficha, prompts) -> tuple[str, Ficha]:
    """Leva o capítulo ao resumo e à ficha.

    Uma resposta ilegível, vazia ou cortada fica no avisos.log e o valor anterior fica. Uma chamada que
    falhou levanta FalhaNaMemoria antes de qualquer gravação: nem o resumo novo é guardado, e a próxima
    rodada refaz as duas chamadas deste capítulo."""
    texto = capitulo.texto
    avisos = []   # só vão ao avisos.log se as duas chamadas responderem
    try:
        novo = provedor.gerar(modelo, mensagens_de_resumo(resumo, texto, prompt=prompts["resumo"], idioma=idioma),
                              MAX_TOKENS_RESUMO)
        if _parou_no_limite(provedor):
            avisos.append("resumo não atualizado: cortado pelo limite de tokens; resumo anterior mantido")
        elif isinstance(novo, str) and novo.strip():
            resumo = novo.strip()
        else:
            avisos.append("resumo vazio; resumo anterior mantido")

        bruto = provedor.gerar(modelo, mensagens_de_ficha(ficha, texto, prompt=prompts["ficha"], idioma=idioma),
                               MAX_TOKENS_FICHA)
        if _parou_no_limite(provedor):
            avisos.append("ficha não atualizada: cortado pelo limite de tokens; ficha anterior mantida")
        else:
            ficha, aviso = ler_ficha(bruto, ficha)
            if aviso:
                avisos.append(aviso)
    except FalhaDoProvedor as falha:
        raise FalhaNaMemoria(
            f"{falha} (ao atualizar o resumo e a ficha do capítulo {capitulo.numero}, que está pronto e "
            f"guardado; rodar o mesmo comando de novo continua dali).\nSe o mesmo erro voltar neste capítulo, "
            f"repetir não adianta: use outro --modelo-auxiliar (ou outro provedor)") from None
    for aviso in avisos:
        _avisar(pasta, capitulo.numero, aviso)
    return resumo, ficha


def escrever_livro(pasta: Path, provedor, modelo: str, ao_progredir=None, *, modelo_auxiliar: str | None = None,
                   ao_avisar=None) -> Resultado:
    """Escreve os capítulos que faltam e leva à memória os que ela ainda não cobre, em ordem.

    Os capítulos usam `modelo`; o resumo e a ficha usam `modelo_auxiliar` (padrão: o mesmo `modelo`).

    Uma chamada de resumo ou ficha que falha levanta FalhaNaMemoria (uma FalhaDoProvedor): a marca fica
    no capítulo anterior e o laço para.

    `ao_progredir(numero, total, estado)` é chamado ao fim de cada capítulo, com estado "pronto"
    (escrito agora), "memoria" (já estava pronto e só entrou na memória) ou "erro". `ao_avisar(linha)`
    recebe as frases para o usuário (por exemplo, que a memória vai ser refeita)."""
    pasta = Path(pasta)
    try:
        prompts = carregar_prompts()   # antes da primeira chamada paga
    except ValueError as erro:
        raise PromptsInvalidos(str(erro)) from None
    livro = carregar(pasta)
    capitulos = sorted(livro.capitulos, key=lambda c: c.numero)
    total = len(capitulos)
    ficha, resumo, ate = _ponto_de_partida(pasta, capitulos, ao_avisar)
    resultado = Resultado()

    for capitulo in capitulos:
        if capitulo.numero <= ate:
            continue
        escrito_agora = capitulo.estado != "pronto"
        if escrito_agora and not _escrever_capitulo(pasta, livro, capitulo, provedor, modelo, resumo, ficha,
                                                    prompts, ao_avisar):
            if ao_progredir:
                ao_progredir(capitulo.numero, total, "erro")
            break  # o próximo capítulo depende deste: seguir deixaria um buraco no livro

        resumo, ficha = _dobrar(pasta, livro.idioma, capitulo, provedor, modelo_auxiliar or modelo, resumo,
                                ficha, prompts)
        # o modelo respondeu às duas chamadas: a marca avança mesmo que uma resposta fosse ilegível
        # (fica no avisos.log), para não pagar de novo a cada rodada. Se uma chamada falhou, _dobrar
        # levantou FalhaNaMemoria antes daqui e nada deste capítulo foi gravado na memória.
        ate = capitulo.numero
        salvar_continuidade(pasta, ficha, resumo, ate_capitulo=ate)
        (resultado.escritos if escrito_agora else resultado.dobrados).append(capitulo.numero)
        if ao_progredir:
            ao_progredir(capitulo.numero, total, "pronto" if escrito_agora else "memoria")
    return resultado
