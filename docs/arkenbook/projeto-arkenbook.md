# ArkenBook — documento de projeto

Data: 2026-12-07
Estado: para construir

Este documento existe para que alguém construa o ArkenBook sem precisar
perguntar nada a ninguém. Onde uma decisão foi tomada, ela está aqui com o
motivo. Onde a decisão é de quem constrói, está dito que é.

> **Decidido pelo dono do produto.** Um revisor leu este documento como se
> fosse construí-lo e apontou cinco pontos que só o dono podia responder.
> Todos respondidos; ficam aqui porque mudam o que se constrói:
>
> 1. **Amostra grátis: três capítulos**, pagos pela plataforma, com marca
>    d'água — seção 12.1. É a única exceção à regra de que a IA é paga pelo
>    cliente.
> 2. **Higgsfield e ElevenLabs entram**, e **sempre com a chave do usuário**.
>    São cinco provedores, não três — seções 12, 13 e 17.
> 3. **Sem prazo e sem time.** O dono constrói sozinho. Não há designer: a
>    seção 15.1 foi reescrita para que uma pessoa consiga fazer os 30 estilos.
> 4. **Controlador: Aurora Coach Consulting**, CNPJ no Brasil — seção 20.2.
> 5. **Os 30 estilos são nossos**, criados do zero, sem usar os nomes nem a
>    identidade do produto de referência — seção 15.1.

---

## 1. O que é e por que existe

O ArkenBook é uma fábrica de eBooks com IA, vendida por assinatura.
O usuário descreve o livro que quer — ou joga dentro o material que já tem —
e recebe um livro escrito, ilustrado, diagramado e pronto para publicar.

A origem é concreta: existe um produto parecido no ar
(`bookpremium.lovable.app`), ele foi usado, e duas coisas incomodaram.

1. **Personalizar é difícil.** O briefing é um campo só, e a partir dali
   não há conversa. O usuário aceita o que vier.
2. **Não dá para confiar no resultado de um livro grande.** Ele gera todos
   os capítulos de uma vez, sem salvar nada no meio e sem que um capítulo
   saiba o que aconteceu no anterior.

O ArkenBook ataca esses dois pontos. Tudo o mais é consequência.

A análise do produto de origem está resumida no anexo A. Ele é de outra
pessoa: serviu de referência do que o mercado entrega hoje, e nada do código
dele foi copiado.

---

## 2. Quem usa, e os dois produtos

São dois clientes do mesmo motor.

**Webapp — usuário normal.** Site em português, inglês e espanhol. Faz tudo
pela tela: descreve, conversa, aprova, baixa.

**Skill do Claude Code — usuário avançado.** Mesmo motor, pela linha de
comando: gera em lote, versiona o livro em git, mexe no CSS dos estilos na
mão, roda num script.

Os dois falam com a mesma API. Isso não é elegância de arquitetura: a API
é um item pedido do produto (K6), e tê-la primeiro faz a skill sair quase
de graça.

---

## 3. Metas

1. Um livro de qualquer tamanho sai inteiro, coerente do primeiro ao último
   capítulo, sem o usuário precisar ficar com a aba aberta.
2. Personalizar é conversar, não preencher formulário.
3. O usuário traz a IA dele. Escolhe o provedor, a chave e o modelo.
4. O que sai serve para publicar de verdade, inclusive na Amazon KDP.
5. Nada se perde. Fechou, trocou de aparelho, deu erro — continua de onde parou.

## 4. Não-metas

- Não hospedamos nem vendemos os livros dos usuários.
- Não somos um editor de texto completo tipo Word. Edição é suficiente para
  corrigir e ajustar, não para diagramar à mão.
- Não cobramos por uso de IA, nem revendemos tokens. A única exceção é a
  amostra de três capítulos (12.1), que é custo de marketing, com teto.
- Não temos modelo de IA próprio.

## 5. Anti-metas — o que faria isso falhar mesmo funcionando

- **Um livro de 40 capítulos em que o personagem muda de nome no capítulo 20.**
  Tecnicamente gerou; é lixo. Coerência não é um extra, é o produto.
- **PDF com o texto virado imagem.** Não dá para selecionar, não dá para
  buscar, pesa, e a Amazon implica. O produto de origem faz isso em parte.
- **Assinatura ilimitada que quebra a conta.** Só fecha porque o custo de IA
  é do cliente. Se um dia a plataforma pagar a IA, o preço muda junto.
- **Chave de API do cliente vazando.** Mata o produto no dia.
- **Mais uma tela de formulário.** Se personalizar continuar chato, não
  construímos nada.

## 6. Restrições

- **Preço:** R$ 29,90 por mês, uso ilimitado. Ilimitado é possível porque a
  IA é paga pelo cliente, na conta dele.
- **Chave do cliente:** o usuário cadastra as próprias chaves — OpenAI,
  Anthropic e Google para texto e imagem, Higgsfield para imagem e ElevenLabs
  para a voz do audiobook. A plataforma não cobra pela IA.
- **Amostra:** três capítulos pagos pela plataforma, uma vez por pessoa, com
  marca d'água (12.1). É a única IA que sai do nosso bolso.
- **Guarda da chave:** como o livro é escrito no servidor (ver seção 7), a
  chave fica guardada no servidor, cifrada. Isso é uma responsabilidade
  jurídica real e aparece na política de privacidade (seção 20).
- **Idiomas:** interface e geração em português, inglês e espanhol.
- **Público brasileiro:** LGPD e Código de Defesa do Consumidor se aplicam
  (seção 20).

---

## 7. Abordagens consideradas

Três decisões de construção foram discutidas e fechadas. Ficam registradas
com o que cada uma custava, porque quem construir vai ser tentado pelas
alternativas.

### 7.1 Onde o livro é escrito

**A) No navegador.** A chave do cliente vai do navegador direto para a IA.
Zero servidor, zero custo de infra, chave nunca sai do aparelho do usuário.
Custo: fechou a aba, perdeu; nada de lote, API, colaboração ou livro grande.

**B) Fila no servidor.** O navegador abre um pedido; o servidor escreve
capítulo a capítulo e grava cada um assim que fecha. ← **escolhida**

Motivo: colaboração (K5), API (K6), lote (K7), trocar de aparelho (I4) e
livro sem teto de capítulos (D3/D4) só existem com B. Com A, cinco itens
pedidos ficam impossíveis.

Preço aceito: a chave do cliente passa a ser guardada no servidor.

### 7.2 Como o PDF é feito

