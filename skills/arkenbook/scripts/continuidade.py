#!/usr/bin/env python3
"""Continuidade do livro: ficha, resumo corrido e montagem do contexto.

O contexto entregue ao modelo para escrever um capítulo tem tamanho praticamente
constante, por mais longo que o livro fique. Ele reúne, nesta ordem: briefing global,
sumário da obra (só títulos), resumo corrido, ficha, cauda do capítulo anterior e o
prompt do capítulo pedido.

Os prompts de resumo e de ficha ficam em referencias/prompts.md, não no código.
O texto devolvido pelo modelo é só dado: nunca é executado.

Só biblioteca padrão.
"""
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from livro import Livro, gravar_atomico, idioma_de

ARQUIVO_PROMPTS = Path(__file__).resolve().parent.parent / "referencias" / "prompts.md"
MARCADOR_PROMPT = "## PROMPT:"
ARQUIVO_CONTINUIDADE = "continuidade.json"
PROMPTS_DO_LIVRO = ("resumo", "ficha", "capitulo")   # as seções que um escrever usa, lidas antes da 1a chamada
MARCA_DO_IDIOMA = "{idioma}"   # num prompt, vira o nome do idioma do livro

CAMPOS_DICT = ("personagens", "lugares", "termos", "estilo")
CAMPOS_LISTA = ("fatos", "pendencias")
CAMPO_SUBSTITUIDO = "pendencias"  # as demais listas só acumulam


@dataclass
class Ficha:
    personagens: dict[str, str] = field(default_factory=dict)
    lugares: dict[str, str] = field(default_factory=dict)
    termos: dict[str, str] = field(default_factory=dict)
    fatos: list[str] = field(default_factory=list)
    estilo: dict[str, str] = field(default_factory=dict)
    pendencias: list[str] = field(default_factory=list)


def _copia(ficha: Ficha) -> Ficha:
    return Ficha(**{k: (dict(v) if isinstance(v, dict) else list(v)) for k, v in asdict(ficha).items()})


def _mesclar(dados: dict, anterior: Ficha) -> tuple[Ficha, str]:
    """Soma `dados` à ficha anterior, campo a campo; só `pendencias` é substituída.

    Tipos errados são ignorados e avisados.
    """
    ficha = _copia(anterior)
    avisos = []
    for campo in CAMPOS_DICT:
        if campo not in dados:
            continue
        valor = dados[campo]
        if not isinstance(valor, dict):
            avisos.append(f"campo '{campo}' ignorado: esperava um objeto")
            continue
        destino = getattr(ficha, campo)
        for chave, item in valor.items():
            if isinstance(item, str):
                destino[str(chave)] = item
            else:
                avisos.append(f"entrada '{chave}' de '{campo}' ignorada: esperava texto")
    for campo in CAMPOS_LISTA:
        if campo not in dados:
            continue
        valor = dados[campo]
        if not isinstance(valor, list):
            avisos.append(f"campo '{campo}' ignorado: esperava uma lista")
            continue
        # 'fatos' só cresce; 'pendencias' é o que segue aberto e a lista do modelo a substitui
        destino = [] if campo == CAMPO_SUBSTITUIDO else getattr(ficha, campo)
        for item in valor:
            if not isinstance(item, str):
                avisos.append(f"item de '{campo}' ignorado: esperava texto")
            elif item not in destino:
                destino.append(item)
        setattr(ficha, campo, destino)
    return ficha, "; ".join(avisos)


def ler_ficha(bruto: str, anterior: Ficha) -> tuple[Ficha, str]:
    """Lê a ficha que o modelo devolveu e a soma à anterior. Devolve (ficha, aviso).

    Aceita JSON cercado de crases e de conversa. Se não achar JSON válido, mantém a
    ficha anterior e avisa; nunca levanta exceção por causa da resposta do modelo.
    """
    if not isinstance(bruto, str):
        return _copia(anterior), "a resposta do modelo não veio como texto; ficha anterior mantida"
    dados = None
    try:
        dados = json.loads(bruto)
    except (ValueError, TypeError, RecursionError):
        inicio, fim = bruto.find("{"), bruto.rfind("}")
        if inicio != -1 and fim > inicio:
            try:
                dados = json.loads(bruto[inicio:fim + 1])
            except (ValueError, RecursionError):
                dados = None
    if dados is None:
        return _copia(anterior), "a resposta do modelo não trazia um JSON válido; ficha anterior mantida"
    if not isinstance(dados, dict):
        return _copia(anterior), "a resposta do modelo não era um objeto JSON; ficha anterior mantida"
    return _mesclar(dados, anterior)


