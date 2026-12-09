#!/usr/bin/env python3
"""Modelo do livro em disco.

O livro vive em uma pasta legível e versionável em git:
  livro.json            metadados e lista de capítulos (sem o texto)
  capitulos/NN-slug.md  o texto de cada capítulo

Só biblioteca padrão.
"""
import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

ESTADOS = {"pendente", "escrevendo", "pronto", "erro"}


@dataclass
class Capitulo:
    numero: int
    titulo: str
    prompt: str
    estado: str
    texto: str = ""
    erro: str = ""


@dataclass
class Livro:
    titulo: str
    autor: str
    idioma: str
    estilo: str
    formato: str
    briefing: str
    capitulos: list[Capitulo] = field(default_factory=list)


def _slug(titulo: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")


def caminho_capitulo(capitulo: Capitulo, pasta: Path) -> Path:
    return Path(pasta) / "capitulos" / f"{capitulo.numero:02d}-{_slug(capitulo.titulo)}.md"


def salvar(livro: Livro, pasta: Path) -> None:
    pasta = Path(pasta)
    (pasta / "capitulos").mkdir(parents=True, exist_ok=True)
    for capitulo in livro.capitulos:
        if not capitulo.texto:
            continue
        caminho_capitulo(capitulo, pasta).write_text(capitulo.texto, encoding="utf-8")
    # o json por último: um capítulo marcado pronto nunca fica sem o seu texto em disco
    dados = asdict(livro)
    for capitulo in dados["capitulos"]:
        del capitulo["texto"]
    (pasta / "livro.json").write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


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