**A) jsPDF desenhando texto na mão.** É o que o produto de origem faz — 84
chamadas de `.text()`, 117 de `setFont`, e html2canvas rasterizando parte do
conteúdo. Controla-se cada coordenada, e por isso controla-se mal: quebra de
página, viúvas e órfãs, hifenização e fonte embutida viram trabalho manual.

**B) HTML + CSS impresso por Chromium headless.** ← **escolhida**

Motivo: os 30 estilos viram 30 folhas de CSS de verdade; sangria, medianiz e
tamanho de papel do KDP são propriedades de `@page`; o texto continua texto
dentro do PDF. É o maior salto de qualidade sobre o produto de origem.

### 7.3 Webapp e skill

**A) Dois produtos separados.** A lógica duplica e diverge.

**B) Um motor com API; webapp e skill são clientes dele.** ← **escolhida**

Motivo: a API já é item do produto (K6). O avançado ganha lote, git e CSS
na mão sem nada feito só para ele.

---

## 8. Arquitetura

```
  Webapp (PT/EN/ES)        Skill do Claude Code
          \                       /
           \                     /
            >---- API ArkenBook ----<
                      |
            +---------+---------+
            |                   |
       Banco de dados      Fila de trabalhos
            |                   |
            |            Trabalhador (worker)
            |                   |
            |         +---------+----------+
            |         |         |          |
            |      Texto     Imagens    Chromium
            |     (IA do     (IA do     (impressão
            |      cliente)   cliente)   do PDF)
            |
     Arquivos (capas, ilustrações, PDFs, EPUBs)
```

**Pilha sugerida:** React + Vite + Tailwind no front; Supabase para banco,
autenticação, arquivos e funções; um worker com Chromium headless
(Playwright) para a impressão. Quem construir pode trocar a pilha, desde que
mantenha: trabalhos em fila com estado por capítulo, arquivos fora do banco,
e um lugar onde Chromium rode.

### 8.1 Tabelas

| Tabela | Guarda |
|---|---|
| `usuarios` | conta, idioma, plano |
| `chaves_ia` | chave cifrada por usuário e provedor; nunca volta para o cliente |
| `livros` | título, autor, idioma, estilo, formato de página, dono |
| `capitulos` | ordem, título, prompt do capítulo, texto, estado, versão |
| `resumo_obra` | resumo corrido e ficha de continuidade do livro (seção 9) |
| `assets` | capas, ilustrações, uploads, mockups |
| `trabalhos` | fila: tipo, livro, estado, progresso, erro, tentativas |
| `versoes` | histórico por capítulo e do livro inteiro |
| `colaboradores` | quem mais pode editar o livro (K5) |
| `assinaturas` | plano, estado do pagamento |
| `estilos` | os 30 estilos e os estilos próprios do usuário |

### 8.2 Estados de um trabalho

`na_fila` → `rodando` → `concluido`
                     ↘ `erro` → (retentativa) → `rodando`
                     ↘ `pausado_pelo_usuario`

O progresso é por capítulo, não por porcentagem inventada: "capítulo 7 de 24".
Erro em um capítulo não derruba o livro — marca aquele capítulo e segue, e o
usuário vê quais falharam e manda refazer só esses.

### 8.3 Guarda das chaves de IA

- Cifradas em repouso com chave mestra que vive fora do banco. Preferência por
  serviço gerenciado de chaves (KMS do provedor de nuvem ou Vault); se não
  houver verba para isso no começo, variável de ambiente só no worker, com a
  troca para KMS marcada como dívida a pagar antes de crescer. A política de
  privacidade só pode afirmar o que estiver valendo de verdade.
- O banco e os arquivos ficam numa região declarada na política de
  privacidade. Escolher antes de subir: migrar região depois é mudança de
  política publicada, não só de infra.
- Depois de salvas, **nunca** voltam para o navegador. A tela mostra só os
  quatro últimos caracteres e um botão de trocar.
- Usadas apenas dentro do worker, no momento da chamada.
- Botão de apagar a chave, que apaga de verdade.
- Cada chamada à IA do cliente fica registrada (provedor, modelo, tokens,
  quando) para o usuário ver o que gastou na conta dele.

### 8.4 Armazenamento, versões e retenção

A IA é paga pelo cliente, mas PDFs, EPUBs, ilustrações, mockups, audiobooks,
todas as versões por capítulo (I3) e os uploads de material (10.3) são custo
nosso, e o plano é ilimitado. Sem política, um usuário sozinho enche o disco.

A política, que vale desde a fase 1 porque define o modelo de dados de
`assets` e `versoes`:

- **Texto nunca é apagado.** É o trabalho do usuário e ocupa quase nada.
- **Arquivo exportado é derivado, não guardado para sempre.** PDF, EPUB e
  DOCX ficam disponíveis por 30 dias depois de gerados; passado isso, o botão
  continua lá e regera em segundos a partir do mesmo conteúdo. Isso tira a
  maior fatia do custo sem o usuário perceber.
- **Imagens são guardadas.** Custaram dinheiro da chave dele para nascer.
- **Versões por capítulo:** as 20 últimas, mais qualquer uma que o usuário
  tenha marcado. As demais somem depois de 90 dias.
- **Material de origem** (PDF, DOCX, áudio enviados): 50 MB por arquivo,
  2 GB por conta. Passou, o usuário escolhe o que apagar.
- **Audiobook** é o item mais pesado: mantido por 30 dias como os outros
  exportados, e regerado sob demanda.
- **Conta cancelada:** nada é apagado por 90 dias; o usuário pode entrar,
  baixar e usar o exportar-projeto (I6). Depois disso, só o texto fica, e os
  arquivos somem. O prazo tem que bater com o que a política de privacidade
  prometer.

Tudo isso aparece numa tela de "espaço usado", e não em letra miúda.

---

## 9. O motor de escrita — o coração do produto

É o que separa o ArkenBook do produto de origem. Leia esta seção duas vezes
antes de construir.

### 9.1 O problema

Um livro de 40 capítulos não cabe no contexto de nenhum modelo junto com o
briefing. Mandar os capítulos anteriores inteiros a cada chamada fica caro e
estoura. Não mandar nada faz o capítulo 20 contradizer o capítulo 3.

### 9.2 A solução

Cada capítulo que fecha alimenta duas coisas que viajam com o livro:

**O resumo corrido.** Um resumo da obra até aqui, reescrito (não concatenado)
a cada capítulo fechado. Tamanho controlado — algo como 400 a 800 palavras.
Conta o que aconteceu e onde a obra está.