def cauda(texto: str, palavras: int = 200) -> str:
    """Últimas `palavras` palavras inteiras do texto, separadas por um espaço."""
    if palavras <= 0:
        return ""
    return " ".join(texto.split()[-palavras:])


def _ler_secoes(arquivo: Path) -> dict[str, str]:
    try:
        conteudo = arquivo.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as erro:
        motivo = getattr(erro, "strerror", None) or erro.__class__.__name__
        raise ValueError(f"Não consegui ler o arquivo de prompts '{arquivo}': {motivo}") from None
    secoes: dict[str, list[str]] = {}
    atual = None
    for linha in conteudo.splitlines():
        if linha.startswith(MARCADOR_PROMPT):
            atual = linha[len(MARCADOR_PROMPT):].strip()
            secoes[atual] = []
        elif atual is not None:
            secoes[atual].append(linha)
    return {nome: "\n".join(linhas).strip() for nome, linhas in secoes.items()}


def carregar_prompts(nomes=PROMPTS_DO_LIVRO, arquivo: Path | None = None) -> dict[str, str]:
    """Lê de uma vez as seções `## PROMPT: <nome>` pedidas. Uma que falte ou esteja vazia é ValueError,
    com o nome dela: quem escreve o livro chama isto antes da primeira chamada paga."""
    arquivo = Path(arquivo) if arquivo else ARQUIVO_PROMPTS
    secoes = _ler_secoes(arquivo)
    prompts = {}
    for nome in nomes:
        if not secoes.get(nome):
            raise ValueError(f"O arquivo de prompts '{arquivo}' não tem a seção "
                             f"'{MARCADOR_PROMPT} {nome}' (ou ela está vazia).")
        prompts[nome] = secoes[nome]
    return prompts


def carregar_prompt(nome: str, arquivo: Path | None = None) -> str:
    """Lê de referencias/prompts.md a seção `## PROMPT: <nome>`."""
    return carregar_prompts((nome,), arquivo)[nome]


def no_idioma(prompt: str, idioma: str) -> str:
    """O prompt com {idioma} trocado pelo nome do idioma do livro (troca literal, não str.format)."""
    return prompt.replace(MARCA_DO_IDIOMA, idioma_de(idioma).nome)


def _serializar(ficha: Ficha) -> str:
    return json.dumps(asdict(ficha), ensure_ascii=False, indent=2)


def montar_mensagens(livro: Livro, numero: int, resumo: str, ficha: Ficha, *,
                     prompt: str | None = None) -> list[dict]:
    """Monta o contexto para escrever o capítulo `numero` (projeto, 9.3), com as regras de entrega do
    prompt "capitulo" no fim, no idioma do livro."""
    capitulo = next((c for c in livro.capitulos if c.numero == numero), None)
    if capitulo is None:
        raise ValueError(f"O livro não tem o capítulo {numero}.")
    anterior = next((c for c in livro.capitulos if c.numero == numero - 1), None)
    sumario = "\n".join(f"{c.numero}. {c.titulo}" for c in livro.capitulos)
    partes = [
        f"BRIEFING DO LIVRO\n{livro.briefing}",
        f"SUMÁRIO DA OBRA\n{sumario}",
        f"RESUMO DO QUE JÁ FOI ESCRITO\n{resumo.strip() or '(ainda não há resumo)'}",
        f"FICHA DE CONTINUIDADE\n{_serializar(ficha)}",
    ]
    final_anterior = cauda(anterior.texto) if anterior else ""
    if final_anterior:
        partes.append(f"FINAL DO CAPÍTULO ANTERIOR\n{final_anterior}")
    partes.append(f"COMO ENTREGAR O CAPÍTULO\n{no_idioma(prompt or carregar_prompt('capitulo'), livro.idioma)}")
    return [
        {"papel": "sistema", "texto": "\n\n".join(partes)},
        {"papel": "usuario",
         "texto": f"Escreva o capítulo {capitulo.numero}, \"{capitulo.titulo}\".\n\n{capitulo.prompt}"},
    ]


