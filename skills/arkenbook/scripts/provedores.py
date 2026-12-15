#!/usr/bin/env python3
"""Adaptadores de provedor de IA: OpenAI, Anthropic e Google.

Uma interface neutra sobre os três. O resto do motor chama
`criar(nome).gerar(modelo, mensagens, max_tokens)` e nunca sabe qual
provedor está do outro lado. As mensagens são neutras:
`{"papel": "sistema" | "usuario", "texto": str}`.

A chave vem só de variável de ambiente e nunca aparece em mensagem de
exceção nem em repr. Só biblioteca padrão.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

TEMPO_LIMITE = 300  # segundos; um capítulo longo demora


class ChaveAusente(Exception):
    """A variável de ambiente com a chave do provedor não está definida."""


class FalhaDoProvedor(Exception):
    """O provedor recusou, não respondeu ou respondeu em formato inesperado."""


def _gravavel(texto):
    """Texto do modelo pronto para ir a disco: um par de substitutos UTF-16 vira o caractere que ele
    forma e um substituto solitário (que o JSON permite e o UTF-8 não codifica) vira U+FFFD."""
    if not isinstance(texto, str):
        return texto
    return texto.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _pedir(url: str, corpo: dict | None, cabecalhos: dict) -> dict:
    """Única função que abre conexão. POST com JSON, ou GET se `corpo` for None."""
    dados = None if corpo is None else json.dumps(corpo).encode("utf-8")
    pedido = urllib.request.Request(url, data=dados, headers=cabecalhos)
    with urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE) as resposta:
        return json.loads(resposta.read().decode("utf-8"))


class Provedor:
    """Base: guarda a chave, traduz erros e define a interface."""

    nome = ""
    variavel_da_chave = ""

    def __init__(self, chave: str):
        self._chave = chave

    def __repr__(self):
        return f"<{type(self).__name__}>"

    def _executar(self, url, corpo, cabecalhos, extrair):
        """Faz o pedido e extrai o resultado; qualquer falha vira FalhaDoProvedor.

        A mensagem nunca inclui a URL (a do Google carrega a chave).
        """
        try:
            return extrair(_pedir(url, corpo, cabecalhos))
        except urllib.error.HTTPError as erro:
            raise FalhaDoProvedor(
                f"{self.nome} respondeu com erro HTTP {erro.code}") from None
        except urllib.error.URLError as erro:
            raise FalhaDoProvedor(
                f"{self.nome} inacessível: {erro.reason}") from None
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            raise FalhaDoProvedor(
                f"{self.nome} devolveu uma resposta que não consegui ler") from None
        except Exception as erro:
            # Rede de segurança (ex.: http.client.HTTPException): a mensagem
            # de uma exceção pode trazer a URL, e a URL do Google traz a chave.
            raise FalhaDoProvedor(
                f"{self.nome} falhou ({type(erro).__name__})") from None

    def gerar(self, modelo: str, mensagens: list[dict], max_tokens: int) -> str:
        return _gravavel(self._gerar(modelo, mensagens, max_tokens))

    def _gerar(self, modelo: str, mensagens: list[dict], max_tokens: int) -> str:
        raise NotImplementedError

    def listar_modelos(self) -> list[str]:
        raise NotImplementedError


class OpenAI(Provedor):
    nome = "OpenAI"
    variavel_da_chave = "ARKENBOOK_CHAVE_OPENAI"
    _base = "https://api.openai.com/v1"

    def _cabecalhos(self):
        return {"Authorization": f"Bearer {self._chave}",
                "Content-Type": "application/json"}

    def _gerar(self, modelo, mensagens, max_tokens):
        papeis = {"sistema": "system", "usuario": "user"}
        corpo = {
            "model": modelo,
            "max_completion_tokens": max_tokens,
            "messages": [{"role": papeis[m["papel"]], "content": m["texto"]}
                         for m in mensagens],
        }
        return self._executar(f"{self._base}/chat/completions", corpo,
                              self._cabecalhos(),
                              lambda r: r["choices"][0]["message"]["content"])

    def listar_modelos(self):
        return self._executar(f"{self._base}/models", None, self._cabecalhos(),
                              lambda r: sorted(m["id"] for m in r["data"]))


class Anthropic(Provedor):
    nome = "Anthropic"
    variavel_da_chave = "ARKENBOOK_CHAVE_ANTHROPIC"
    _base = "https://api.anthropic.com/v1"

    def _cabecalhos(self):
        return {"x-api-key": self._chave,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"}

    def _gerar(self, modelo, mensagens, max_tokens):
        sistema = "\n\n".join(m["texto"] for m in mensagens if m["papel"] == "sistema")
        corpo = {
            "model": modelo,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": m["texto"]}
                         for m in mensagens if m["papel"] == "usuario"],
        }
        if sistema:
            corpo["system"] = sistema
        return self._executar(f"{self._base}/messages", corpo, self._cabecalhos(),
                              lambda r: "".join(b["text"] for b in r["content"]
                                                if "text" in b))

    def listar_modelos(self):
        return self._executar(f"{self._base}/models?limit=1000", None,
                              self._cabecalhos(),
                              lambda r: [m["id"] for m in r["data"]])


class Google(Provedor):
    nome = "Google"
    variavel_da_chave = "ARKENBOOK_CHAVE_GOOGLE"
    _base = "https://generativelanguage.googleapis.com/v1beta"

    def _cabecalhos(self):
        return {"Content-Type": "application/json"}

    def _gerar(self, modelo, mensagens, max_tokens):
        sistema = "\n\n".join(m["texto"] for m in mensagens if m["papel"] == "sistema")
        corpo = {
            "contents": [{"role": "user", "parts": [{"text": m["texto"]}]}
                         for m in mensagens if m["papel"] == "usuario"],
            "generationConfig": {"maxOutputTokens": max_tokens},
        }
        if sistema:
            corpo["systemInstruction"] = {"parts": [{"text": sistema}]}
        url = f"{self._base}/models/{urllib.parse.quote(modelo, safe='')}:generateContent?key={self._chave}"
        return self._executar(url, corpo, self._cabecalhos(),
                              lambda r: "".join(p["text"] for p in
                                                r["candidates"][0]["content"]["parts"]))

    def listar_modelos(self):
        url = f"{self._base}/models?pageSize=1000&key={self._chave}"
        return self._executar(url, None, self._cabecalhos(),
                              lambda r: [m["name"].removeprefix("models/")
                                         for m in r["models"]])


_PROVEDORES = {"openai": OpenAI, "anthropic": Anthropic, "google": Google}


def criar(nome: str) -> Provedor:
    """Cria o adaptador `nome`, lendo a chave do ambiente."""
    if nome not in _PROVEDORES:
        raise ValueError(f"provedor desconhecido: {nome} (use {', '.join(_PROVEDORES)})")
    classe = _PROVEDORES[nome]
    chave = (os.environ.get(classe.variavel_da_chave) or "").strip()
    if not chave:
        raise ChaveAusente(f"defina a variável de ambiente {classe.variavel_da_chave}")
    return classe(chave)
