# Prompts da continuidade do ArkenBook

Este arquivo é lido pelo motor (`scripts/continuidade.py`). Edite o texto de cada seção
à vontade, mas mantenha as linhas de marcador `## PROMPT: resumo` e `## PROMPT: ficha`
exatamente assim: elas delimitam onde cada prompt começa. Cada seção vai até o próximo
marcador. Tudo antes do primeiro marcador é ignorado.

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

Responda somente com o texto do resumo, em prosa corrida, no idioma do livro. Sem
títulos, sem listas, sem JSON, sem comentários seus antes ou depois.

## PROMPT: ficha

Você mantém a ficha de continuidade de um livro em andamento. Vou lhe dar a FICHA ATUAL
(em JSON) e o texto do CAPÍTULO NOVO que acaba de ser escrito.

Devolva a ficha inteira, já mesclada: tudo o que valia na ficha atual que continua
valendo, mais o que o capítulo novo trouxe ou mudou. Não devolva apenas as diferenças.
Se um dado mudou, devolva o valor novo. Não apague informações antigas só porque o
capítulo novo não as menciona.

A ficha tem exatamente estes campos:
- "personagens": objeto, nome do personagem para uma descrição curta (quem é, traços, estado atual)
- "lugares": objeto, nome do lugar para uma descrição curta
- "termos": objeto, termo ou nome inventado para o seu significado
- "fatos": lista de frases curtas com os fatos estabelecidos que não podem ser contrariados
- "estilo": objeto, aspecto da voz do livro (tom, ritmo, pessoa narrativa) para a regra a seguir
- "pendencias": lista de frases curtas com fios soltos que o livro ainda precisa resolver

A regra de não apagar vale para todos os campos, exceto "pendencias". Nesse campo devolva
somente os fios que seguem ainda em aberto depois deste capítulo: remova os que o capítulo
resolveu e inclua os que ele abriu. Se o capítulo resolveu todos, devolva a lista vazia.

Responda somente com JSON válido, sem cercas de código, sem texto antes ou depois.