**A ficha de continuidade.** Uma estrutura, não um texto. Guarda o que não
pode mudar:

```
personagens:  nome, como é chamado, traços, estado atual
lugares:      nome, descrição curta
termos:       vocabulário próprio da obra e como se escreve
fatos:        afirmações já feitas que os próximos capítulos não podem contradizer
estilo:       decisões de voz já tomadas (pessoa, tempo verbal, tratamento)
pendencias:   coisas prometidas ao leitor e ainda não entregues
```

A ficha é atualizada por uma chamada curta à IA depois de cada capítulo, que
recebe a ficha atual e o capítulo novo, e devolve a ficha atualizada.

### 9.3 O que o capítulo N+1 recebe

1. O briefing global (assunto, público, objetivo, tom, incluir, evitar).
2. O prompt específico do capítulo N+1.
3. O resumo corrido.
4. A ficha de continuidade.
5. O fim do capítulo N — os últimos parágrafos, crus, para emendar o texto
   sem costura visível.
6. O sumário completo da obra, para ele saber o que ainda vem.

O tamanho do que entra fica **constante**, não importa se é o capítulo 3 ou o
capítulo 300. É isso que torna "sem limite de capítulos" (D3) possível de
verdade, e não uma promessa que quebra no meio.

### 9.4 Depois de cada capítulo

1. Grava o capítulo (estado `pronto`, versão nova).
2. Reescreve o resumo corrido.
3. Atualiza a ficha de continuidade.
4. Avisa o front do progresso.
5. Vai para o próximo.

Fechou a aba? O worker continua. Deu erro no capítulo 12? Os 11 estão salvos
e o usuário manda continuar (D7).

### 9.5 Regenerar um capítulo (D9)

Refaz só aquele, com o resumo e a ficha **do momento anterior a ele**.
Depois, avisa o usuário de quais capítulos seguintes podem ter ficado
inconsistentes, e oferece recalcular o resumo dali para a frente.

### 9.6 Não inventar fatos (D10)

Duas chaves no briefing:

- **Modo fiel:** quando há material de origem (seção 10.3), o capítulo só
  pode afirmar o que está no material. O que faltar vira lacuna marcada,
  não invenção.
- **Citar fontes:** quando ligado, cada afirmação factual carrega a origem,
  e sai uma lista de fontes no fim do capítulo ou do livro.

Em livro de ficção as duas ficam desligadas.

### 9.7 Como se prova que o motor funciona

Coerência é o produto, então ela precisa de critério de aceite. Sem isso não
existe "fim da fase 1". Teste automatizado comum não resolve; o desenho é
este, e é entregável da fase 1:

**Conjunto de prova.** Seis briefings fixos, versionados junto com o código:
dois de ficção longa (25+ capítulos, com personagens recorrentes), dois de
não-ficção técnica, um infantil e um a partir de material próprio (10.3).
Sempre os mesmos, para dar para comparar entre versões.

**Checagem automática,** rodada a cada capítulo gerado:

```
nomes:      todo nome próprio no capítulo existe na ficha, ou foi
            adicionado a ela neste capítulo
termos:     vocabulário da obra grafado como está na ficha
fatos:      nenhuma afirmação contradiz a lista de fatos
pendencias: nenhuma pendência atravessa o livro todo sem fechar
estilo:     pessoa e tempo verbal batem com a decisão registrada
tamanho:    capítulo dentro de ±30% do alvo
```

A contradição de fatos é verificada por uma chamada curta de IA que recebe a
lista de fatos e o capítulo novo e responde só o que conflita.

**Revisão humana por amostra.** Em cada livro do conjunto, três capítulos
sorteados mais o último são lidos por uma pessoa, que responde: dá para ler
em seguida ao anterior? Alguém ou algo mudou sem explicação?

**O corte.** A fase 1 só fecha com zero contradições de fato e zero trocas de
nome nos seis livros, e com a revisão humana aprovando. Nome trocado no meio
do livro é a anti-meta declarada na seção 5 — é defeito que impede entrega,
não bug de lista.

---

## 10. Como o usuário pede o livro

Cinco caminhos. Todos desembocam no mesmo lugar: **uma lista de capítulos,
cada um com o seu prompt.** Essa é a moeda do sistema.

### 10.1 Briefing corrido com marcador de capítulo (C1)

O usuário escreve tudo num campo só, em texto corrido, e separa os capítulos
com um marcador. **Não existe um campo por capítulo** — isso foi reclamação
explícita.

Marcadores aceitos: `#CAP1`, `#CAP 1`, `#CAPITULO 1`, `#CHAPTER 1`, `##`,
`---`. Reconhecer todos, sem diferenciar maiúscula de minúscula.

A tela explica o marcador com um exemplo visível ao lado do campo, e mostra
em tempo real o que entendeu: *"12 capítulos detectados"*, com os títulos
listados. O usuário vê o erro antes de gerar, não depois.

Sem marcador nenhum, o texto todo vira o briefing global e a IA propõe o
sumário (10.4).

### 10.2 Formulário guiado (C2)

Campos: assunto, público, objetivo, tom de voz, o que incluir, o que evitar.
Para quem prefere ser conduzido. Alimenta os mesmos campos que a conversa
livre (seção 11) preenche.

### 10.3 Trazer material próprio (C3 e C7)

Este é um pedido explícito e merece pipeline próprio.

O usuário sobe um trabalho acadêmico, uma pesquisa, uma apostila — PDF, DOCX,
TXT, Markdown, link de site ou áudio — e a IA faz **uma etapa extra**: lê o
material e o organiza em formato de livro.

```
1. extrair o texto (PDF/DOCX/TXT/MD; link = raspar; áudio = transcrever)
2. mapear: do que trata, que partes existem, quanto material há de cada
3. propor a estrutura do livro:
   - título e subtítulo
   - lista de capítulos
   - para cada capítulo: um prompt E os trechos do material que o alimentam
4. mostrar ao usuário, que edita, junta, separa, reordena, apaga
5. aprovado → vira a lista de capítulos com prompt, e o motor roda em modo fiel
```

O passo 3 é o que o usuário pediu com todas as letras: *"gerando prompt por
capítulo no final"*. A saída do organizador é exatamente a entrada do motor.

### 10.4 A IA propõe o sumário (C5)

A partir do briefing, a IA devolve a lista de capítulos com um prompt para
cada. O usuário edita antes de qualquer capítulo ser escrito.

