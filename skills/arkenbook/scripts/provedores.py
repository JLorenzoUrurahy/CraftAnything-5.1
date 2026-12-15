#!/usr/bin/env python3
"""Adaptadores de provedor de IA: OpenAI, Anthropic e Google.

Uma interface neutra sobre os três. O resto do motor chama
`criar(nome).gerar(modelo, mensagens, max_tokens)` e nunca sabe qual
provedor está do outro lado. As mensagens são neutras:
`{"papel": "sistema" | "usuario", "texto": str}`. Depois de cada `gerar`,
o atributo `cortado` diz se o modelo parou no limite de tokens.

A chave vem só de variável de ambiente, vai sempre num cabeçalho e nunca
aparece em mensagem de exceção nem em repr. Só biblioteca padrão.
"""
import json
import os
import socket
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

TEMPO_LIMITE = 300  # segundos; um capítulo longo demora
AGENTE = "arkenbook"
LIMITE_DO_CORPO_DE_ERRO = 64 * 1024   # bytes lidos de uma resposta de erro
LIMITE_DO_DETALHE = 240               # caracteres do texto do provedor numa mensagem de erro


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


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    """Um 3xx não é seguido: a chave vai num cabeçalho e o urllib a mandaria ao endereço do redirecionamento.
    Sem pedido novo, o urllib levanta HTTPError com o código 3xx."""

    def redirect_request(self, *args, **kwargs):
        return None


_ABRIDOR = urllib.request.build_opener(_SemRedirecionar)


def _pedir(url: str, corpo: dict | None, cabecalhos: dict) -> dict:
    """Única função que abre conexão. POST com JSON, ou GET se `corpo` for None. Não segue redirecionamento."""
    dados = None if corpo is None else json.dumps(corpo).encode("utf-8")
    pedido = urllib.request.Request(url, data=dados, headers={**cabecalhos, "User-Agent": AGENTE})
    with _ABRIDOR.open(pedido, timeout=TEMPO_LIMITE) as resposta:
        return json.loads(resposta.read().decode("utf-8"))


def _texto_do_erro(bruto: bytes) -> str:
    """Tipo, código e mensagem do corpo de erro de qualquer dos três (ou o começo do texto cru)."""
    texto = bruto.decode("utf-8", "replace")
    try:
        dados = json.loads(texto)
    except (ValueError, RecursionError):
        return texto
    erro = dados.get("error") if isinstance(dados, dict) else None
    if not isinstance(erro, dict):
        return texto
    rotulos = [str(erro[c]) for c in ("type", "status", "code") if isinstance(erro.get(c), (str, int))]
    mensagem = erro.get("message") if isinstance(erro.get("message"), str) else ""
    return f"({', '.join(rotulos)}) {mensagem}" if rotulos else mensagem


