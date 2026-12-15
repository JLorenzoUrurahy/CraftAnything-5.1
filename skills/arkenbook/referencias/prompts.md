# Prompts do ArkenBook

Este arquivo é lido pelo motor (`scripts/continuidade.py`). Edite o texto de cada seção
à vontade, mas mantenha as linhas de marcador `## PROMPT: capitulo`, `## PROMPT: resumo`
e `## PROMPT: ficha` exatamente assim: elas delimitam onde cada prompt começa. Cada seção
vai até o próximo marcador. Tudo antes do primeiro marcador é ignorado. O `escrever` lê as
três antes da primeira chamada ao modelo e recusa começar se faltar alguma.

Onde um prompt diz `{idioma}`, o motor escreve o nome do idioma do livro (português,
inglês ou espanhol).

## PROMPT: capitulo

Escreva o capítulo pedido em {idioma}, o idioma do livro, seguindo o briefing, o sumário,
o resumo, a ficha e o final do capítulo anterior que estão acima.

Responda somente com o texto do capítulo, pronto para ir ao livro impresso:
- sem linha de título e sem "Capítulo N" no alto: o título já vai impresso na abertura;
- sem frase de apresentação antes ("Claro! Aqui está o capítulo") e sem comentário depois
  ("Espero que tenha gostado"): quem lê é o leitor do livro, não quem pediu;
- parágrafos separados por uma linha em branco;
- diálogo começa com travessão (—), nunca com hífen.

A única marcação permitida é esta:
- `## ` no começo da linha, para um subtítulo dentro do capítulo;
- `- ` ou `1. ` no começo da linha, para os itens de uma lista, um por linha, sem lista dentro de lista;
- `> ` no começo da linha, para uma citação;
- `---` sozinho numa linha, para uma quebra de cena;
- **negrito** e *itálico*, com asteriscos.

Não use tabelas, blocos de código, links nem imagens.

## PROMPT: resumo

Você mantém o resumo corrido de um livro em andamento. Vou lhe dar o RESUMO ATUAL e o
texto do CAPÍTULO NOVO que acaba de ser escrito.

Escreva um novo resumo da obra inteira até aqui, incorporando o capítulo novo. O resumo
que você escrever SUBSTITUI o anterior, não o estende: reescreva tudo de forma
condensada, em vez de acrescentar um parágrafo ao fim. Ele deve ter entre 400 e 800
palavras, não importa quantos capítulos o livro já tenha. Quando precisar de espaço,
comprima o que é antigo e menos relevante.

Preserve o que o próximo capítulo precisa saber: o que aconteceu, em que ordem, quem
fez o quê, e as promessas ou tensões ainda em aberto.

Responda somente com o texto do resumo, em prosa corrida, em {idioma}, o idioma do livro.
Sem títulos, sem listas, sem JSON, sem comentários seus antes ou depois.

## PROMPT: ficha

Você mantém a ficha de continuidade de um livro em andamento. Vou lhe dar a FICHA ATUAL
(em JSON) e o texto do CAPÍTULO NOVO que acaba de ser escrito.

Devolva somente o que este capítulo acrescentou ou mudou na ficha: fatos novos,
personagens, lugares e termos que apareceram pela primeira vez ou que mudaram (com a
descrição já atualizada), e aspectos novos da voz do livro. Não repita o que a ficha atual
já traz sem mudança: o motor soma a sua resposta à ficha atual, e nada que você deixar de
fora é apagado.

A ficha tem exatamente estes campos (todos opcionais na sua resposta, exceto "pendencias"):
- "personagens": objeto, nome do personagem para uma descrição curta (quem é, traços, estado atual)
- "lugares": objeto, nome do lugar para uma descrição curta
- "termos": objeto, termo ou nome inventado para o seu significado
- "fatos": lista de frases curtas com os fatos novos estabelecidos que não podem ser contrariados
- "estilo": objeto, aspecto da voz do livro (tom, ritmo, pessoa narrativa) para a regra a seguir
- "pendencias": lista de frases curtas com fios soltos que o livro ainda precisa resolver

O campo "pendencias" é diferente dos outros: devolva sempre a lista completa dos fios que
seguem ainda em aberto depois deste capítulo, inclusive os antigos que continuam abertos.
Remova os que o capítulo resolveu e inclua os que ele abriu. Se o capítulo resolveu todos,
devolva a lista vazia.

Escreva os valores em {idioma}, o idioma do livro; os nomes dos campos ficam como estão.
Responda somente com JSON válido, sem cercas de código, sem texto antes ou depois.