### 10.5 Modelo por nicho (C6)

Esqueletos prontos: receitas, curso, infantil, técnico, autoajuda, biografia,
ficção. Cada um já vem com estrutura de capítulos, tom sugerido, estilo visual
combinando e as chaves de modo fiel / citar fontes na posição certa.

---

## 11. Conversa livre na personalização

Esta é a resposta à reclamação principal: *"dificuldade de personalizar, quero
comunicação livre na etapa de personalização"*.

**O desenho:** ao lado dos campos estruturados existe um chat. O usuário fala
em português comum — *"deixa o tom mais informal, tira aquela parte de
estatística e põe um exemplo prático em cada capítulo"* — e o chat **altera os
campos**, mostrando o que mudou.

```
┌──────────────────────────┬────────────────────────────┐
│  O LIVRO                 │  CONVERSA                  │
│                          │                            │
│  Título    [..........]  │  você: deixa o tom mais    │
│  Público   [..........]  │  informal e põe um exemplo │
│  Tom       [..........]  │  prático em cada capítulo  │
│  Incluir   [..........]  │                            │
│  Evitar    [..........]  │  ArkenBook: mudei duas     │
│                          │  coisas —                  │
│  Capítulos               │   · Tom: formal →          │
│   1. ...                 │     conversa de amigo      │
│   2. ...                 │   · Incluir: + um exemplo  │
│   3. ...                 │     prático por capítulo   │
│                          │                            │
│      ← campos piscam     │  Quer que eu mostre como   │
│        ao mudar          │  ficaria o capítulo 1?     │
└──────────────────────────┴────────────────────────────┘
```

Por que assim, e não só um chat: o livro precisa de um estado claro para ser
gerado, salvo, duplicado e repetido. Chat puro perde isso — o usuário não sabe
o que o sistema entendeu. Aqui ele fala livre **e** vê o efeito.

A conversa fica disponível em três momentos: antes de gerar, enquanto gera, e
depois, sobre um capítulo específico.

---

## 12. Provedores de IA e modelos (D1, D2)

Cinco provedores, todos com chave do próprio usuário:

| Provedor | Para quê |
|---|---|
| OpenAI | texto e imagem (GPT Image) |
| Anthropic | texto |
| Google | texto e imagem (Imagen/Gemini) |
| Higgsfield | imagem |
| ElevenLabs | voz do audiobook |

O usuário cadastra a chave de cada um que quiser usar e seleciona **qualquer
modelo que aquela chave alcance**. Nenhum é obrigatório: dá para usar só um de
texto e nunca gerar imagem.

**Listar ao vivo, nunca fixar nomes de modelo no código.** Ao salvar a chave,
chamar o endpoint de modelos do provedor e mostrar o que voltou. Nomes de
modelo mudam o tempo todo; lista fixa envelhece em semanas e faz o produto
parecer abandonado.

Um adaptador por provedor, com a mesma interface para o resto do sistema:

```
listarModelos(chave) -> [modelos]
gerarTexto(chave, modelo, mensagens, opcoes) -> texto
gerarImagem(chave, modelo, prompt, referencias) -> imagem
```

O usuário pode escolher modelos diferentes para tarefas diferentes: um forte
para escrever os capítulos, um barato para resumo e ficha de continuidade.
Isso economiza dinheiro **dele**, e é argumento de venda.

Ao salvar a chave, testar com uma chamada mínima e dizer se funcionou.

### 12.1 A amostra de três capítulos

É a única IA paga pela plataforma, e existe por um motivo de funil: pedir
chave de API antes da pessoa ver qualquer coisa funcionando mata a conversão.
Ela escreve três capítulos, vê o PDF, e aí entende por que vale cadastrar.

**O que a amostra dá**

- Três capítulos de um livro só, escritos com a chave da plataforma.
- Capa gerada. **Sem ilustrações de capítulo** — imagem é o que custa caro;
  texto de três capítulos custa centavos.
- Modelo escolhido por nós, barato e rápido. O usuário não escolhe modelo
  aqui; escolher modelo é o que ele ganha ao assinar.
- Saída só em PDF, com **marca d'água em todas as páginas**: uma faixa
  diagonal clara com "Amostra · ArkenBook" e o rodapé com o convite para
  assinar. Nada de DOCX, EPUB, KDP ou audiobook.

**O que acontece quando ele assina.** O livro da amostra não é jogado fora:
vira o primeiro livro da biblioteca dele, e os três capítulos são regerados
sem marca d'água com a chave e o modelo dele, junto com o resto do livro.
Isso transforma o fim da amostra em começo de uso, em vez de recomeço.

**Impedir que a pessoa faça várias contas.** Esta é a parte difícil, e a
resposta tem três camadas, da mais fraca para a mais forte:

1. **E-mail descartável bloqueado.** Lista de domínios temporários,
   atualizada. Custa nada e corta o atalho mais preguiçoso.
2. **Telefone verificado por SMS.** Um número, uma amostra, para sempre. É a
   trava de verdade: no Brasil, conseguir número novo dá trabalho e custa
   dinheiro — mais do que os três capítulos valem. Guardar o telefone
   cifrado e só como impressão digital (hash), nunca em texto, e declarar
   isso na política de privacidade.
3. **Teto de orçamento do dia, para a amostra inteira.** Um valor máximo que
   a plataforma gasta por dia com amostras, somando todo mundo. Batido o
   teto, a amostra fica indisponível até o dia seguinte, com uma mensagem
   honesta, e quem quiser seguir cadastra a chave.

A camada 3 é a que importa de verdade, e é por isso que esse problema é menos
assustador do que parece: **mesmo que alguém derrote as camadas 1 e 2, o pior
caso é a amostra ficar fora do ar algumas horas — nunca uma fatura
surpresa.** Não é preciso ganhar a guerra contra múltiplas contas; basta pôr
um teto no estrago.

CPF foi considerado e descartado: trava de verdade, mas é dado sensível que
atrai obrigação de LGPD desproporcional a três capítulos grátis.

**Painel do dono:** amostras do dia, custo do dia, conversão de amostra para
assinatura, e um botão de desligar a amostra. Se a conta não fechar, desliga
num clique, sem precisar fazer deploy.

---

## 13. Ilustrações (E1 a E7)

**Modelos:** GPT Image pela API de imagens da OpenAI, Imagen/Gemini pelo
Google, e **Higgsfield**. Nada de DALL·E — foi descartado explicitamente.