class Provedor:
    """Base: guarda a chave, traduz erros e define a interface."""

    nome = ""
    variavel_da_chave = ""
    cortado = False   # a última resposta de gerar parou no limite de tokens

    def __init__(self, chave: str):
        self._chave = chave

    def __repr__(self):
        return f"<{type(self).__name__}>"

    def _sem_chave(self, texto: str) -> str:
        """Uma linha, codificável, sem controle, sem a chave (nem codificada em URL) e com tamanho limitado.

        Os caracteres de controle e os invisíveis (NUL, espaço de largura zero) saem ANTES da troca da
        chave: assim uma chave partida por um deles no corpo não se remonta depois da limpeza."""
        texto = _gravavel(texto)   # um substituto solitário vira U+FFFD, como no texto do modelo
        texto = " ".join(texto.split())
        texto = "".join(c for c in texto if unicodedata.category(c) not in ("Cc", "Cf"))
        for forma in {self._chave, urllib.parse.quote(self._chave, safe="")}:
            if forma:
                texto = texto.replace(forma, "[chave]")
        if len(texto) > LIMITE_DO_DETALHE:
            texto = texto[:LIMITE_DO_DETALHE - 1] + "…"
        return texto

    def _erro_http(self, erro: urllib.error.HTTPError) -> FalhaDoProvedor:
        if 300 <= erro.code < 400:   # redirecionamento não seguido (ver _SemRedirecionar)
            return FalhaDoProvedor(f"{self.nome} respondeu com um redirecionamento (HTTP {erro.code}), que não é "
                                   "seguido porque a chave iria junto para outro endereço; confira o endereço "
                                   "do provedor")
        if erro.code in (401, 403):   # o corpo nem é lido: pode ecoar a chave e não acrescenta nada
            return FalhaDoProvedor(f"{self.nome} recusou a chave (HTTP {erro.code}); confira a variável "
                                   f"{self.variavel_da_chave}")
        try:
            bruto = erro.read(LIMITE_DO_CORPO_DE_ERRO) or b""
        except Exception:
            bruto = b""
        detalhe = self._sem_chave(_texto_do_erro(bruto)) if bruto else ""
        return FalhaDoProvedor(f"{self.nome} respondeu com erro HTTP {erro.code}"
                               + (f": {detalhe}" if detalhe else ""))

    def _executar(self, url, corpo, cabecalhos, extrair):
        """Faz o pedido e extrai o resultado; qualquer falha vira FalhaDoProvedor.

        A mensagem nunca inclui a URL nem os cabeçalhos, e o texto do provedor passa por _sem_chave."""
        try:
            return extrair(_pedir(url, corpo, cabecalhos))
        except urllib.error.HTTPError as erro:
            raise self._erro_http(erro) from None
        except (TimeoutError, socket.timeout):
            raise FalhaDoProvedor(f"{self.nome} não respondeu em {TEMPO_LIMITE:g} segundos; "
                                  "rode de novo") from None
        except urllib.error.URLError as erro:
            if isinstance(erro.reason, (TimeoutError, socket.timeout)):
                raise FalhaDoProvedor(f"{self.nome} não respondeu em {TEMPO_LIMITE:g} segundos; "
                                      "rode de novo") from None
            raise FalhaDoProvedor(f"{self.nome} inacessível: {self._sem_chave(str(erro.reason))}") from None
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            raise FalhaDoProvedor(
                f"{self.nome} devolveu uma resposta que não consegui ler") from None
        except Exception as erro:
            # Rede de segurança (ex.: http.client.HTTPException): a mensagem de uma exceção pode
            # trazer a URL ou um cabeçalho.
            raise FalhaDoProvedor(
                f"{self.nome} falhou ({type(erro).__name__})") from None

    def gerar(self, modelo: str, mensagens: list[dict], max_tokens: int) -> str:
        self.cortado = False
        texto, cortado = self._gerar(modelo, mensagens, max_tokens)
        self.cortado = bool(cortado)
        return _gravavel(texto)

    def _gerar(self, modelo: str, mensagens: list[dict], max_tokens: int) -> tuple[str, bool]:
        """Devolve (texto, parou_no_limite)."""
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

        def extrair(r):
            escolha = r["choices"][0]
            return escolha["message"]["content"], escolha.get("finish_reason") == "length"

        return self._executar(f"{self._base}/chat/completions", corpo, self._cabecalhos(), extrair)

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

        def extrair(r):
            texto = "".join(b["text"] for b in r["content"] if "text" in b)
            return texto, r.get("stop_reason") == "max_tokens"

        return self._executar(f"{self._base}/messages", corpo, self._cabecalhos(), extrair)

    def listar_modelos(self):
        return self._executar(f"{self._base}/models?limit=1000", None,
                              self._cabecalhos(),
                              lambda r: [m["id"] for m in r["data"]])


class Google(Provedor):
    nome = "Google"
    variavel_da_chave = "ARKENBOOK_CHAVE_GOOGLE"
    _base = "https://generativelanguage.googleapis.com/v1beta"

    def _cabecalhos(self):
        return {"x-goog-api-key": self._chave,
                "Content-Type": "application/json"}

    def _gerar(self, modelo, mensagens, max_tokens):
        sistema = "\n\n".join(m["texto"] for m in mensagens if m["papel"] == "sistema")
        corpo = {
            "contents": [{"role": "user", "parts": [{"text": m["texto"]}]}
                         for m in mensagens if m["papel"] == "usuario"],
            "generationConfig": {"maxOutputTokens": max_tokens},
        }
        if sistema:
            corpo["systemInstruction"] = {"parts": [{"text": sistema}]}
        url = f"{self._base}/models/{urllib.parse.quote(modelo, safe='')}:generateContent"

        def extrair(r):
            candidato = r["candidates"][0]
            partes = candidato.get("content", {}).get("parts", [])   # cortado no limite pode vir sem partes
            texto = "".join(p["text"] for p in partes if "text" in p)
            return texto, candidato.get("finishReason") == "MAX_TOKENS"

        return self._executar(url, corpo, self._cabecalhos(), extrair)

    def listar_modelos(self):
        return self._executar(f"{self._base}/models?pageSize=1000", None, self._cabecalhos(),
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
