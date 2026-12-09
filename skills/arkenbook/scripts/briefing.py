#!/usr/bin/env python3
"""Parser do briefing: separa o texto global dos capítulos marcados.

O usuário escreve o briefing como texto corrido e separa os capítulos com um marcador
sozinho numa linha. Só biblioteca padrão.
"""
import re

# Linha inteira que é marcador de capítulo: #CAP<n>, #CAP <n>, #CAPITULO <n>, #CAPÍTULO <n>,
# #CHAPTER <n>, ## e ---, sem distinção de maiúsculas. O número é lido e descartado;
# o resto da linha é o título.
MARCADOR = re.compile(
    r"^(?:#(?:CAP(?:[IÍ]TULO)?|CHAPTER)[ \t]*\d+\b|##(?!#)|---(?!-))[ \t]*(.*)$",
    re.MULTILINE | re.IGNORECASE,
)


def separar(texto: str) -> tuple[str, list[tuple[str, str]]]:
    """Devolve (briefing_global, [(titulo, prompt), ...]).

    O texto antes do primeiro marcador é o briefing global. Cada capítulo vai do próprio
    marcador até o próximo. Sem título na linha do marcador, o título vira "Capítulo <n>",
    com <n> a posição do capítulo na ordem do texto.
    """
    marcadores = list(MARCADOR.finditer(texto))
    if not marcadores:
        return texto.strip(), []
    briefing = texto[:marcadores[0].start()].strip()
    capitulos = []
    for posicao, marcador in enumerate(marcadores, start=1):
        if posicao < len(marcadores):
            fim = marcadores[posicao].start()
        else:
            fim = len(texto)
        titulo = marcador.group(1).strip() or f"Capítulo {posicao}"
        capitulos.append((titulo, texto[marcador.end():fim].strip()))
    return briefing, capitulos
