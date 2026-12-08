import urllib.error

import pytest

import provedores
from provedores import criar, ChaveAusente, FalhaDoProvedor

MSGS = [{"papel": "sistema", "texto": "seja breve"}, {"papel": "usuario", "texto": "oi"}]


def espiar(monkeypatch, resposta):
    """Troca _pedir por um espião e devolve o dict com url, corpo e cabeçalhos."""
    visto = {}

    def falso(url, corpo, cabecalhos):
        visto.update(url=url, corpo=corpo, cabecalhos=cabecalhos)
        return resposta

    monkeypatch.setattr(provedores, "_pedir", falso)
    return visto


def test_openai_manda_bearer_no_authorization(monkeypatch):
    monkeypatch.setenv("ARKENBOOK_CHAVE_OPENAI", "k1")
    visto = espiar(monkeypatch, {"choices": [{"message": {"content": "era uma vez"}}]})
    assert criar("openai").gerar("gpt-x", MSGS, 100) == "era uma vez"
    assert visto["cabecalhos"]["Authorization"] == "Bearer k1"


def test_anthropic_manda_x_api_key_e_tira_o_sistema_de_messages(monkeypatch):
    monkeypatch.setenv("ARKENBOOK_CHAVE_ANTHROPIC", "k2")
    visto = espiar(monkeypatch, {"content": [{"text": "era uma vez"}]})
    assert criar("anthropic").gerar("claude-x", MSGS, 100) == "era uma vez"
    assert visto["cabecalhos"]["x-api-key"] == "k2"
    assert visto["corpo"]["system"] == "seja breve"
    assert [m["role"] for m in visto["corpo"]["messages"]] == ["user"]


def test_google_poe_a_chave_na_url_e_nao_no_cabecalho(monkeypatch):
    monkeypatch.setenv("ARKENBOOK_CHAVE_GOOGLE", "k3")
    visto = espiar(monkeypatch, {"candidates": [{"content": {"parts": [{"text": "era uma vez"}]}}]})
    assert criar("google").gerar("gemini-x", MSGS, 100) == "era uma vez"
    assert "k3" in visto["url"]
    assert not any("k3" in str(v) for v in visto["cabecalhos"].values())


def test_chave_ausente_levanta_ChaveAusente(monkeypatch):
    monkeypatch.delenv("ARKENBOOK_CHAVE_OPENAI", raising=False)
    with pytest.raises(ChaveAusente):
        criar("openai")


def test_erro_http_vira_FalhaDoProvedor_com_o_status_e_sem_a_chave(monkeypatch):
    monkeypatch.setenv("ARKENBOOK_CHAVE_OPENAI", "segredo")

    def explode(url, corpo, cabecalhos):
        raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)

    monkeypatch.setattr(provedores, "_pedir", explode)
    with pytest.raises(FalhaDoProvedor) as e:
        criar("openai").gerar("gpt-x", MSGS, 100)
    assert "429" in str(e.value) and "segredo" not in str(e.value)