Os três com a chave do próprio usuário, como tudo o mais. Higgsfield é
adaptador igual aos outros (seção 12), não um caso especial.

**Imagem de abertura por capítulo (E1).** O usuário pode subir, de uma vez, uma
imagem para cada capítulo, antes de gerar. Tela de upload em lote, com as
imagens casando com a lista de capítulos na ordem, e arrastar para corrigir.

**Mesmo estilo em todas (E3) e mesmo personagem (E4).** Resolvido por uma
**ficha visual** do livro, criada uma vez e colada em todo prompt de imagem:

```
estilo:      técnica, paleta, luz, enquadramento, o que nunca aparece
personagens: nome → descrição física fixa + imagem de referência
```

Onde o provedor aceitar imagem de referência, mandar junto a primeira imagem
aprovada daquele personagem. Onde não aceitar, a descrição fixa segura a
semelhança.

**Subir as próprias (E5), regerar uma só (E6), legenda embaixo (E7).**
Regerar uma imagem nunca mexe nas outras.

---

## 14. Capa e cenas mockup

### 14.1 Capa (F1 a F4)

Três caminhos, e os três precisam existir:

1. **Capa por IA** — título e descrição viram capa.
2. **Capa pronta** — o usuário sobe a arte final, usada como está, **sem o
   sistema escrever nada por cima**.
3. **Arte + texto** — o usuário sobe só a arte e o sistema escreve título,
   subtítulo e autor em cima, com controle de fonte, cor e posição.

O caminho 2 e o 3 são distintos de propósito: foi pedido que sempre dê para
subir a capa 100% pronta **ou** o desenho pronto para receber a escrita.

**Editor de capa estilo Canva (B3), não Photoshop.** Template primeiro, camadas
depois. A4, 300 DPI, réguas e guias, exportação em 4×. Quem abre não deve
precisar saber o que é camada para sair com uma capa boa.

**Capa completa para impressão (F4):** frente + lombada + contracapa numa peça
só. A largura da lombada vem do número de páginas e do tipo de papel —
calcular, não pedir ao usuário.

### 14.2 Criador de cenas mockup

Substitui o visualizador 3D do produto de origem. O objetivo não é folhear o
livro: é **ter imagem para vender o livro**.

Pega a capa pronta e põe em cena: livro na mesa, na mão, na estante, aberto,
empilhado, em tablet, em celular.

Dois caminhos, ambos valem:

- **Cenas prontas** — templates com perspectiva e sombra já definidas; a capa
  entra deformada na perspectiva certa. Rápido, previsível, a capa sai fiel.
- **Cena por IA** — a capa vai como referência e a IA monta o ambiente pedido.
  Mais liberdade, menos fidelidade.

Saída em PNG, com e sem fundo, em tamanho de rede social e de loja.

---

## 15. Layout do miolo e os 30 estilos

### 15.1 Os estilos (G1)

**Trinta estilos nossos, criados do zero.** Não se usa nome nem identidade
visual do produto de referência. O que se aproveita dele é só a observação de
que trinta é um número bom e de que vale cobrir faixas distintas de gosto —
luxo, editorial, técnico, vibrante, suave.

O pedido do dono foi curto e é o critério: **mais bonitos**.

**O problema prático:** não há designer no projeto. Trinta projetos gráficos
feitos um a um é trabalho de meses para uma pessoa, e sai desigual — os cinco
primeiros caprichados e os vinte e cinco últimos repetidos.

**A solução: seis famílias, cinco variações cada.**

Uma família é um desenho de verdade: como o capítulo abre, onde fica o número
da página, como o sumário se organiza, como a imagem encaixa no texto, como a
caixa de destaque aparece. Seis famílias para desenhar com calma:

| Família | Caráter |
|---|---|
| Luxo escuro | fundo profundo, metal, serifa de alto contraste |
| Editorial clássico | papel, serifa de leitura, fio e capitular |
| Técnico sóbrio | sem serifa, grade visível, muito branco |
| Revista | faixa no topo, rodapé curvo, imagem sangrando |
| Vibrante | cor cheia, sem serifa pesada, blocos |
| Suave | pastel, muito ar, entrelinha generosa |

Uma variação troca só **variáveis de CSS**: o par de fontes, a paleta de
quatro cores e a densidade. Não mexe no desenho.

```css
:root {
  --fonte-titulo: "..."; --fonte-corpo: "...";
  --cor-fundo: …; --cor-texto: …; --cor-destaque: …; --cor-apoio: …;
  --escala: 1.25;        /* razão da escala tipográfica */
  --densidade: confortavel;  /* compacta | confortavel | arejada */
}
```

Seis desenhos mais trinta conjuntos de variáveis = trinta estilos, com uma
pessoa só, e sem o vigésimo sair pior que o primeiro. É também o que faz
"paleta própria" (G2) e "fontes escolhidas" (G3) saírem de graça: o usuário
que personaliza está criando a trigésima primeira variação.

**O que torna um estilo bonito**, em itens verificáveis, já que "bonito" não
se cobra de ninguém:

- escala tipográfica com razão fixa, não tamanhos escolhidos a esmo;
- medida de linha entre 60 e 75 caracteres em todos os quatro formatos;
- entrelinha casada com o tamanho do corpo;
- margens generosas, e a de fora maior que a de dentro;
- abertura de capítulo que ocupa a página com intenção, não um título solto;
- no máximo duas famílias de fonte por estilo;
- contraste de texto e fundo aprovado em leitura longa.

**Regra de aceite:** um estilo só entra na lista depois de passar nos quatro
formatos de página (15.2) com um livro de verdade dentro, não com texto de
enchimento. Estilo que só funciona no celular não é estilo, é um caso.

Mais: **paleta própria** (G2), **fontes escolhidas** (G3), **cabeçalho e rodapé
decorativos** (G4) — faixa com o título no topo, rodapé curvo com o número da
página, no estilo revista, como no original —, **sumário, destaques e caixas de
passo a passo** (G7) e **logo do usuário** (G8).

### 15.2 Formato da página (G5, G6)

Quatro formatos, e o tamanho do texto vem junto de cada um, com ajuste fino
em três níveis (pequeno, médio, grande):

| Formato | Para quê | Corpo do texto |
|---|---|---|
| Vertical celular | leitura no telefone — o padrão do original | grande |
| A4 | apostila, material de curso | médio |
| A5 | livro de bolso | médio |
| 6×9" | impressão e KDP | médio |

