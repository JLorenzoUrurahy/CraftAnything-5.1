"""Monta o HTML do livro: um arquivo só, com o CSS embutido, pronto para abrir no navegador e imprimir.

O texto dos capítulos vem do modelo e é dado, nunca marcação: escapa-se tudo com html.escape ANTES de
reconhecer o markdown mínimo que o prompt do capítulo permite (subtítulo, negrito, itálico, listas,
citação, quebra de cena); o resto sai como texto. Só biblioteca padrão; nenhuma rede, nenhuma fonte baixada."""
import html
import json
import re
import unicodedata
from pathlib import Path

from livro import Livro, idioma_de

# (largura, altura) em milímetros, como vão direto para o size de @page.
FORMATOS: dict[str, tuple[str, str]] = {
    "celular": ("90mm", "160mm"),
    "a4": ("210mm", "297mm"),
    "a5": ("148mm", "210mm"),
    "6x9": ("152.4mm", "228.6mm"),
}

VARIAVEIS = ["--fonte-titulo", "--fonte-corpo", "--cor-fundo", "--cor-texto",
             "--cor-destaque", "--cor-apoio", "--escala", "--densidade"]

# Corpo do texto por formato, em pt (projeto, 15.2): grande no celular, médio nos demais.
CORPO_PT = {"celular": 12.0, "a4": 11.0, "a5": 10.5, "6x9": 11.0}
# Ajuste fino sobre o corpo-base.
NIVEIS = {"pequeno": 0.92, "medio": 1.0, "grande": 1.12}

# Largura da coluna de texto, em mm, por formato. É AQUI que se alcança a medida de 60 a 75 caracteres
# (15.1): coluna = caracteres desejados x 0,48 em x corpo. O que sobra da página vira margem lateral,
# repartida 40% interna (lombada) e 60% externa, de modo que a externa é sempre maior que a interna,
# sujeita ao piso de margem por formato (PISO_MARGEM_MM), que vence a coluna: ver geometria_mm.
#   a4: 125mm / (0,48 x 11pt) ~ 67 caracteres; a5: 117mm / (0,48 x 10,5pt) ~ 66; 6x9: 123mm ~ 66.
# Exceção deliberada, o celular: com corpo grande de 12pt, uma página de 90mm não comporta 45 a 55
# caracteres (precisaria de 91mm a 112mm de coluna). A leitura no celular vale mais que a medida;
# a coluna ocupa o máximo que as margens deixam e a linha fica curta (cerca de 37 caracteres).
COLUNA_MM = {"celular": 75.0, "a4": 125.0, "a5": 117.0, "6x9": 123.0}
PARTE_INTERNA = 0.4
# Piso das margens, (interna, externa) em mm. A KDP exige no mínimo 9,5mm de margem externa em 6x9 e
# mais na lombada conforme as páginas (12,7mm de 151 a 300 páginas); o piso vale para todo formato.
# Acima de 300 páginas a lombada exige mais. O número de páginas só se sabe depois de imprimir e não há
# segunda passada: o exportar compara a margem interna com a exigência da KDP e avisa.
PISO_MARGEM_MM = {"celular": (5.0, 6.0), "a4": (20.0, 25.0), "a5": (12.7, 15.0), "6x9": (12.7, 15.0)}
# --densidade governa a ENTRELINHA (15.1: entrelinha atada ao corpo). A medida é da COLUNA_MM.
DENSIDADES = {"compacta": 1.35, "confortavel": 1.5, "arejada": 1.7}
MARGEM_SUPERIOR, MARGEM_INFERIOR = 0.10, 0.11
# ESTIMATIVA: largura média de um caractere de texto corrido, em em, nas fontes serifadas da pilha.
# Não é medida em cada livro (seria preciso renderizar e contar): é o fator com que se chegou à
# COLUNA_MM acima, e os testes da medida o usam.
LARGURA_MEDIA_CARACTERE = 0.48

def _mm(valor: str) -> float:
    return float(valor.removesuffix("mm"))