def mensagens_de_resumo(resumo_atual: str, texto_novo: str, *, prompt: str | None = None,
                        idioma: str = "pt") -> list[dict]:
    """Mensagens que pedem ao modelo o novo resumo corrido, que substitui o atual."""
    return [
        {"papel": "sistema", "texto": no_idioma(prompt or carregar_prompt("resumo"), idioma)},
        {"papel": "usuario",
         "texto": f"RESUMO ATUAL\n{resumo_atual.strip() or '(vazio)'}\n\nCAPÍTULO NOVO\n{texto_novo}"},
    ]


def mensagens_de_ficha(ficha: Ficha, texto_novo: str, *, prompt: str | None = None,
                       idioma: str = "pt") -> list[dict]:
    """Mensagens que pedem ao modelo o que o capítulo novo acrescentou à ficha, em JSON."""
    return [
        {"papel": "sistema", "texto": no_idioma(prompt or carregar_prompt("ficha"), idioma)},
        {"papel": "usuario", "texto": f"FICHA ATUAL\n{_serializar(ficha)}\n\nCAPÍTULO NOVO\n{texto_novo}"},
    ]


@dataclass
class Memoria:
    """O que continuidade.json guarda: a ficha e o resumo cobrem os capítulos 1 a `ate_capitulo`.

    `ate_capitulo` é None num arquivo antigo, gravado antes de existir a marca. `problema` é None quando
    o arquivo existe e tem a forma certa; senão diz o que houve ("não existe" ou "está ilegível"), e a
    ficha e o resumo vêm vazios."""
    ficha: Ficha
    resumo: str
    ate_capitulo: int | None
    problema: str | None = None


def ler_memoria(pasta: Path) -> Memoria:
    """Lê continuidade.json. É o único lugar que confere a forma do arquivo."""
    try:
        texto = (Path(pasta) / ARQUIVO_CONTINUIDADE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return Memoria(Ficha(), "", None, "não existe")
    except (OSError, UnicodeDecodeError):
        return Memoria(Ficha(), "", None, "está ilegível")
    ilegivel = Memoria(Ficha(), "", None, "está ilegível")
    try:
        dados = json.loads(texto)
    except (ValueError, RecursionError):
        return ilegivel
    if not (isinstance(dados, dict) and isinstance(dados.get("ficha"), dict)
            and isinstance(dados.get("resumo"), str)):
        return ilegivel
    ate = dados.get("ate_capitulo")
    if "ate_capitulo" in dados and not (type(ate) is int and ate >= 0):
        return ilegivel
    ficha, _ = _mesclar(dados["ficha"], Ficha())
    return Memoria(ficha, dados["resumo"], ate)


def ler_continuidade(pasta: Path) -> tuple[Ficha, str]:
    """Lê ficha e resumo da pasta do livro. Ausente ou corrompido: ficha vazia, resumo vazio."""
    memoria = ler_memoria(pasta)
    return memoria.ficha, memoria.resumo


def salvar_continuidade(pasta: Path, ficha: Ficha, resumo: str, *, ate_capitulo: int | None = None) -> None:
    """Grava ficha, resumo e a marca (até que capítulo eles cobrem) em continuidade.json, de uma vez."""
    dados = {"ficha": asdict(ficha), "resumo": resumo}
    if ate_capitulo is not None:
        dados["ate_capitulo"] = ate_capitulo
    gravar_atomico(Path(pasta) / ARQUIVO_CONTINUIDADE, json.dumps(dados, ensure_ascii=False, indent=2))
