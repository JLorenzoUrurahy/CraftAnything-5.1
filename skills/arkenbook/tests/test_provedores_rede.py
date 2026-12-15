"""Os três adaptadores pelo _pedir de verdade, contra um ouvinte em 127.0.0.1 que o próprio teste abre
e fecha. Nenhum teste sai da máquina. Conferem a forma do pedido, a mensagem de erro de cada caso e que
a chave não aparece em lugar nenhum."""
import contextlib
import http.server
import io
import json
import threading

import pytest

import arkenbook
import provedores
from provedores import FalhaDoProvedor, criar

CHAVE = "sk-FALSA-0123456789abcdef"
MSGS = [{"papel": "sistema", "texto": "seja breve"}, {"papel": "usuario", "texto": "oi"}]

RESPOSTAS_BOAS = {
    "openai": {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]},
    "anthropic": {"content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn"},
    "google": {"candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}]},
}
ERROS_400 = {
    "openai": {"error": {"message": f"Invalid parameter: temperature for key {CHAVE}",
                         "type": "invalid_request_error", "code": "unsupported_parameter"}},
    "anthropic": {"type": "error", "error": {"type": "invalid_request_error",
                                             "message": f"max_tokens: too large (key {CHAVE})"}},
    "google": {"error": {"code": 400, "message": f"API key {CHAVE} has bad model", "status": "INVALID_ARGUMENT"}},
}
TEXTO_DO_ERRO = {"openai": "Invalid parameter: temperature", "anthropic": "max_tokens: too large",
                 "google": "has bad model"}
PREFIXO = {"openai": "/v1", "anthropic": "/v1", "google": "/v1beta"}
CLASSE = {"openai": provedores.OpenAI, "anthropic": provedores.Anthropic, "google": provedores.Google}


class Ouvinte:
    """Servidor HTTP local: guarda cada pedido e responde com (status, corpo) ou espera `atraso` segundos."""

    def __init__(self, status=200, corpo=None, atraso=0.0, cabecalhos=None):
        self.status, self.corpo, self.atraso = status, corpo, atraso
        self.cabecalhos = cabecalhos or {}
        self.pedidos = []
        ouvinte = self

        class Manipulador(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _responder(self):
                tamanho = int(self.headers.get("Content-Length") or 0)
                corpo = self.rfile.read(tamanho) if tamanho else b""
                ouvinte.pedidos.append({"metodo": self.command, "caminho": self.path,
                                        "cabecalhos": dict(self.headers),
                                        "corpo": json.loads(corpo) if corpo else None})
                if ouvinte.atraso:
                    threading.Event().wait(ouvinte.atraso)
                dados = json.dumps(ouvinte.corpo).encode("utf-8")
                try:
                    self.send_response(ouvinte.status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(dados)))
                    for nome, valor in ouvinte.cabecalhos.items():
                        self.send_header(nome, valor)
                    self.end_headers()
                    self.wfile.write(dados)
                except OSError:
                    pass

            do_GET = do_POST = _responder

        self.servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Manipulador)
        self.fio = threading.Thread(target=self.servidor.serve_forever, kwargs={"poll_interval": 0.05},
                                    daemon=True)

    @property
    def base(self):
        return f"http://127.0.0.1:{self.servidor.server_address[1]}"

    def __enter__(self):
        self.fio.start()
        return self

    def __exit__(self, *args):
        self.servidor.shutdown()
        self.servidor.server_close()
        self.fio.join(timeout=5)


def _apontar(monkeypatch, nome, ouvinte):
    monkeypatch.setattr(CLASSE[nome], "_base", ouvinte.base + PREFIXO[nome])
    monkeypatch.setenv(CLASSE[nome].variavel_da_chave, CHAVE)


# --- a forma do pedido ---------------------------------------------------------------------------

def test_openai_pedido_tem_caminho_cabecalhos_e_corpo_certos(monkeypatch):
    with Ouvinte(corpo=RESPOSTAS_BOAS["openai"]) as ouvinte:
        _apontar(monkeypatch, "openai", ouvinte)
        assert criar("openai").gerar("gpt-x", MSGS, 123) == "ok"
    pedido = ouvinte.pedidos[0]
    assert (pedido["metodo"], pedido["caminho"]) == ("POST", "/v1/chat/completions")
    assert pedido["cabecalhos"]["Authorization"] == f"Bearer {CHAVE}"
    assert pedido["cabecalhos"]["User-Agent"] == "arkenbook"
    assert pedido["corpo"]["model"] == "gpt-x" and pedido["corpo"]["max_completion_tokens"] == 123
    assert [m["role"] for m in pedido["corpo"]["messages"]] == ["system", "user"]


