"""Imprime o HTML do livro em PDF de texto verdadeiro, pelo Chromium (via Playwright e Node)."""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from montar_html import geometria_mm

PASTA = Path(__file__).resolve().parent
SCRIPT_NODE = PASTA / "imprimir.js"
LIMITE_SEGUNDOS = 120

# Medianiz (miolo) que a Amazon KDP exige, por faixa de páginas: (até N páginas, milímetros).
MEDIANIZ_KDP_MM = [(150, 9.5), (300, 12.7), (500, 15.9), (700, 19.1), (828, 22.3)]
MAXIMO_PAGINAS_KDP = MEDIANIZ_KDP_MM[-1][0]
# Formatos de impressão KDP, os únicos a que o aviso se aplica.
FORMATOS_KDP = {"6x9", "a5"}


class FalhaNaImpressao(Exception):
    pass


def _rodar_node(html: Path, pdf: Path) -> subprocess.CompletedProcess:
    """Único ponto em que um subprocesso é iniciado."""
    try:
        return subprocess.run(
            ["node", str(SCRIPT_NODE), str(html), str(pdf)],
            capture_output=True, text=True, check=False, timeout=LIMITE_SEGUNDOS,
        )
    except FileNotFoundError as erro:
        raise FalhaNaImpressao(f"não encontrei o 'node' nesta máquina: {erro}") from erro
    except subprocess.TimeoutExpired as erro:
        raise FalhaNaImpressao(f"a impressão passou de {LIMITE_SEGUNDOS} segundos e foi interrompida") from erro


def imprimir_pdf(html: str, destino: Path) -> None:
    """Imprime numa pasta temporária e só move para `destino` se deu certo: em qualquer falha o
    destino fica exatamente como estava."""
    destino = Path(destino)
    with tempfile.TemporaryDirectory() as pasta:
        arquivo, saida = Path(pasta) / "livro.html", Path(pasta) / "livro.pdf"
        arquivo.write_text(html, encoding="utf-8")
        resultado = _rodar_node(arquivo, saida)
        if resultado.returncode != 0:
            raise FalhaNaImpressao(f"o Node saiu com código {resultado.returncode}: {resultado.stderr}")
        if not saida.exists() or saida.stat().st_size == 0:
            raise FalhaNaImpressao("o Node terminou sem erro, mas o PDF não foi gerado ou está vazio")
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(saida), str(destino))


def _objeto(bruto: bytes, numero: int) -> bytes:
    achado = re.search(rb"(?:^|[\r\n])%d 0 obj\b(.*?)endobj" % numero, bruto, re.S)
    if not achado:
        raise FalhaNaImpressao(f"não achei o objeto {numero} do PDF em texto legível")
    return achado.group(1)


def _valor_no_nivel_1(corpo: bytes, padrao: bytes):
    """Primeiro valor de `padrao` (um grupo) que está no dicionário de fora, não em dicionário aninhado."""
    nivel = 0
    for m in re.finditer(rb"<<|>>|" + padrao, corpo):
        if m.group(0) == b"<<":
            nivel += 1
        elif m.group(0) == b">>":
            nivel -= 1
        elif nivel == 1:
            return m.group(1)
    return None


def contar_paginas(pdf: Path) -> int:
    """Número de páginas: o /Count do nó raiz da árvore de páginas, alcançado por /Root do trailer e
    /Pages do catálogo. Se qualquer passo não estiver em texto legível, levanta em vez de chutar."""
    bruto = Path(pdf).read_bytes()
    if not bruto.startswith(b"%PDF-"):
        raise FalhaNaImpressao(f"{pdf} não é um PDF")
    raizes = re.findall(rb"/Root\s+(\d+)\s+0\s+R", bruto)
    if not raizes:
        raise FalhaNaImpressao(f"não achei /Root no trailer de {pdf}")
    catalogo = _objeto(bruto, int(raizes[-1]))
    paginas = _valor_no_nivel_1(catalogo, rb"/Pages\s+(\d+)\s+0\s+R")
    if paginas is None:
        raise FalhaNaImpressao(f"o catálogo de {pdf} não aponta para a árvore de páginas")
    no = _objeto(bruto, int(paginas))
    total = _valor_no_nivel_1(no, rb"/Count\s+(\d+)")
    if total is None:
        raise FalhaNaImpressao(f"não achei /Count na raiz da árvore de páginas de {pdf}")
    return int(total)


def _mm(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",") + "mm"


def aviso_de_medianiz(formato: str, paginas: int, nivel: str = "medio") -> str:
    """Frase de aviso se a medianiz do livro não atende à KDP; vazio quando não há o que avisar."""
    if formato not in FORMATOS_KDP:
        return ""
    if paginas > MAXIMO_PAGINAS_KDP:
        return (f"O livro tem {paginas} páginas e a Amazon KDP não imprime brochura com mais de "
                f"{MAXIMO_PAGINAS_KDP} páginas.")
    exigida = next(mm for limite, mm in MEDIANIZ_KDP_MM if paginas <= limite)
    tem = geometria_mm(formato, nivel)[1]
    if exigida <= tem + 1e-9:
        return ""
    return (f"O livro tem {paginas} páginas: a margem interna é de {_mm(tem)}, mas a Amazon KDP "
            f"exige medianiz de {_mm(exigida)} para esse tamanho.")
