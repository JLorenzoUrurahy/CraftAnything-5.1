import http.server
import struct
import subprocess
import threading
import zlib

import pytest

import imprimir
from imprimir import FalhaNaImpressao, aviso_de_medianiz, contar_paginas, imprimir_pdf

CSS_PAGINA = "<style>@page{size:152.4mm 228.6mm} .q{break-after:page}</style>"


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


def test_cria_a_pasta_do_destino(tmp_path):
    destino = tmp_path / "a" / "b" / "livro.pdf"
    imprimir_pdf("<p>oi</p>", destino)
    assert destino.stat().st_size > 0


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
