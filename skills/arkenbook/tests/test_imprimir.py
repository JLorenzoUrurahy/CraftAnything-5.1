import http.server
import struct
import subprocess
import threading
import zlib

import pytest

import imprimir
from imprimir import FalhaNaImpressao, aviso_de_medianiz, contar_paginas, imprimir_pdf

CSS_PAGINA = "<style>@page{size:152.4mm 228.6mm} .q{break-after:page}</style>"


@pytest.mark.pdf
def test_pdf_sai_com_texto_de_verdade_e_nao_imagem(tmp_path):
    destino = tmp_path / "livro.pdf"
    imprimir_pdf("<style>@page{size:152.4mm 228.6mm}</style><h1>Capítulo um</h1><p>corpo</p>", destino)
    bruto = destino.read_bytes()
    assert bruto.startswith(b"%PDF-") and b"/Font" in bruto


def test_node_falhando_vira_FalhaNaImpressao(tmp_path, monkeypatch):
    monkeypatch.setattr(imprimir, "_rodar_node",
                        lambda *a: subprocess.CompletedProcess(a, 1, "", "chromium nao encontrado"))
    with pytest.raises(FalhaNaImpressao) as e:
        imprimir_pdf("<h1>x</h1>", tmp_path / "x.pdf")
    assert "chromium nao encontrado" in str(e.value)


def test_node_ausente_ou_lento_vira_FalhaNaImpressao(tmp_path, monkeypatch):
    def sem_node(*a, **k):
        raise FileNotFoundError("node")
    monkeypatch.setattr(subprocess, "run", sem_node)
    with pytest.raises(FalhaNaImpressao, match="node"):
        imprimir_pdf("<h1>x</h1>", tmp_path / "x.pdf")

    def lento(*a, **k):
        raise subprocess.TimeoutExpired("node", 120)
    monkeypatch.setattr(subprocess, "run", lento)
    with pytest.raises(FalhaNaImpressao, match="120"):
        imprimir_pdf("<h1>x</h1>", tmp_path / "x.pdf")


def test_saida_zero_sem_pdf_vira_FalhaNaImpressao(tmp_path, monkeypatch):
    monkeypatch.setattr(imprimir, "_rodar_node",
                        lambda *a: subprocess.CompletedProcess(a, 0, "", ""))
    with pytest.raises(FalhaNaImpressao):
        imprimir_pdf("<h1>x</h1>", tmp_path / "x.pdf")


@pytest.mark.pdf
def test_cria_a_pasta_do_destino(tmp_path):
    destino = tmp_path / "a" / "b" / "livro.pdf"
    imprimir_pdf("<p>oi</p>", destino)
    assert destino.stat().st_size > 0


@pytest.mark.pdf
def test_rede_fechada_e_scripts_desligados(tmp_path):
    html = (CSS_PAGINA + "<title>TITULO_ORIGINAL</title><p>texto visivel</p>"
            '<img src="http://127.0.0.1:9/x.png">'
            "<script>document.body.insertAdjacentHTML('beforeend','<p>MARCADOR_EXECUTADO</p>');"
            "document.title='TITULO_MUDADO';</script>")
    destino = tmp_path / "x.pdf"
    imprimir_pdf(html, destino)
    bruto = destino.read_bytes()
    assert bruto.startswith(b"%PDF-")
    # O titulo vai em ASCII puro no dicionario /Info; o texto do corpo vai em fontes subconjunto,
    # entao so o titulo e verificavel nos bytes crus.
    assert b"/Title (TITULO_ORIGINAL)" in bruto
    assert b"TITULO_MUDADO" not in bruto


@pytest.mark.pdf
@pytest.mark.parametrize("n", [1, 3, 7, 9, 70, 320])
def test_contar_paginas_confere_com_quebras_forcadas(tmp_path, n):
    # a partir de 9 páginas o Chromium escreve a árvore de páginas aninhada (nós de 8 folhas)
    html = CSS_PAGINA + "".join(f'<div class="q">pagina {i}</div>' for i in range(n))
    destino = tmp_path / "x.pdf"
    imprimir_pdf(html, destino)
    assert contar_paginas(destino) == n


