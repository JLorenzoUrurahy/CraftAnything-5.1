"""Imprime o HTML do livro em PDF de texto verdadeiro, pelo Chromium (via Playwright e Node)."""
import re
import subprocess
import tempfile
from pathlib import Path

PASTA = Path(__file__).resolve().parent
SCRIPT_NODE = PASTA / "imprimir.js"
LIMITE_SEGUNDOS = 120

# Medianiz (miolo) que a Amazon KDP exige, por faixa de páginas: (até N páginas, milímetros).
MEDIANIZ_KDP_MM = [(150, 9.5), (300, 12.7), (500, 15.9), (700, 19.1), (828, 22.3)]
MAXIMO_PAGINAS_KDP = 828
# Formatos de impressão KDP e a margem interna que o livro realmente tem neles.
MARGEM_INTERNA_MM = {"6x9": 12.7, "a5": 12.7}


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
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "livro.html"
        arquivo.write_text(html, encoding="utf-8")
        resultado = _rodar_node(arquivo, destino)
    if resultado.returncode != 0:
        raise FalhaNaImpressao(f"o Node saiu com código {resultado.returncode}: {resultado.stderr}")
    if not destino.exists() or destino.stat().st_size == 0:
        raise FalhaNaImpressao("o Node terminou sem erro, mas o PDF não foi gerado ou está vazio")


def contar_paginas(pdf: Path) -> int:
    """Lê o maior /Count entre os nós /Type /Pages: o nó raiz da árvore soma todas as páginas."""
    bruto = Path(pdf).read_bytes()
    if not bruto.startswith(b"%PDF-"):
        raise FalhaNaImpressao(f"{pdf} não é um PDF")
    contagens = [
        int(m.group(1))
        for objeto in re.findall(rb"<<.*?>>", bruto, re.S) if re.search(rb"/Type\s*/Pages\b", objeto)
        for m in re.finditer(rb"/Count\s+(\d+)", objeto)
    ]
    if not contagens:
        raise FalhaNaImpressao(f"não achei a árvore de páginas em {pdf}")
    return max(contagens)


def _mm(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",") + "mm"


def aviso_de_medianiz(formato: str, paginas: int) -> str:
    """Frase de aviso se a medianiz do livro não atende à KDP; vazio quando não há o que avisar."""
    if formato not in MARGEM_INTERNA_MM:
        return ""
    if paginas > MAXIMO_PAGINAS_KDP:
        return (f"O livro tem {paginas} páginas e a Amazon KDP não imprime brochura com mais de "
                f"{MAXIMO_PAGINAS_KDP} páginas.")
    exigida = next(mm for limite, mm in MEDIANIZ_KDP_MM if paginas <= limite)
    tem = MARGEM_INTERNA_MM[formato]
    if exigida <= tem:
        return ""
    return (f"O livro tem {paginas} páginas: a margem interna é de {_mm(tem)}, mas a Amazon KDP "
            f"exige medianiz de {_mm(exigida)} para esse tamanho.")