---

## 16. Como o PDF é impresso

Decidido em 7.2: **HTML + CSS, impresso por Chromium headless**.

O livro vira um HTML único com o CSS do estilo. O Chromium imprime. O texto
continua texto.

O que isso entrega de graça, e que o jeito antigo não entregava:

```css
@page {
  size: 152.4mm 228.6mm;          /* 6x9" */
  margin: 19mm 16mm 19mm 16mm;
  marks: crop;                     /* marcas de corte quando houver sangria */
  bleed: 3.175mm;                  /* 0.125" — exigência da KDP */
}
@page :left  { margin-right: 22mm; }   /* medianiz: a margem interna é maior */
@page :right { margin-left:  22mm; }

h1 { string-set: capitulo content(); }
@top-center  { content: string(capitulo); }   /* título corrente no topo */
@bottom-center { content: counter(page); }    /* número da página */

p { orphans: 3; widows: 3; hyphens: auto; }   /* sem linha solta */
h2 { break-after: avoid; }
.capitulo { break-before: recto; }            /* capítulo abre em página ímpar */
```

**Importante para quem construir:** o Chromium cobre a maior parte disso, mas
não tudo de CSS Paged Media. Verificar `@top-center`/`@bottom-center` e
`string-set` na versão usada; se faltar, resolver com uma passada de
`paged.js` antes de imprimir, ou desenhando cabeçalho e rodapé no próprio
layout de cada página. Decidir isso cedo, porque muda a estrutura do HTML.

**KDP (H4):** medianiz pelo número de páginas conforme a tabela da Amazon,
sangria de 3,175 mm quando houver imagem até a borda, imagens em 300 DPI, sem
transparência, fontes embutidas, e capa separada do miolo. Validar o PDF antes
de oferecer para download.

---

## 17. O que sai no final (H1 a H6)

| Saída | Como |
|---|---|
| **PDF** | Chromium, seção 16 |
| **PDF KDP** | mesmo caminho, com sangria, medianiz e validação |
| **DOCX** | do mesmo HTML; estilos de parágrafo de verdade, não formatação solta |
| **EPUB** | do mesmo HTML; capítulos, sumário navegável, capa, metadados |
| **HTML / Markdown** | o conteúdo cru, para quem quer levar embora |
| **Audiobook** | cada capítulo em voz, com marca de capítulo; M4B ou MP3 por capítulo |

Uma fonte, seis saídas. Se uma saída precisar de conteúdo próprio, algo está
errado no modelo de dados.

Audiobook: a voz é do **ElevenLabs, com a chave do próprio usuário**. Ele
escolhe a voz da conta dele, uma por livro, e a mesma vale para todos os
capítulos. Sem chave de ElevenLabs cadastrada, o botão de audiobook aparece
desativado explicando o porquê — não some, para a pessoa saber que existe.

Audiobook é o item mais caro de TTS que existe num livro longo. Mostrar a
estimativa de custo em caracteres antes de gerar, e deixar gerar capítulo
avulso para a pessoa ouvir antes de mandar o livro inteiro.

---

## 18. Conta, biblioteca e versões (I1 a I6)

O furo do produto de origem: tudo em `localStorage`. Fechou, perdeu.

- **I1 Conta com login** — e-mail e senha, mais entrar com Google.
- **I2 Biblioteca** — todos os livros, com capa, estado e quando mexeu.
- **I3 Histórico de versões** — por capítulo e do livro; dá para ver e voltar.
- **I4 Entre aparelhos** — começa no PC, continua no celular. Sai de graça por
  tudo morar no servidor.
- **I5 Duplicar** — copia o livro inteiro para começar outro parecido.
- **I6 Exportar e importar o projeto** — um arquivo com tudo (texto, imagens,
  estilo, fichas). É a garantia do usuário de que ele não fica preso.

---

## 19. Os sete extras (K1 a K7)

**K1 Traduzir o livro pronto.** Capítulo a capítulo, com a ficha de
continuidade junto para os termos próprios não mudarem na tradução. Nomes
próprios e vocabulário da obra viram glossário fixo. A tradução é um livro
novo ligado ao original, não uma sobrescrita.

*Até onde traduz.* Qualquer idioma que o modelo do usuário escreva — a
limitação não é nossa. Mas os 30 estilos garantem tipografia só para idiomas
de alfabeto latino na fase 2; para os demais (árabe, hebraico, chinês,
japonês, coreano, cirílico, grego) entra um conjunto de fontes de reserva e
o estilo é aplicado no que for possível, com aviso ao usuário. Direita para
esquerda (árabe, hebraico) muda o layout inteiro do miolo e não entra antes
de alguém pedir.

**K2 Coleção com identidade igual.** Vários livros compartilham estilo, paleta,
fontes, modelo de capa e ficha visual. Mudou na coleção, muda em todos. Capa
com volume e numeração.

**K3 Página de vendas do livro.** Gerada a partir do livro: capa, mockups
(14.2), sinopse, sumário, amostra, botão de compra. Endereço próprio do
ArkenBook ou domínio do usuário.

*O botão aponta para fora, e isso é decisão, não limitação.* A não-meta da
seção 4 diz que não vendemos os livros dos usuários. Então o botão leva ao
checkout que o usuário já tem — Amazon, Hotmart, Kiwify, Gumroad, Stripe
dele. A página é estática e a entrega não passa por nós.

Processar a venda nos transformaria em marketplace: split de pagamento, nota
fiscal, estorno, obrigação fiscal do autor e suporte ao leitor final dele.
É outro produto, e um trimestre em vez de uma semana.

**K4 Marca d'água e proteção.** Marca d'água visível com o nome do comprador,
marca invisível, e senha no PDF. Dizer com honestidade o que isso resolve e o
que não resolve: PDF com senha atrasa, não impede.

*De onde vem o nome do comprador,* já que não processamos a venda (K3): o
usuário sobe uma lista de compradores e recebe um PDF marcado por nome, ou
liga um webhook do checkout dele, e cada compra dispara um PDF marcado. Os
dois caminhos existem; o segundo é o que serve a quem vende todo dia.

**K5 Trabalhar junto.** Convidar por e-mail, com papel de editor ou leitor.
Travar o capítulo que alguém está editando. Comentários por capítulo.