def test_contar_paginas_rejeita_arquivo_que_nao_e_pdf(tmp_path):
    ruim = tmp_path / "x.pdf"
    ruim.write_bytes(b"nao sou pdf")
    with pytest.raises(FalhaNaImpressao):
        contar_paginas(ruim)


@pytest.mark.parametrize("formato", ["a4", "celular"])
def test_sem_aviso_para_formatos_que_nao_sao_kdp(formato):
    assert aviso_de_medianiz(formato, 800) == ""


@pytest.mark.parametrize("formato", ["6x9", "a5"])
def test_sem_aviso_ate_300_paginas(formato):
    assert aviso_de_medianiz(formato, 300) == ""


def test_aviso_acima_de_300_paginas_nomeia_contagem_margem_e_exigencia():
    aviso = aviso_de_medianiz("6x9", 301)
    assert "301" in aviso and "12,7" in aviso and "15,9" in aviso
    assert "19,1" in aviso_de_medianiz("a5", 501)
    assert "22,3" in aviso_de_medianiz("6x9", 701)


def test_aviso_acima_de_828_paginas_diz_que_a_kdp_nao_imprime():
    aviso = aviso_de_medianiz("6x9", 829)
    assert "829" in aviso and "828" in aviso


@pytest.mark.pdf
def test_nenhuma_requisicao_sai_nem_para_img_nem_para_css(tmp_path):
    acessos = []

    class Contador(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            acessos.append(self.path)
            self.send_response(404)
            self.end_headers()

        def log_message(self, *args):
            pass

    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Contador)
    fio = threading.Thread(target=servidor.serve_forever, daemon=True)
    fio.start()
    try:
        base = f"http://127.0.0.1:{servidor.server_address[1]}"
        html = (CSS_PAGINA + f'<div style="background: url({base}/fundo.png)">texto</div>'
                f'<img src="{base}/img.png">')
        destino = tmp_path / "x.pdf"
        imprimir_pdf(html, destino)
        assert destino.read_bytes().startswith(b"%PDF-")
        assert acessos == [], f"o ouvinte local recebeu {len(acessos)} requisicao(oes): {acessos}"
    finally:
        servidor.shutdown()
        servidor.server_close()
        fio.join(timeout=5)


def _pdf_a_mao(raiz_pages: bytes) -> bytes:
    return (b"%PDF-1.4\n1 0 obj\n<</Type /Catalog\n/Pages 2 0 R>>\nendobj\n"
            b"2 0 obj\n" + raiz_pages + b"\nendobj\n"
            b"trailer\n<</Size 3\n/Root 1 0 R>>\n%%EOF\n")


def test_contar_paginas_le_a_raiz_mesmo_com_dicionario_aninhado_no_no_de_paginas(tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(_pdf_a_mao(b"<</Type /Pages\n/Resources <</Font <</F1 9 0 R>>>>\n/Count 412\n/Kids [3 0 R]>>"))
    assert contar_paginas(pdf) == 412


def test_contar_paginas_ignora_count_de_no_filho_maior_que_o_da_raiz(tmp_path):
    pdf = tmp_path / "a.pdf"
    corpo = (b"<</Type /Pages\n/Count 5\n/Kids [3 0 R]>>\nendobj\n"
             b"3 0 obj\n<</Type /Pages\n/Count 99\n/Parent 2 0 R>>")
    pdf.write_bytes(_pdf_a_mao(corpo))
    assert contar_paginas(pdf) == 5


def test_contar_paginas_sem_raiz_legivel_levanta_em_vez_de_chutar(tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4\n1 0 obj\n<</Type /Pages\n/Count 7>>\nendobj\n%%EOF\n")
    with pytest.raises(FalhaNaImpressao):
        contar_paginas(pdf)


def test_aviso_usa_a_margem_interna_real_do_nivel():
    assert aviso_de_medianiz("a5", 400, "pequeno") == ""
    aviso = aviso_de_medianiz("6x9", 400, "pequeno")
    assert "15,7mm" in aviso and "15,9mm" in aviso
    medio = aviso_de_medianiz("6x9", 400, "medio")
    assert "12,7mm" in medio and "15,9mm" in medio
    assert aviso_de_medianiz("6x9", 400) == medio


def test_maximo_de_paginas_vem_da_tabela():
    assert imprimir.MAXIMO_PAGINAS_KDP == imprimir.MEDIANIZ_KDP_MM[-1][0]
    assert not hasattr(imprimir, "MARGEM_INTERNA_MM")


def _png(largura: int, altura: int) -> bytes:
    def bloco(tipo, dados):
        return (struct.pack(">I", len(dados)) + tipo + dados
                + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF))
    linhas = b"".join(b"\x00" + b"\xc8\x20\x20" * largura for _ in range(altura))
    return (b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0))
            + bloco(b"IDAT", zlib.compress(linhas)) + bloco(b"IEND", b""))


