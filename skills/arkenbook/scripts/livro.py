#!/usr/bin/env python3
"""Modelo do livro em disco.

O livro vive em uma pasta legível e versionável em git:
  livro.json            metadados e lista de capítulos (sem o texto)
  capitulos/NN-slug.md  o texto de cada capítulo

Só biblioteca padrão.
"""
import json
import os
import re
import tempfile
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Idioma:
    nome: str       # como o idioma é nomeado nos pedidos ao modelo
    sumario: str    # rótulo do sumário no livro impresso
    capitulo: str   # rótulo "Capítulo N" na abertura de cada capítulo


# A única lista de idiomas do motor: a linha de comando, os pedidos ao modelo e o livro impresso leem daqui.
IDIOMAS = {
    "pt": Idioma("português", "Sumário", "Capítulo"),
    "en": Idioma("inglês (English)", "Contents", "Chapter"),
    "es": Idioma("espanhol (español)", "Índice", "Capítulo"),
}


def idioma_de(codigo: str) -> Idioma:
    """O idioma do código dado; um código desconhecido cai no português."""
    return IDIOMAS.get(codigo[:2], IDIOMAS["pt"])


@dataclass
class Capitulo:
    numero: int
    titulo: str
    prompt: str
    estado: str
    texto: str = ""
    erro: str = ""
    cortado: bool = False   # o modelo parou no limite de tokens: o texto pode ter ficado sem o fim


@dataclass
class Livro:
    titulo: str
    autor: str
    idioma: str
    estilo: str
    formato: str
    briefing: str
    capitulos: list[Capitulo] = field(default_factory=list)


def uma_linha(texto: str) -> str:
    """O texto numa linha só, sem caracteres de controle nem de formatação (ESC, inversão de direção)."""
    limpo = " ".join(str(texto).split())
    return "".join(c for c in limpo if unicodedata.category(c) not in ("Cc", "Cf"))


def _slug(titulo: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")


def caminho_capitulo(capitulo: Capitulo, pasta: Path) -> Path:
    return Path(pasta) / "capitulos" / f"{capitulo.numero:02d}-{_slug(capitulo.titulo)}.md"


def gravar_atomico(caminho: Path, texto: str) -> None:
    """Grava `texto` em `caminho` de uma vez: ou o arquivo novo inteiro, ou o anterior intacto.

    Codifica em UTF-8 antes de abrir qualquer arquivo (um texto que não codifica não toca no disco),
    grava num temporário na mesma pasta e só então o põe no lugar com os.replace. Em qualquer falha o
    temporário é apagado e o destino fica como estava."""
    caminho = Path(caminho)
    dados = texto.encode("utf-8")
    caminho.parent.mkdir(parents=True, exist_ok=True)
    descritor, temporario = tempfile.mkstemp(dir=caminho.parent, prefix=f".{caminho.name}.", suffix=".tmp")
    try:
        with os.fdopen(descritor, "wb") as arquivo:
            arquivo.write(dados)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.replace(temporario, caminho)
    except BaseException:
        try:
            os.unlink(temporario)
        except OSError:
            pass
        raise


def salvar_capitulo(capitulo: Capitulo, pasta: Path) -> None:
    """Grava o texto de um capítulo no seu .md."""
    gravar_atomico(caminho_capitulo(capitulo, Path(pasta)), capitulo.texto)


def salvar(livro: Livro, pasta: Path, *, textos: bool = True) -> None:
    """Grava livro.json e, com `textos`, o .md de cada capítulo que tem texto.

    Quem só mudou o estado de um capítulo passa textos=False e não regrava o texto de ninguém (um
    capítulo editado à mão enquanto o livro é escrito continua como o autor deixou)."""
    pasta = Path(pasta)
    (pasta / "capitulos").mkdir(parents=True, exist_ok=True)
    if textos:
        for capitulo in livro.capitulos:
            if capitulo.texto:
                salvar_capitulo(capitulo, pasta)
    # o json por último: um capítulo marcado pronto nunca fica sem o seu texto em disco
    dados = asdict(livro)
    for capitulo in dados["capitulos"]:
        del capitulo["texto"]
        if not capitulo["cortado"]:
            del capitulo["cortado"]   # campo opcional: ausente quer dizer que não foi cortado
    gravar_atomico(pasta / "livro.json", json.dumps(dados, ensure_ascii=False, indent=2) + "\n")


def carregar(pasta: Path) -> Livro:
    pasta = Path(pasta)
    dados = json.loads((pasta / "livro.json").read_text(encoding="utf-8"))
    capitulos = []
    for item in dados.pop("capitulos"):
        capitulo = Capitulo(**item)
        arquivo = caminho_capitulo(capitulo, pasta)
        if arquivo.exists():
            capitulo.texto = arquivo.read_text(encoding="utf-8")
        capitulos.append(capitulo)
    return Livro(**dados, capitulos=capitulos)