*Quem paga quando um convidado gera.* A chave usada é sempre a **do dono do
livro** — o convidado não precisa ter chave, e não há como ele gastar com uma
que não cadastrou. Como isso gasta dinheiro de terceiro, três travas: o dono
liga ou desliga "convidados podem gerar"; cada convidado tem teto de gerações
por mês, definido pelo dono; e o registro de consumo (8.3) grava quem pediu
cada chamada, não só qual livro. Os Termos de Uso precisam dizer isso — hoje
o rascunho da seção 20.2 só fala do custo do titular.

**K6 API.** A mesma API que o webapp e a skill usam, aberta ao assinante com
token próprio. Criar livro, acompanhar, baixar.

*Quem paga.* A chave de IA é a do assinante dono do token. O custo de IA
continua sendo dele, como em todo o resto.

*Trava contra revenda.* Token de API mais lote (K7) sem cota é convite a
alguém vender ArkenBook de marca própria por cima da nossa assinatura de
R$ 29,90. Então: teto de livros por dia por conta pela API, e os Termos
proibindo expor o serviço a terceiros como produto. O teto é generoso e
visível, não escondido — quem usa de verdade nunca encosta nele.

**K7 Gerar em lote.** Uma planilha com uma linha por livro (título, briefing,
estilo, idioma) vira N livros na fila. É o item que mais se beneficia da fila
no servidor, e o mais perigoso de soltar sem limite por conta — ver seção 23.

---

## 20. Landing page e páginas legais

### 20.1 Landing page

A página tem **um** trabalho difícil: explicar que o usuário traz a própria
chave de IA. É o que torna R$ 29,90 ilimitado possível, e é a maior objeção.
Tratar como vantagem, não como letra miúda.

Ordem da página:

1. **Promessa** — o que entra e o que sai, numa frase. Capa de livro de
   verdade ao lado, não ilustração genérica.
2. **Prova** — um livro saindo: briefing, capítulos aparecendo um a um, PDF.
   Vídeo curto ou animação, sem narração.
3. **Por que a sua chave** — três linhas honestas: você paga a IA direto ao
   fornecedor, pelo preço dele; por isso não há limite de livros; e você
   escolhe o modelo. Com um exemplo de custo real de um livro.
4. **As ferramentas** — as sete, cada uma com uma imagem do que ela faz.
5. **O que ninguém mais faz** — o motor de coerência (seção 9), em linguagem
   de gente: *"o capítulo 30 sabe o que aconteceu no capítulo 2"*.
6. **Preço** — R$ 29,90 por mês, uso ilimitado, o que está incluído e o que
   não está (a IA).
7. **Perguntas** — quanto custa a chave na prática, dá para usar sem chave,
   o livro é meu, posso vender, posso cancelar, e os dados.
8. **Chamada final.**

Em português, inglês e espanhol.

### 20.2 Páginas legais

**Isto é estrutura do que precisa estar escrito, não parecer jurídico. Um
advogado tem que revisar antes de vender.** O produto cobra assinatura de
consumidor brasileiro e guarda credencial de terceiro: os dois pontos têm
regra própria.

**Política de Privacidade** — LGPD. Precisa dizer:
- quem é o controlador: **Aurora Coach Consulting**, CNPJ no Brasil (número,
  endereço e e-mail de contato a preencher), e quem é o encarregado de dados;
- que o telefone da amostra (12.1) é guardado como impressão digital para
  impedir contas repetidas, por quanto tempo, e que não é usado para contato;
- que dados são coletados: cadastro, conteúdo dos livros, uploads, chaves de IA;
- **que a chave de API do usuário é guardada cifrada no servidor, por que
  (o livro é escrito no servidor, seção 7.1), para que é usada e como apagar.**
  Este parágrafo não é opcional e não pode estar escondido;
- base legal de cada uso, e por quanto tempo cada coisa fica guardada;
- que o conteúdo é enviado ao provedor de IA escolhido pelo usuário, que fica
  fora do Brasil — transferência internacional, com o nome dos provedores e
  link para a política de cada um;
- os direitos do titular e como exercer;
- o que acontece com os livros quando a conta é encerrada.

**Termos de Uso** — precisa dizer:
- que o livro gerado é do usuário, e que o ArkenBook não reivindica nada;
- que o usuário responde pelo que manda gerar e pelo que publica;
- que o custo da API é do usuário, direto com o fornecedor, e que o ArkenBook
  não controla preço, disponibilidade nem resultado daquele fornecedor;
- que IA erra, e que conteúdo factual é do usuário conferir;
- o que não pode ser gerado;
- o que acontece se a assinatura não for paga.

**Política de Reembolso e Cancelamento** — Código de Defesa do Consumidor:
direito de arrependimento em 7 dias na compra pela internet, como cancelar sem
falar com ninguém, e o que acontece com os livros depois.

**Política de Cookies** — o que é usado, e o aviso.

Todas em português, inglês e espanhol, com a versão em português valendo como
original. Data da última mudança no rodapé, e aviso quando mudar.

### 20.3 Pagamento, inadimplência e cancelamento

A seção 20.2 manda escrever a política; estas são as regras que ela descreve.

**Meio de pagamento.** Público brasileiro: Pix e boleto convertem, e cartão
internacional sozinho perde venda. Recomendação: gateway nacional com
recorrência em Pix e cartão (Mercado Pago, Asaas ou Pagar.me), e cartão
internacional para quem vier de fora. Quem construir decide qual dos três.

**Não pagou.** Sete dias de tolerância com aviso. Depois, a conta vira
**somente leitura**: entra, lê, baixa o que tem e usa o exportar-projeto
(I6); não gera capítulo novo nem exporta formato novo. **Nada é apagado por
inadimplência.** Pagou, volta tudo na hora.

**Cancelou.** Vale até o fim do período pago, depois cai no mesmo somente
leitura. A retenção segue a seção 8.4.

**Arrependimento em 7 dias.** É direito do consumidor e não se discute: o
dinheiro volta. O ponto a resolver é quem gera 30 livros em 6 dias e pede
reembolso. A trava é a de sempre, a da seção 23: teto de trabalhos
simultâneos por conta, que já limita quanto dá para extrair numa semana. Não
inventar regra de reembolso que contrarie o CDC — ela não se sustenta.

---

## 21. A skill do Claude Code

Cliente da mesma API, para o usuário avançado.

```
arkenbook novo "briefing.md" --estilo premium-black-gold --idioma pt
arkenbook de-material tese.pdf        # organizador da seção 10.3
arkenbook sumario                     # ver e editar a lista de capítulos
arkenbook gerar                       # roda, mostra o progresso capítulo a capítulo
arkenbook status                      # acompanha um trabalho que já está rodando
arkenbook capitulo 7 --refazer
arkenbook exportar --pdf --epub --kdp
arkenbook lote livros.csv             # K7
```

