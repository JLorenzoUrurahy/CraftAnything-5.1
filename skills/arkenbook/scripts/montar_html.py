"""Monta o HTML do livro: um arquivo só, com o CSS embutido, pronto para abrir no navegador e imprimir.

O texto dos capítulos é dado, nunca marcação: escapa-se tudo com html.escape ANTES de converter o
markdown mínimo que o próprio motor produz. Só biblioteca padrão; nenhuma rede, nenhuma fonte baixada."""
import html
import json
import re
from pathlib import Path

from livro import Livro

# (largura, altura) em milímetros, como vão direto para o size de @page.
FORMATOS: dict[str, tuple[str, str]] = {
    "celular": ("90mm", "160mm"),
    "a4": ("210mm", "297mm"),
    "a5": ("148mm", "210mm"),
    "6x9": ("152.4mm", "228.6mm"),
}

VARIAVEIS = ["--fonte-titulo", "--fonte-corpo", "--cor-fundo", "--cor-texto",
             "--cor-destaque", "--cor-apoio", "--escala", "--densidade"]

# Margens como fração da página: a interna (lombada) é menor que a externa.
MARGEM_INTERNA, MARGEM_EXTERNA = 0.11, 0.15
MARGEM_SUPERIOR, MARGEM_INFERIOR = 0.10, 0.11
# Largura média de um caractere de texto corrido, em em, nas fontes serifadas da pilha.
LARGURA_MEDIA_CARACTERE = 0.48

# Piso do corpo, em mm (10pt). A medida de 60 a 75 caracteres (15.1) vale para a4, a5 e 6x9. No celular
# (90mm de largura) ela exigiria um corpo de cerca de 6pt, ilegível; ali a leitura vence, o corpo é
# sustentado no piso e a linha fica mais curta (cerca de 45 a 55 caracteres).
CORPO_MINIMO_MM = 10 * 25.4 / 72

ROTULOS = {"pt": ("Sumário", "Capítulo"), "en": ("Contents", "Chapter"), "es": ("Índice", "Capítulo")}


def _mm(valor: str) -> float:
    return float(valor.removesuffix("mm"))


def _num(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


def _carregar_variacao(pasta: Path, variacao: str) -> dict[str, str]:
    dados = json.loads((pasta / "variacoes.json").read_text(encoding="utf-8"))
    if variacao not in dados:
        raise ValueError(f"Variação '{variacao}' não existe. Disponíveis: {', '.join(sorted(dados))}.")
    valores = dados[variacao]
    faltam = [v for v in VARIAVEIS if v not in valores]
    if faltam:
        raise ValueError(f"A variação '{variacao}' não define: {', '.join(faltam)}.")
    for nome in VARIAVEIS:
        if re.search(r"[<>{}]|url\(|@import", str(valores[nome])):
            raise ValueError(f"Valor inválido em {nome} da variação '{variacao}'.")
    return {nome: str(valores[nome]) for nome in VARIAVEIS}


def corpo_mm(formato: str, densidade: float) -> float:
    """Corpo do texto em mm: guiado pela medida, mas nunca abaixo do piso de 10pt."""
    w = _mm(FORMATOS[formato][0])
    util = w * (1 - MARGEM_INTERNA - MARGEM_EXTERNA)
    return max(util / (densidade * LARGURA_MEDIA_CARACTERE), CORPO_MINIMO_MM)


def _css_formato(formato: str, valores: dict[str, str]) -> str:
    """Bloco com tudo que depende do formato: size, margens, corpo e escala, calculados aqui
    para não depender de calc() na hora de imprimir."""
    largura, altura = FORMATOS[formato]
    w, h = _mm(largura), _mm(altura)
    interna, externa = w * MARGEM_INTERNA, w * MARGEM_EXTERNA
    corpo = corpo_mm(formato, float(valores["--densidade"]))
    escala = float(valores["--escala"])
    tamanhos = "".join(f"  --t{n}: {_num(escala ** n)}em;\n" for n in range(1, 5))
    return (
        f":root {{\n  --corpo: {_num(corpo)}mm;\n{tamanhos}}}\n"
        f"@page {{ size: {largura} {altura}; "
        f"margin-top: {_num(h * MARGEM_SUPERIOR)}mm; margin-bottom: {_num(h * MARGEM_INFERIOR)}mm; }}\n"
        f"@page :left {{ margin-left: {_num(externa)}mm; margin-right: {_num(interna)}mm; }}\n"
        f"@page :right {{ margin-left: {_num(interna)}mm; margin-right: {_num(externa)}mm; }}\n"
    )


def _inline(texto: str) -> str:
    """Negrito e itálico sobre texto JÁ escapado."""
    texto = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", texto)
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", texto)


def _markdown(texto: str) -> str:
    """Markdown mínimo do motor: ## vira h2, linha em branco separa parágrafos. Escapa primeiro."""
    seguro = html.escape(texto.strip(), quote=True)
    blocos = [b.strip() for b in re.split(r"\n\s*\n", seguro) if b.strip()]
    saida = []
    for bloco in blocos:
        if bloco.startswith("## "):
            saida.append(f"<h2>{_inline(bloco[3:].strip())}</h2>")
        else:
            saida.append(f"<p>{_inline(' '.join(bloco.split()))}</p>")
    return "\n".join(saida)


def montar(livro: Livro, estilo: str, variacao: str, pasta_estilos: Path) -> str:
    if livro.formato not in FORMATOS:
        raise ValueError(f"Formato '{livro.formato}' não existe. Válidos: {', '.join(FORMATOS)}.")
    if not re.fullmatch(r"[a-z0-9-]+", estilo) or not (pasta_estilos / estilo).is_dir():
        raise ValueError(f"Estilo '{estilo}' não existe em {pasta_estilos}.")
    pasta = pasta_estilos / estilo
    valores = _carregar_variacao(pasta, variacao)

    variaveis = "".join(f"  {nome}: {valores[nome]};\n" for nome in VARIAVEIS)
    css = "\n".join([
        (pasta_estilos / "base.css").read_text(encoding="utf-8"),
        f":root {{\n{variaveis}}}\n",
        _css_formato(livro.formato, valores),
        (pasta / "familia.css").read_text(encoding="utf-8"),
    ])

    sumario_rotulo, capitulo_rotulo = ROTULOS.get(livro.idioma[:2], ROTULOS["pt"])
    prontos = [c for c in livro.capitulos if c.estado == "pronto"]
    itens = "\n".join(f"<li>{html.escape(c.titulo)}</li>" for c in prontos)
    capitulos = "\n".join(
        f'<section class="capitulo" id="cap-{c.numero}">\n'
        f'<header><span class="rotulo">{capitulo_rotulo} {c.numero}</span>'
        f'<h1>{html.escape(c.titulo)}</h1><div class="filete"></div></header>\n'
        f"{_markdown(c.texto)}\n</section>"
        for c in prontos
    )
    titulo, autor = html.escape(livro.titulo), html.escape(livro.autor)
    return (
        "<!DOCTYPE html>\n"
        f'<html lang="{html.escape(livro.idioma, quote=True)}">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{titulo}</title>\n<style>\n{css}</style>\n</head>\n<body>\n"
        f'<section class="capa"><h1>{titulo}</h1><div class="filete"></div>'
        f'<p class="autor">{autor}</p></section>\n'
        f'<nav class="sumario"><h2>{sumario_rotulo}</h2>\n<ol>\n{itens}\n</ol></nav>\n'
        f"{capitulos}\n</body>\n</html>\n"
    )