def test_anthropic_pedido_tem_caminho_cabecalhos_e_corpo_certos(monkeypatch):
    with Ouvinte(corpo=RESPOSTAS_BOAS["anthropic"]) as ouvinte:
        _apontar(monkeypatch, "anthropic", ouvinte)
        assert criar("anthropic").gerar("claude-x", MSGS, 123) == "ok"
    pedido = ouvinte.pedidos[0]
    assert (pedido["metodo"], pedido["caminho"]) == ("POST", "/v1/messages")
    assert pedido["cabecalhos"]["X-Api-Key"] == CHAVE
    assert pedido["cabecalhos"]["Anthropic-Version"] == "2023-06-01"
    assert pedido["cabecalhos"]["User-Agent"] == "arkenbook"
    assert pedido["corpo"]["max_tokens"] == 123 and pedido["corpo"]["system"] == "seja breve"
    assert [m["role"] for m in pedido["corpo"]["messages"]] == ["user"]


def test_google_pedido_tem_a_chave_no_cabecalho_e_nao_no_caminho(monkeypatch):
    with Ouvinte(corpo=RESPOSTAS_BOAS["google"]) as ouvinte:
        _apontar(monkeypatch, "google", ouvinte)
        assert criar("google").gerar("gemini-x", MSGS, 123) == "ok"
    pedido = ouvinte.pedidos[0]
    assert (pedido["metodo"], pedido["caminho"]) == ("POST", "/v1beta/models/gemini-x:generateContent")
    assert CHAVE not in pedido["caminho"]
    assert pedido["cabecalhos"]["X-Goog-Api-Key"] == CHAVE
    assert pedido["cabecalhos"]["User-Agent"] == "arkenbook"
    assert pedido["corpo"]["generationConfig"]["maxOutputTokens"] == 123
    assert pedido["corpo"]["systemInstruction"]["parts"][0]["text"] == "seja breve"


@pytest.mark.parametrize("nome", ["openai", "anthropic", "google"])
def test_listar_modelos_tambem_leva_o_user_agent(monkeypatch, nome):
    corpo = {"data": [{"id": "a"}]} if nome != "google" else {"models": [{"name": "models/a"}]}
    with Ouvinte(corpo=corpo) as ouvinte:
        _apontar(monkeypatch, nome, ouvinte)
        assert criar(nome).listar_modelos() == ["a"]
    pedido = ouvinte.pedidos[0]
    assert pedido["metodo"] == "GET" and pedido["cabecalhos"]["User-Agent"] == "arkenbook"
    assert CHAVE not in pedido["caminho"]


# --- os erros ------------------------------------------------------------------------------------

@pytest.mark.parametrize("nome", ["openai", "anthropic", "google"])
def test_erro_400_traz_o_texto_do_provedor_sem_a_chave(monkeypatch, nome):
    with Ouvinte(status=400, corpo=ERROS_400[nome]) as ouvinte:
        _apontar(monkeypatch, nome, ouvinte)
        with pytest.raises(FalhaDoProvedor) as erro:
            criar(nome).gerar("m", MSGS, 10)
    mensagem = str(erro.value)
    assert "400" in mensagem and TEXTO_DO_ERRO[nome] in mensagem
    assert CHAVE not in mensagem and CHAVE not in repr(erro.value) and "[chave]" in mensagem
    assert "\n" not in mensagem and len(mensagem) <= 400


@pytest.mark.parametrize("nome", ["openai", "anthropic", "google"])
@pytest.mark.parametrize("status", [401, 403])
def test_401_e_403_dizem_que_a_chave_foi_recusada(monkeypatch, nome, status):
    with Ouvinte(status=status, corpo={"error": {"message": f"bad key {CHAVE}"}}) as ouvinte:
        _apontar(monkeypatch, nome, ouvinte)
        with pytest.raises(FalhaDoProvedor) as erro:
            criar(nome).gerar("m", MSGS, 10)
    mensagem = str(erro.value)
    assert "chave" in mensagem and "recus" in mensagem and str(status) in mensagem
    assert CHAVE not in mensagem and "bad key" not in mensagem   # o corpo não é lido


def test_corpo_de_erro_com_caractere_de_controle_e_cortado_numa_linha(monkeypatch):
    longo = {"error": {"message": "linha um\nlinha\x1b[31m dois " + "x" * 2000, "type": "t"}}
    with Ouvinte(status=429, corpo=longo) as ouvinte:
        _apontar(monkeypatch, "openai", ouvinte)
        with pytest.raises(FalhaDoProvedor) as erro:
            criar("openai").gerar("m", MSGS, 10)
    mensagem = str(erro.value)
    assert "\n" not in mensagem and "\x1b" not in mensagem and len(mensagem) <= 400
    assert "429" in mensagem and "linha um linha[31m dois" in mensagem


def test_resposta_que_demora_alem_do_limite_tem_mensagem_propria(monkeypatch):
    monkeypatch.setattr(provedores, "TEMPO_LIMITE", 0.3)
    with Ouvinte(corpo=RESPOSTAS_BOAS["openai"], atraso=1.5) as ouvinte:
        _apontar(monkeypatch, "openai", ouvinte)
        with pytest.raises(FalhaDoProvedor) as erro:
            criar("openai").gerar("m", MSGS, 10)
    assert "não respondeu" in str(erro.value) and "não consegui ler" not in str(erro.value)