O que o avançado ganha e o webapp não dá: o livro em arquivos no disco, para
versionar em git; o CSS do estilo para editar na mão; e tudo roda em script.

**Modo local: fora do escopo, de propósito.** Uma versão sem servidor,
rodando tudo na máquina do usuário, obrigaria o motor, os 30 estilos e a
impressão a virarem um pacote distribuível que funciona offline — decisão de
arquitetura da fase 1, não um extra de fase 4. Ninguém pediu isso, e prometer
sem construir é pior do que não prometer. A skill fala com a API, e só.

Se um dia houver demanda real de quem não aceita a chave em servidor nenhum,
volta como projeto próprio, junto com a pergunta que ele traz: como se
verifica a assinatura num modo em que não há nada nos nossos servidores.

---

## 22. Ordem de construção

Nada foi cortado da lista. **Não há prazo e não há time: o dono constrói
sozinho.** A ordem não é cronograma, é sequência de dependência — o que
precisa existir antes para o próximo passo não ser retrabalho.

Para quem constrói sozinho, a regra de ouro é: só comece a fase seguinte
quando a anterior estiver no ar e usada por alguém, nem que seja por você.

**Fase 1 — o motor.** Conta, chaves de IA cifradas, adaptadores dos cinco
provedores com lista de modelos ao vivo, fila de trabalhos, motor de capítulo
com resumo corrido e ficha de continuidade (seção 9), o conjunto de prova de
coerência (9.7), briefing com marcador de capítulo, conversa livre,
biblioteca, retomar, amostra de três capítulos com marca d'água e trava de
telefone (12.1), e PDF por Chromium com **uma família de estilo completa**
nos quatro formatos. *No fim da fase 1 existe produto vendável.*

Uma família bem feita vende mais do que seis pela metade. As outras cinco
entram na fase 2, uma de cada vez.

**Fase 2 — o livro bonito.** As outras cinco famílias e as trinta variações
(15.1), ilustrações com ficha visual, as três capas, editor estilo Canva,
DOCX e EPUB.

**Fase 3 — publicar.** PDF KDP validado, capa completa com lombada, cenas
mockup, marca d'água, audiobook.

**Fase 4 — escala.** Organizador de material (10.3), modelos por nicho,
tradução, coleção, colaboração, API pública, lote, página de vendas.

Landing page e páginas legais ficam prontas **antes da primeira venda**, não
no fim. Para quem constrói sozinho isso é tentador de empurrar; não empurre.
São a parte que não dá para consertar depois de alguém reclamar.

---

## 23. O que fica a cargo de quem constrói

Decisões que não mudam o produto e não precisam voltar para o dono:

- Pilha exata, nomes de tabela, organização de pastas.
- Como as telas se organizam, desde que a conversa livre fique ao lado dos
  campos (seção 11) e o progresso seja por capítulo.
- Biblioteca de PDF para DOCX e EPUB.
- Se usa `paged.js` ou desenha cabeçalho e rodapé no layout (seção 16).
- Política de retentativa e espera entre chamadas de IA.
- **Teto de segurança por conta.** O plano é ilimitado para o usuário, mas o
  sistema precisa de um limite de trabalhos simultâneos por conta, senão um
  lote de 500 livros derruba a fila de todo mundo. Enfileirar, não recusar.
- Os valores da amostra (12.1): quanto é o teto de gasto do dia e qual o
  modelo barato usado. São números para ajustar com dado real, não decisões
  de produto. Começar conservador e afrouxar.

Como quem constrói é o próprio dono, estas fronteiras valem menos do que num
time — mas valem como lembrete do que **não** merece tempo de pensamento.

## 24. Riscos conhecidos

- **A chave do cliente no servidor** é o maior risco do produto. Vazou,
  acabou. Cifrar, nunca devolver ao cliente, registrar todo acesso, e
  contratar auditoria antes de crescer.
- **Lista de modelos ao vivo** depende de cada provedor manter o endpoint.
  Se um cair, mostrar aviso e deixar o usuário digitar o nome do modelo.
- **Chromium no servidor** come memória. Um processo por trabalho, com teto e
  reciclagem.
- **Modo fiel não é garantia.** Reduz invenção, não elimina. O texto da
  interface não pode prometer o que não entrega.
- **Custo da API surpreende.** Mostrar estimativa antes de gerar e consumo real
  depois. Usuário que toma susto com a fatura cancela.

---

## Anexo A — o produto de referência

`bookpremium.lovable.app`, analisado em 07/12/2026 pelo que entrega
publicamente. É de outra pessoa; nada do código foi copiado.

**Tem:** 8 rotas, 6 ferramentas (criar livro, eBook premium ilustrado, editor
de capa, gerador de capa, correção de texto, formatar conteúdo, visualizador
3D), 30 estilos visuais, até 50 capítulos, PDF vertical para celular.

**É feito de:** React + Vite + react-router com rotas em `#/`, three.js para o
3D, jsPDF com html2canvas para o PDF, docx e JSZip para Word e EPUB, Supabase
só para login, quatro edge functions (`gerar-ebook-premium`, `gerar-capa`,
`generate-illustration-user-ai`, `corrigir-texto-custom`). Modelos
`gpt-4o-mini`, `dall-e-3` e `gemini-2.0-flash`.

**Onde falha, e o ArkenBook responde:**

| Falha dele | Resposta |
|---|---|
| tudo em `localStorage`; fechou, perdeu | conta, biblioteca e fila no servidor (seções 8, 18) |
| gera os capítulos de uma vez, sem salvar no meio | capítulo a capítulo, cada um salvo (seção 9) |
| capítulo não sabe o que houve no anterior | resumo corrido e ficha de continuidade (9.2) |
| briefing num campo só, sem conversa | conversa livre que altera os campos (seção 11) |
| chave de IA em texto no navegador | cifrada no servidor, nunca devolvida (8.3) |
| modelos fixos e velhos | três provedores, modelos listados ao vivo (seção 12) |
| PDF com jsPDF e parte rasterizada | HTML + CSS por Chromium (seção 16) |
| teto de 50 capítulos | sem teto, viável pelo contexto constante (9.3) |
| bundle único de 3 MB; telas lentas | divisão de código por rota |
| sem planos nem pagamento | assinatura de R$ 29,90 (seção 6) |