@pytest.mark.pdf
def test_arquivo_local_alheio_nao_entra_no_pdf(tmp_path):
    # O Chromium desenha um ícone de imagem quebrada (14x16) quando o <img> é cancelado; a imagem
    # alheia tem 37x23, então é a largura 37 que denuncia a entrada do arquivo no PDF.
    alheio = tmp_path / "alheio.png"
    alheio.write_bytes(_png(37, 23))
    texto = tmp_path / "segredo.txt"
    texto.write_text("SEGREDO_LOCAL", encoding="utf-8")
    html = (CSS_PAGINA + f'<img src="{alheio.as_uri()}"><iframe src="{texto.as_uri()}"></iframe><p>ok</p>')
    destino = tmp_path / "x.pdf"
    imprimir_pdf(html, destino)
    bruto = destino.read_bytes()
    assert bruto.startswith(b"%PDF-")
    assert b"/Width 37" not in bruto


def test_falha_nao_toca_no_pdf_antigo_nem_cria_parcial(tmp_path, monkeypatch):
    destino = tmp_path / "livro.pdf"
    destino.write_bytes(b"%PDF-antigo")
    monkeypatch.setattr(imprimir, "_rodar_node",
                        lambda html, pdf: subprocess.CompletedProcess([], 0, "", ""))
    with pytest.raises(FalhaNaImpressao):
        imprimir_pdf("<p>x</p>", destino)
    assert destino.read_bytes() == b"%PDF-antigo"

    def parcial(html, pdf):
        pdf.write_bytes(b"%PDF-meio")
        return subprocess.CompletedProcess([], 1, "", "caiu")
    novo = tmp_path / "novo.pdf"
    monkeypatch.setattr(imprimir, "_rodar_node", parcial)
    with pytest.raises(FalhaNaImpressao):
        imprimir_pdf("<p>x</p>", novo)
    assert not novo.exists()


# --- D1: o Playwright é achado, ou a mensagem diz o que rodar ------------------------------------

class _Gravador:
    """Faz o papel de subprocess.run: guarda cada chamada e responde conforme o comando."""

    def __init__(self, npm=("/raiz/global\n", 0), node=(0, ""), npm_erro=None):
        self.chamadas = []
        self.npm, self.node, self.npm_erro = npm, node, npm_erro

    def __call__(self, comando, **kwargs):
        self.chamadas.append((comando, kwargs))
        if comando[:3] == ["npm", "root", "-g"] or comando[1:3] == ["root", "-g"]:
            if self.npm_erro:
                raise self.npm_erro
            return subprocess.CompletedProcess(comando, self.npm[1], self.npm[0], "")
        return subprocess.CompletedProcess(comando, self.node[0], "", self.node[1])

    def do_node(self):
        return [k for c, k in self.chamadas if "imprimir.js" in " ".join(c)]

    def do_npm(self):
        return [c for c, _ in self.chamadas if "root" in c]


@pytest.fixture
def gravador(monkeypatch):
    imprimir._raiz_global_do_npm.cache_clear()
    yield
    imprimir._raiz_global_do_npm.cache_clear()


def _rodar(monkeypatch, tmp_path, gravador_):
    monkeypatch.setattr(imprimir.subprocess, "run", gravador_)
    monkeypatch.setattr(imprimir.shutil, "which", lambda nome: nome)
    return imprimir._rodar_node(tmp_path / "x.html", tmp_path / "x.pdf")