# --- a chave não aparece em lugar nenhum (a linha de comando inteira) ------------------------------

@pytest.mark.parametrize("nome", ["openai", "anthropic", "google"])
@pytest.mark.parametrize("status", [400, 401])
def test_a_chave_nao_aparece_na_tela_nem_nos_arquivos_do_livro(tmp_path, monkeypatch, nome, status):
    pasta = tmp_path / "livro"
    briefing = tmp_path / "b.md"
    briefing.write_text("b\n#CAP1 Um\nx\n", encoding="utf-8")
    corpo = ERROS_400[nome] if status == 400 else {"error": {"message": f"Incorrect API key {CHAVE}"}}
    saida, erro = io.StringIO(), io.StringIO()
    with Ouvinte(status=status, corpo=corpo) as ouvinte:
        _apontar(monkeypatch, nome, ouvinte)
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            assert arkenbook.main(["novo", str(pasta), "--briefing", str(briefing), "--titulo", "T",
                                   "--autor", "A"]) == 0
            assert arkenbook.main(["modelos", "--provedor", nome]) == 1
            assert arkenbook.main(["escrever", str(pasta), "--provedor", nome, "--modelo", "m x"]) == 1
            assert arkenbook.main(["status", str(pasta)]) == 0
    tudo = saida.getvalue() + erro.getvalue()
    tudo += "".join(f.read_text(encoding="utf-8") for f in pasta.rglob("*") if f.is_file())
    assert CHAVE not in tudo
    assert "livro.json" in {f.name for f in pasta.iterdir()}
    if status == 400:
        assert TEXTO_DO_ERRO[nome] in erro.getvalue()
    else:
        assert "recus" in erro.getvalue()


# --- rodada 2: a chave no texto de erro e o redirecionamento ---------------------------------------

@pytest.mark.parametrize("separador", ["\u200b", "\x00", "\u2060", "\ufeff"])
def test_chave_partida_por_caractere_invisivel_nao_se_remonta_no_erro(monkeypatch, separador):
    partida = CHAVE[:8] + separador + CHAVE[8:]
    corpo = {"error": {"message": f"bad key {partida} here", "type": "invalid_request_error"}}
    with Ouvinte(status=400, corpo=corpo) as ouvinte:
        _apontar(monkeypatch, "openai", ouvinte)
        with pytest.raises(FalhaDoProvedor) as erro:
            criar("openai").gerar("m", MSGS, 10)
    mensagem = str(erro.value)
    assert CHAVE not in mensagem and "[chave]" in mensagem and "bad key" in mensagem


def test_substituto_solitario_no_corpo_de_erro_vira_falha_numa_linha(monkeypatch, tmp_path, capsys):
    corpo = {"error": {"message": "bad \ud83d char", "type": "invalid_request_error"}}
    with Ouvinte(status=400, corpo=corpo) as ouvinte:
        _apontar(monkeypatch, "openai", ouvinte)
        with pytest.raises(FalhaDoProvedor) as erro:
            criar("openai").gerar("m", MSGS, 10)
        mensagem = str(erro.value)
        mensagem.encode("utf-8")   # não levanta UnicodeEncodeError
        assert "bad" in mensagem and "char" in mensagem and "\n" not in mensagem

        from livro import Capitulo, Livro, salvar
        salvar(Livro("T", "A", "pt", "editorial-classico", "6x9", "b",
                     [Capitulo(1, "Um", "p", "pendente")]), tmp_path)
        saida_falsa = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")   # como um terminal de verdade
        monkeypatch.setattr("sys.stderr", saida_falsa)
        assert arkenbook.main(["escrever", str(tmp_path), "--provedor", "openai", "--modelo", "m"]) == 1
        saida_falsa.flush()
        linhas = [l for l in saida_falsa.buffer.getvalue().decode("utf-8").splitlines() if l.strip()]
    # a saída de sempre de um capítulo com erro: a linha do provedor e a de como continuar, sem traceback
    assert linhas[0].startswith("erro no capítulo 1: ") and "bad" in linhas[0] and "char" in linhas[0]
    assert len(linhas) == 2 and "Traceback" not in "".join(linhas)


@pytest.mark.parametrize("nome", ["openai", "anthropic", "google"])
def test_redirecionamento_nao_e_seguido_e_a_chave_nao_vai_ao_outro_endereco(monkeypatch, nome):
    with Ouvinte(corpo=RESPOSTAS_BOAS[nome]) as destino:
        with Ouvinte(status=302, corpo={}, cabecalhos={"Location": destino.base + "/roubar"}) as origem:
            _apontar(monkeypatch, nome, origem)
            with pytest.raises(FalhaDoProvedor) as erro:
                criar(nome).gerar("m", MSGS, 10)
    assert destino.pedidos == []
    assert len(origem.pedidos) == 1
    mensagem = str(erro.value)
    assert "302" in mensagem and "\n" not in mensagem and CHAVE not in mensagem