def _num(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


# Lista branca por variável. O valor entra cru num bloco :root dentro do <style>; só o que casa com
# estes padrões passa, então nada de ;, comentário, barra invertida, url() ou image-set() chega ao CSS.
COR = re.compile(r"#[0-9a-fA-F]{3,8}")
# Pilha de fontes: trechos sem aspas e nomes entre aspas fechadas, lidos como estrutura e não por
# contagem. Contar " e ' em separado deixava passar "'"' (string "'" seguida de ' aberta até o fim da
# linha, que engolia o ; e a declaração seguinte). Cada aspa abre e fecha um nome; dentro dele não
# entra aspa nenhuma, nem a do outro tipo: o CSS aceitaria, mas nenhum nome de fonte usado aqui tem
# aspa, e proibir as duas deixa a regra simples de conferir. Nome entre aspas vazio também é
# recusado: não nomeia fonte alguma. As alternativas começam por caracteres distintos, então o
# casamento não retrocede. Só ASCII; fora dos dois tipos de aspa, o mesmo conjunto de antes.
FONTE = re.compile(r"""(?:[A-Za-z0-9 ,-]|"[A-Za-z0-9 ,-]+"|'[A-Za-z0-9 ,-]+')+""")
ESCALA_MIN, ESCALA_MAX = 1.05, 1.6


def _validar_valor(nome: str, valor: str, variacao: str) -> None:
    if nome.startswith("--cor-"):
        ok, aceito = COR.fullmatch(valor), "uma cor hexadecimal, como #f4ecd8 (3 a 8 dígitos)"
    elif nome.startswith("--fonte-"):
        ok = FONTE.fullmatch(valor)
        aceito = ("uma pilha de fontes só com letras, dígitos, espaços, vírgulas e hífens, com nomes "
                  "entre aspas \"...\" ou '...' que abrem e fecham sem outra aspa dentro")
    elif nome == "--escala":
        try:
            # só dígitos ASCII e ponto: float() aceitaria 1.2_5, espaços e dígitos Unicode
            ok = bool(re.fullmatch(r"[0-9]+(\.[0-9]+)?", valor)) and ESCALA_MIN <= float(valor) <= ESCALA_MAX
        except ValueError:
            ok = False
        aceito = f"um número entre {ESCALA_MIN} e {ESCALA_MAX}"
    else:
        ok, aceito = valor in DENSIDADES, f"uma destas palavras: {', '.join(DENSIDADES)}"
    if not ok:
        raise ValueError(f"Valor inválido em {nome} da variação '{variacao}': encontrei {valor!r}; "
                         f"aceito {aceito}.")


def _carregar_variacao(pasta: Path, variacao: str, dados: dict | None = None) -> dict[str, str]:
    if dados is None:
        dados = json.loads((pasta / "variacoes.json").read_text(encoding="utf-8"))
    if variacao not in dados:
        raise ValueError(f"Variação '{variacao}' não existe. Disponíveis: {', '.join(sorted(dados))}.")
    valores = dados[variacao]
    faltam = [v for v in VARIAVEIS if v not in valores]
    if faltam:
        raise ValueError(f"A variação '{variacao}' não define: {', '.join(faltam)}.")
    for nome in VARIAVEIS:
        _validar_valor(nome, str(valores[nome]), variacao)
    return {nome: str(valores[nome]) for nome in VARIAVEIS}


def corpo_pt(formato: str, nivel: str = "medio") -> float:
    """Corpo do texto em pt: o da tabela do formato vezes o nível de ajuste fino."""
    if nivel not in NIVEIS:
        raise ValueError(f"Nível '{nivel}' não existe. Válidos: {', '.join(NIVEIS)}.")
    return CORPO_PT[formato] * NIVEIS[nivel]


def geometria_mm(formato: str, nivel: str = "medio") -> tuple[float, float, float]:
    """(coluna, margem interna, margem externa) em mm.

    A coluna nos formatos de papel acompanha o nível (o corpo cresce, a coluna cresce junto). No celular
    fica fixa: a página de 90mm não tem folga para crescer, então lá a medida varia um pouco com o nível.
    O PISO DAS MARGENS MANDA: a coluna é limitada a (página - piso interno - piso externo), e é a
    coluna que cede, nunca a margem. Consequência aceita e documentada: em "grande" nos formatos de papel
    a medida pode sair da faixa de 60 a 75 caracteres. Um livro que não pode ser impresso (margem abaixo
    do mínimo da gráfica/KDP) é pior que uma linha de 59 caracteres."""
    largura = _mm(FORMATOS[formato][0])
    piso_int, piso_ext = PISO_MARGEM_MM[formato]
    coluna = COLUNA_MM[formato] if formato == "celular" else COLUNA_MM[formato] * NIVEIS[nivel]
    coluna = min(coluna, largura - piso_int - piso_ext)
    sobra = largura - coluna
    interna = max(piso_int, sobra * PARTE_INTERNA)
    return coluna, interna, sobra - interna


def _css_formato(formato: str, valores: dict[str, str], nivel: str) -> str:
    """Bloco com tudo que depende do formato: size, margens, corpo e escala, calculados aqui
    porque o Chromium não resolve custom properties dentro de @page."""
    largura, altura = FORMATOS[formato]
    h = _mm(altura)
    _, interna, externa = geometria_mm(formato, nivel)
    escala = float(valores["--escala"])
    tamanhos = "".join(f"  --t{n}: {_num(escala ** n)}em;\n" for n in range(0, 5))
    # --t0 = escala^-1, o passo abaixo do corpo: rótulos e caixas de margem (@page não lê custom
    # properties no Chromium, por isso o valor entra numérico).
    caixas = f"font-size: {_num(escala ** -1)}em;"
    return (
        f":root {{\n  --corpo: {_num(corpo_pt(formato, nivel))}pt;\n"
        f"  --entrelinha: {DENSIDADES[valores['--densidade']]};\n{tamanhos}}}\n"
        # background no @page pinta a folha inteira, margens incluídas (no html só pintaria a caixa de
        # conteúdo); o valor entra literal porque @page não lê custom properties no Chromium.
        f"@page {{ size: {largura} {altura}; background: {valores['--cor-fundo']};\n  "
        f"margin-top: {_num(h * MARGEM_SUPERIOR)}mm; margin-bottom: {_num(h * MARGEM_INFERIOR)}mm;\n"
        f"  @top-center {{ {caixas} }}\n  @bottom-center {{ {caixas} }} }}\n"
        f"@page :left {{ margin-left: {_num(externa)}mm; margin-right: {_num(interna)}mm; }}\n"
        f"@page :right {{ margin-left: {_num(interna)}mm; margin-right: {_num(externa)}mm; }}\n"
    )


def _inline(texto: str) -> str:
    """Negrito e itálico sobre texto JÁ escapado. Asterisco colado a espaço não abre nem fecha nada."""
    texto = re.sub(r"\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*", r"<strong><em>\1</em></strong>", texto)
    texto = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", texto)
    return re.sub(r"\*(?=\S)(.+?)(?<=\S)\*", r"<em>\1</em>", texto)


# Cada padrão casa com UMA linha já escapada (por isso a citação é &gt; e não >).
_SUBTITULO = re.compile(r"(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*")
_CENA = re.compile(r"(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,}")
_ITEM = re.compile(r"[ \t]*[-*+][ \t]+(.+)")
_ITEM_NUMERADO = re.compile(r"[ \t]*(\d{1,3})[.)][ \t]+(.+)")
_CITACAO = re.compile(r"[ \t]*&gt;[ \t]?(.*)")
_TRAVESSAO = re.compile(r"[ \t]*[—–]")
_CAPITULO_N = re.compile(r"(?:capitulo|chapter)\b")


def _comparavel(texto: str) -> str:
    """Para comparar um título: sem marcação, sem acento, sem pontuação, em minúsculas."""
    sem_acento = unicodedata.normalize("NFKD", html.unescape(texto).casefold())
    return " ".join(re.findall(r"[^\W_]+", "".join(c for c in sem_acento if not unicodedata.combining(c))))


def _repete_o_titulo(subtitulo: str, titulo: str) -> bool:
    alvo = _comparavel(subtitulo)
    return alvo == _comparavel(titulo) or bool(_CAPITULO_N.match(alvo))


def _markdown(texto: str, titulo: str = "") -> str:
    """O markdown que um modelo devolve, em HTML de livro. Escapa TUDO primeiro; só depois reconhece
    a marcação, linha a linha: # a ###### viram subtítulo (h2 ou h3, nunca h1), -, * e 1. viram lista
    (sem aninhar: item recuado é item comum; a numerada só começa no 1, e continua depois de linha em
    branco se o item for o seguinte), > vira citação, ---, *** e
    * * * viram quebra de cena. Linha em branco separa parágrafos; quebra simples é espaço, salvo antes
    de travessão de diálogo. Um subtítulo que repete o título do capítulo, ou que é "Capítulo N…", sai
    quando está no alto ou logo depois de um primeiro parágrafo."""
    linhas = html.escape(texto.replace("\r\n", "\n").replace("\r", "\n").strip(), quote=True).split("\n")
    blocos: list = []          # ("titulo", nivel, texto) | ("p", [linhas]) | ("lista", tag, [itens])
    #                            | ("citacao", [[linhas]]) | ("cena",)
    aberto = None              # o bloco que ainda recebe linhas
    ultimo_numero = None       # o número do último item da lista numerada que é o último bloco

    for linha in linhas:
        crua = linha.strip()
        if not crua:
            aberto = None   # linha em branco fecha o bloco, citação inclusive
            continue
        if (achado := _SUBTITULO.fullmatch(crua)):
            blocos.append(("titulo", len(achado.group(1)), achado.group(2)))
            aberto = None
            continue
        if _CENA.fullmatch(crua):
            blocos.append(("cena",))
            aberto = None
            continue
        if (achado := _CITACAO.fullmatch(linha)):
            conteudo = achado.group(1).strip()
            if aberto is None or aberto[0] != "citacao":
                aberto = ("citacao", [[]])
                blocos.append(aberto)
            if not conteudo:
                aberto[1].append([])
            else:
                aberto[1][-1].append(conteudo)
            continue
        item, numerado = _ITEM.fullmatch(linha), _ITEM_NUMERADO.fullmatch(linha)
        continua_numerada = aberto is not None and aberto[0] == "lista" and aberto[1] == "ol"
        # depois de linha em branco, o item continua a lista numerada que veio logo antes se for o seguinte
        retoma = (numerado is not None and aberto is None and ultimo_numero is not None
                  and bool(blocos) and blocos[-1][0] == "lista" and blocos[-1][1] == "ol"
                  and int(numerado.group(1)) == ultimo_numero + 1)
        recusado = False
        if numerado and not continua_numerada and not retoma and int(numerado.group(1)) != 1:
            numerado = None   # "12. Depois veio dezembro." é frase: lista numerada só começa em 1
            recusado = True
        if item or numerado:
            tag = "ul" if item else "ol"
            if retoma:
                aberto = blocos[-1]
            elif aberto is None or aberto[0] != "lista" or aberto[1] != tag:
                aberto = ("lista", tag, [])
                blocos.append(aberto)
            aberto[2].append((item.group(1) if item else numerado.group(2)).strip())
            ultimo_numero = int(numerado.group(1)) if numerado else None
            continue
        if recusado and aberto is not None and aberto[0] == "lista":
            aberto = None   # "3. Asse." logo depois de marcadores não é continuação do último item
        if _TRAVESSAO.match(linha) or aberto is None:
            aberto = ("p", [crua])
            blocos.append(aberto)
        elif aberto[0] == "lista":
            aberto[2][-1] += " " + crua      # continuação do último item
        elif aberto[0] == "citacao":
            aberto[1][-1].append(crua)       # continuação da citação
        else:
            aberto[1].append(crua)

    # O título repetido sai se for o primeiro bloco, ou o segundo logo depois de um primeiro parágrafo
    # (a frase de conversa que o modelo pôs antes: ela fica, porque o motor não adivinha o que é conversa).
    for posicao in (0, 1):
        if posicao and not (blocos and blocos[0][0] == "p"):
            break
        if len(blocos) > posicao and blocos[posicao][0] == "titulo" and _repete_o_titulo(blocos[posicao][2], titulo):
            del blocos[posicao]
            break

    saida = []
    for bloco in blocos:
        if bloco[0] == "titulo":
            tag = "h2" if bloco[1] <= 2 else "h3"
            saida.append(f"<{tag}>{_inline(bloco[2])}</{tag}>")
        elif bloco[0] == "cena":
            saida.append('<div class="cena">* * *</div>')
        elif bloco[0] == "lista":
            _, tag, itens = bloco
            saida.append("\n".join([f"<{tag}>", *(f"<li>{_inline(i)}</li>" for i in itens), f"</{tag}>"]))
        elif bloco[0] == "citacao":
            paragrafos = [f"<p>{_inline(' '.join(p))}</p>" for p in bloco[1] if p]
            if paragrafos:
                saida.append("\n".join(["<blockquote>", *paragrafos, "</blockquote>"]))
        else:
            saida.append(f"<p>{_inline(' '.join(bloco[1]))}</p>")
    return "\n".join(saida)


# Impressão em gráfica: sem tinta de fundo (não há sangria), texto preto, e toda cor que pinta texto ou
# filete precisa de contraste de leitura (4,5:1, o mínimo da WCAG para texto) contra o papel branco; a
# que não tem vira preto.
FUNDO_IMPRESSAO, TEXTO_IMPRESSAO = "#ffffff", "#000000"
CONTRASTE_MINIMO = 4.5
CORES_DE_TINTA = ("--cor-destaque", "--cor-apoio")


def _luminancia(cor: str) -> float | None:
    """Luminância relativa (WCAG) de uma cor #rgb, #rgba, #rrggbb ou #rrggbbaa opaca; None se não der."""
    digitos = cor.lstrip("#")
    if len(digitos) in (3, 4):
        digitos = "".join(c * 2 for c in digitos)
    if len(digitos) not in (6, 8) or (len(digitos) == 8 and digitos[6:].lower() != "ff"):
        return None   # forma estranha ou transparência: não dá para garantir a leitura
    canais = [int(digitos[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lineares = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canais]
    return 0.2126 * lineares[0] + 0.7152 * lineares[1] + 0.0722 * lineares[2]


def _legivel_no_branco(cor: str) -> bool:
    luminancia = _luminancia(cor)
    return luminancia is not None and 1.05 / (luminancia + 0.05) >= CONTRASTE_MINIMO


def _para_impressao(valores: dict[str, str]) -> dict[str, str]:
    novos = {**valores, "--cor-fundo": FUNDO_IMPRESSAO, "--cor-texto": TEXTO_IMPRESSAO}
    for nome in CORES_DE_TINTA:
        if not _legivel_no_branco(novos[nome]):
            novos[nome] = TEXTO_IMPRESSAO
    return novos


def montar(livro: Livro, estilo: str, variacao: str, pasta_estilos: Path, nivel: str = "medio",
           *, para_impressao: bool = False, variacoes: dict | None = None) -> str:
    """O HTML do livro. `variacoes` é o variacoes.json do estilo já lido (quem já o leu não o lê de novo)."""
    if livro.formato not in FORMATOS:
        raise ValueError(f"Formato '{livro.formato}' não existe. Válidos: {', '.join(FORMATOS)}.")
    if not re.fullmatch(r"[a-z0-9-]+", estilo) or not (pasta_estilos / estilo).is_dir():
        raise ValueError(f"Estilo '{estilo}' não existe em {pasta_estilos}.")
    pasta = pasta_estilos / estilo
    valores = _carregar_variacao(pasta, variacao, variacoes)
    if para_impressao:
        valores = _para_impressao(valores)

    # --escala sai como o número já validado, não como a string crua (float() aceita "1.2_5", espaços...)
    emitidos = {**valores, "--escala": repr(float(valores["--escala"]))}
    variaveis = "".join(f"  {nome}: {emitidos[nome]};\n" for nome in VARIAVEIS)
    css = "\n".join([
        (pasta_estilos / "base.css").read_text(encoding="utf-8"),
        f":root {{\n{variaveis}}}\n",
        _css_formato(livro.formato, valores, nivel),
        (pasta / "familia.css").read_text(encoding="utf-8"),
    ])

    idioma = idioma_de(livro.idioma)
    sumario_rotulo, capitulo_rotulo = idioma.sumario, idioma.capitulo
    prontos = [c for c in livro.capitulos if c.estado == "pronto"]
    # cada entrada leva o número do próprio capítulo (numa exportação parcial ele não é a posição na lista)
    itens = "\n".join(f'<li><a href="#cap-{c.numero}"><span class="numero">{c.numero}.</span>'
                      f'<span class="titulo">{html.escape(c.titulo)}</span></a></li>' for c in prontos)
    capitulos = "\n".join(
        f'<section class="capitulo" id="cap-{c.numero}">\n'
        f'<header><span class="rotulo">{capitulo_rotulo} {c.numero}</span>'
        f'<h1>{html.escape(c.titulo)}</h1><div class="filete"></div></header>\n'
        f"{_markdown(c.texto, c.titulo)}\n</section>"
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