def test_node_recebe_a_raiz_global_do_npm_depois_do_node_path_e_sem_chaves(tmp_path, monkeypatch, gravador):
    monkeypatch.setenv("NODE_PATH", "/ja/existia")
    monkeypatch.setenv("ARKENBOOK_CHAVE_OPENAI", "segredo")
    monkeypatch.setenv("ARKENBOOK_CHAVE_GOOGLE", "outro")
    falso = _Gravador()
    _rodar(monkeypatch, tmp_path, falso)
    ambiente = falso.do_node()[0]["env"]
    assert ambiente["NODE_PATH"].split(":") == ["/ja/existia", "/raiz/global"]
    assert not any(k.startswith("ARKENBOOK_CHAVE_") for k in ambiente)
    assert all(not k.startswith("ARKENBOOK_CHAVE_") for k in falso.chamadas[0][1]["env"])


def test_raiz_global_e_perguntada_uma_vez_so(tmp_path, monkeypatch, gravador):
    falso = _Gravador()
    _rodar(monkeypatch, tmp_path, falso)
    _rodar(monkeypatch, tmp_path, falso)
    assert len(falso.do_npm()) == 1 and len(falso.do_node()) == 2
    npm = next(k for c, k in falso.chamadas if "root" in c)
    assert npm["timeout"] <= 30


@pytest.mark.parametrize("problema", [FileNotFoundError("npm"), subprocess.TimeoutExpired("npm", 15)])
def test_npm_ausente_ou_lento_nao_impede_a_impressao(tmp_path, monkeypatch, gravador, problema):
    monkeypatch.delenv("NODE_PATH", raising=False)
    falso = _Gravador(npm_erro=problema)
    assert _rodar(monkeypatch, tmp_path, falso).returncode == 0
    assert "NODE_PATH" not in falso.do_node()[0]["env"]


ERRO_SEM_PLAYWRIGHT = """node:internal/modules/cjs/loader:1228
  throw err;
  ^

Error: Cannot find module 'playwright'
Require stack:
- /x/imprimir.js
    at Module._resolveFilename (node:internal/modules/cjs/loader:1225:15) {
  code: 'MODULE_NOT_FOUND',
  requireStack: [ '/x/imprimir.js' ]
}
"""
ERRO_SEM_CHROMIUM = """browserType.launch: Executable doesn't exist at /root/.cache/ms-playwright/chromium-1/chrome
╔═════════════════════════════════════════════════════════════════════════╗
║ Looks like Playwright Test or Playwright was just installed or updated. ║
╚═════════════════════════════════════════════════════════════════════════╝
"""


@pytest.mark.parametrize("stderr,comando", [(ERRO_SEM_PLAYWRIGHT, "npm install -g playwright"),
                                            (ERRO_SEM_CHROMIUM, "npx playwright install chromium")])
def test_falta_de_playwright_ou_de_chromium_vira_uma_linha_com_o_comando(tmp_path, monkeypatch, stderr, comando):
    monkeypatch.setattr(imprimir, "_rodar_node", lambda *a: subprocess.CompletedProcess(a, 1, "", stderr))
    with pytest.raises(FalhaNaImpressao) as erro:
        imprimir_pdf("<p>x</p>", tmp_path / "x.pdf")
    mensagem = str(erro.value)
    assert "\n" not in mensagem and comando in mensagem


def test_node_ausente_diz_o_que_instalar(tmp_path, monkeypatch, gravador):
    def sem_node(comando, **kwargs):
        if "root" in comando:
            return subprocess.CompletedProcess(comando, 1, "", "")
        raise FileNotFoundError("node")
    monkeypatch.setattr(imprimir.subprocess, "run", sem_node)
    with pytest.raises(FalhaNaImpressao) as erro:
        imprimir_pdf("<p>x</p>", tmp_path / "x.pdf")
    mensagem = str(erro.value)
    assert "\n" not in mensagem and "Node" in mensagem and "npm install -g playwright" in mensagem


def test_outra_falha_do_node_fica_so_na_primeira_linha(tmp_path, monkeypatch):
    monkeypatch.setattr(imprimir, "_rodar_node",
                        lambda *a: subprocess.CompletedProcess(a, 1, "", "\nTypeError: algo deu errado\n    at x\n"))
    with pytest.raises(FalhaNaImpressao) as erro:
        imprimir_pdf("<p>x</p>", tmp_path / "x.pdf")
    assert "\n" not in str(erro.value) and "TypeError: algo deu errado" in str(erro.value)
    assert "at x" not in str(erro.value)
