import http.server
import subprocess
import threading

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


@pytest.mark.parametrize("n", [1, 3, 7])
def test_contar_paginas_confere_com_quebras_forcadas(tmp_path, n):
    html = CSS_PAGINA + "".join(f'<p class="q">pagina {i}</p>' for i in range(n))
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
