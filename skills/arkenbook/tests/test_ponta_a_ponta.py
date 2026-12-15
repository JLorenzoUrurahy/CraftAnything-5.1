"""Um livro de oito capítulos, de ponta a ponta, sem rede: a linha de comando inteira
(novo, escrever, verificar, exportar) com um provedor falso no lugar do provedor real.

O provedor falso precisa ser plausível, senão estes testes não provam nada. Ele devolve
capítulos de prosa com elenco e lugares fixos que voltam ao longo do livro, e uma ficha que
traz só o que cada capítulo acrescentou, como o prompt da ficha pede. O livro passa na
verificação porque é coerente, não porque o falso não escreve nada que se possa conferir.
"""
import json
import re
import shutil
import statistics
import subprocess

import pytest

import arkenbook
import provedores
from conftest import motivo_sem_impressao
from continuidade import carregar_prompt, ler_continuidade, no_idioma
from imprimir import contar_paginas
from livro import carregar
from verificar import verificar

# --- o livro de mentira ---------------------------------------------------------------------

BRIEFING_GLOBAL = (
    "Romance curto e calmo sobre uma arquivista que passa três semanas num povoado de pescadores "
    "catalogando os cadernos de bordo de um farol. Narrador em terceira pessoa, tom sensorial, "
    "diálogos curtos. Evitar sustos gratuitos."
)

ESTILO = {"voz": "terceira pessoa, tom calmo e sensorial", "ritmo": "frases médias e diálogo curto"}

# Os fios soltos do livro. Cada um abre num capítulo e fecha em outro; o último fecha antes do fim.
FIO_PAGINAS = "as páginas de 1987 que sumiram do caderno de bordo"
FIO_FAROL = "quem acende o farol quando Otávio dorme"
FIO_CODIGO = "o código de piscadas da luz-guia, que ninguém sabe ler"
FIO_SALA = "o que Dona Cecília guarda na sala dos fundos"
FIO_CARTA = "a carta sem remetente que veio de Porto Velho"
FIO_SUCESSOR = "quem vai assumir o farol quando Otávio se aposentar"

# Cada capítulo: título, pedido ao modelo, prosa (um parágrafo por item), linha do resumo, e o que
# entra na ficha. Só se usa um nome depois do capítulo em que a ficha o introduz.
CAPITULOS = [
    {
        "titulo": "A chegada",
        "pedido": "Marta chega à Vila das Gaivotas e conhece o trabalho que a espera.",
        "paragrafos": [
            "O ônibus deixou Marta na praça da Vila das Gaivotas pouco depois do meio-dia, quando o "
            "vento do mar já levantava papel e poeira entre os bancos. Ela desceu com uma mala pequena "
            "e uma caixa de luvas brancas, as ferramentas de quem passa a vida entre arquivos, e ficou "
            "parada um instante, olhando as casas baixas pintadas de azul e de cal. Ninguém veio "
            "recebê-la. Uma criança passou correndo com uma pipa, parou diante da forasteira e "
            "perguntou se ela era a moça dos papéis velhos.",
            "— Sou — respondeu Marta, sorrindo. — E você, sabe me dizer onde fica a prefeitura?",
            "— Fica ali, mas hoje está fechada. O prefeito foi pescar.",
            "Assim começava o trabalho que lhe tinham descrito como simples: catalogar, em três "
            "semanas, os cadernos de bordo que a prefeitura guardava desde a fundação do povoado. "
            "Marta tinha experiência com papel mofado, com tinta desbotada e com burocratas, mas "
            "nunca com um lugar onde o prefeito pescava em dia útil. Sentou-se num banco, abriu o "
            "caderninho em que anotava tudo e escreveu a data, o nome da vila e uma pergunta: quanto "
            "tempo levaria até alguém aparecer?",
            "Levou quarenta minutos. A secretária da prefeitura chegou apressada, pedindo desculpas, "
            "e conduziu Marta por uma escada estreita até uma sala fresca, cheia de prateleiras de "
            "madeira escura. Os cadernos estavam ali, em fileiras de lombadas rachadas, cada uma com "
            "um ano riscado a lápis. Marta passou o dedo pelas lombadas, uma a uma, até que a mão "
            "parou. Entre 1986 e 1988 faltava um volume, e o caderno de 1987, o único que havia, "
            "parecia mais fino do que devia.",
            "— Sempre foi assim — disse a secretária, sem olhar. — Ninguém lembra de ter visto mais.",
            "Marta não respondeu. Calçou as luvas, abriu o caderno na primeira página e começou a "
            "contar as folhas, devagar, como quem conta os degraus de uma casa que ainda não conhece.",
        ],
        "resumo": "Marta chega à Vila das Gaivotas para catalogar os cadernos de bordo da prefeitura em "
                  "três semanas. Encontra o prefeito ausente, uma sala de arquivo bem guardada e, "
                  "logo na primeira tarde, um caderno de 1987 mais fino do que deveria.",
        "fatos": ["Marta tem três semanas para catalogar os cadernos de bordo da prefeitura."],
        "personagens": {"Marta": "arquivista de poucas palavras, metódica, anota tudo num caderninho"},
        "lugares": {"Vila das Gaivotas": "povoado de pescadores de casas baixas, azuis e brancas"},
        "termos": {},
        "abre": [FIO_PAGINAS],
        "fecha": [],
    },
    {
        "titulo": "O faroleiro",
        "pedido": "Marta visita o farol e conhece Otávio, que cuida dele há quarenta anos.",
        "paragrafos": [
            "Na manhã seguinte Marta subiu a estrada de pedra que levava ao Farol do Norte, onde "
            "guardavam, diziam, os cadernos mais antigos. A subida era longa e o vento batia de lado, "
            "obrigando-a a segurar a caixa de luvas contra o peito. No alto, a torre branca parecia "
            "menor do que de longe, remendada de tinta nova sobre tinta velha. Na porta, um homem "
            "magro, de boné desbotado, consertava uma rede com os dedos tortos de quem a vida inteira "
            "fez nós.",
            "— A senhora é da prefeitura? — perguntou ele, sem levantar a cabeça.",
            "— Sou arquivista. Procuro os cadernos antigos do farol.",
            "— Então procura o Otávio. Sou eu. Entre, mas cuidado com o degrau.",
            "Dentro, o farol cheirava a óleo, sal e café requentado. Otávio explicou, com a paciência "
            "de quem repete uma história muitas vezes, que cuidava da torre havia quarenta anos e que "
            "dormia pouco, porque o sono de faroleiro nunca é inteiro. Mostrou a escada em espiral, "
            "a lente enorme sob a cúpula e a pequena mesa onde, todas as noites, anotava a hora em "
            "que a luz era acesa. Marta olhou as anotações e notou algo curioso: a letra de cada "
            "noite era a mesma, mas a tinta, às vezes, era de outra cor.",
            "— O senhor acende a luz toda noite? — perguntou.",
            "Marta subiu atrás dele os cento e doze degraus, contando baixinho, porque contar a acalmava. No topo, a lente girava devagar sob a cúpula, e a vila inteira, vista de lá, parecia um brinquedo largado na areia. Otávio tocou o vidro com a ponta dos dedos, como quem faz um carinho num animal velho, e disse que aquela peça valia mais do que a torre e o faroleiro juntos.",
            "Otávio demorou a responder. Ajeitou o boné, olhou para o mar pela janelinha e disse que "
            "sim, que acendia, claro que acendia, e que a conversa merecia um café.",
        ],
        "resumo": "No Farol do Norte, Marta conhece Otávio, faroleiro há quarenta anos, de sono leve e "
                  "respostas lentas. Ele mostra a torre e o livro das noites, mas Marta repara que a "
                  "tinta das anotações muda, e que Otávio evita dizer quem acende a luz.",
        "fatos": ["Otávio cuida do Farol do Norte há quarenta anos e dorme pouco."],
        "personagens": {"Otávio": "faroleiro magro, de boné desbotado, fala devagar e evita certas perguntas"},
        "lugares": {"Farol do Norte": "torre branca remendada de tinta, no alto da estrada de pedra"},
        "termos": {},
        "abre": [FIO_FAROL],
        "fecha": [],
    },
    {
        "titulo": "A luz que pisca",
        "pedido": "Marta vê a luz do farol piscar num padrão estranho e ouve falar da luz-guia.",
        "paragrafos": [
            "Marta ficou na vila além do que previa, e naquela noite, da janela da pensão, viu o farol "
            "acender. Primeiro veio o feixe longo e firme, varrendo o mar como sempre. Depois, quando "
            "devia seguir o ritmo de rotina, a luz falhou duas vezes, ficou escura por um instante e "
            "piscou três vezes seguidas, curtas, como alguém batendo numa porta. Ela contou as "
            "piscadas, escreveu no caderninho e esperou. Dez minutos depois, o padrão se repetiu "
            "exatamente igual.",
            "Na manhã seguinte, no café da praça, perguntou ao dono se aquilo era normal.",
            "— Ah, a luz-guia — disse ele, enxugando um copo. — Todo mundo aqui conhece. É o jeito "
            "antigo do farol falar com os barcos.",
            "— Falar o quê?",
            "— Isso ninguém sabe mais. Meu avô sabia. Quando a luz-guia piscava, os pescadores ficavam "
            "em terra ou voltavam depressa. Hoje os barcos têm rádio e ninguém presta atenção.",
            "Marta pensou no livro das noites, nas tintas de cores diferentes, na hesitação de Otávio. "
            "Havia um padrão, e padrões, para ela, eram como fios soltos numa meada: bastava puxar com "
            "cuidado. Pediu um café, abriu o caderninho sobre a mesa e começou a desenhar as piscadas "
            "como pontos e traços, tentando adivinhar se havia ali uma mensagem ou apenas um defeito "
            "elétrico que a vila, por sentimento, aprendera a chamar de tradição.",
            "O dia seguiu sem pressa. Marta voltou ao arquivo, mas não conseguia se concentrar nas lombadas: a cada hora, olhava o relógio e pensava na janela da pensão, no feixe que varria o mar, nos três toques curtos que ninguém sabia traduzir. Sentia a mesma inquietação doce de quando uma palavra fica na ponta da língua e se recusa a sair.",
            "Quando levantou a cabeça, Otávio estava parado na porta do café, olhando para ela e para "
            "o desenho. Não disse nada, mas sua expressão era a de quem, depois de muito tempo, vê "
            "alguém começar a ler o que ele nunca contou.",
        ],
        "resumo": "Da pensão, Marta vê o farol piscar num padrão estranho, repetido a cada dez minutos. "
                  "O dono do café explica que é a luz-guia, uma linguagem antiga entre o farol e os "
                  "barcos que ninguém lê mais. Marta anota as piscadas, e Otávio a observa de longe.",
        "fatos": ["A luz-guia pisca três vezes curtas a cada dez minutos."],
        "personagens": {},
        "lugares": {},
        "termos": {"luz-guia": "o código antigo de piscadas com que o farol avisava os barcos"},
        "abre": [FIO_CODIGO],
        "fecha": [],
    },
    {
        "titulo": "A sala dos fundos",
        "pedido": "Marta conhece Dona Cecília, dona da pensão, e descobre a sala trancada.",
        "paragrafos": [
            "A pensão onde Marta dormia pertencia a Dona Cecília, uma senhora pequena e firme, que "
            "usava o mesmo avental azul todos os dias e conhecia a vida de cada morador da vila "
            "sem nunca ter perguntado nada a ninguém. Servia o café às seis em ponto, regava os "
            "vasos de samambaia às sete e, às oito, trancava com chave uma porta no fim do "
            "corredor. Marta reparava nisso toda manhã, como reparava em tudo, mas esperou uma "
            "semana para dizer qualquer coisa.",
            "— A senhora guarda papéis lá dentro? — perguntou, afinal, enquanto secavam a louça.",
            "— Guardo muita coisa. É uma sala velha, de cada coisa um pouco.",
            "— Eu cuido de papéis velhos. Se precisar de ajuda para organizar...",
            "— Não precisa. Aquilo é assunto da família.",
            "Dona Cecília disse isso sem aspereza, mas com uma firmeza que encerrava o assunto. "
            "Marta fez que sim, pôs a louça no armário e não insistiu. Aprendera, em tantos "
            "arquivos, que há segredos que se abrem com chave e segredos que se abrem com tempo, "
            "e que os segundos são menos barulhentos. À tarde, subiu outra vez ao Farol do Norte, "
            "onde Otávio a esperava com o caderno de 1986 aberto sobre a mesa, como quem finalmente "
            "decidira ajudar.",
            "Marta aprendera a medir um lugar pelo que ele cala. Na Vila das Gaivotas calavam-se os nomes de quem partira, as datas de quem morrera e o motivo de certas portas fechadas. Ninguém mentia, e isso era o mais estranho: bastava mudar de assunto, falar do tempo ou da pesca, e o silêncio se fechava sobre a pergunta como a maré sobre uma pegada.",
            "— Esse aqui está completo — disse ele. — Quem sabe o outro ainda aparece.",
            "Marta ouviu a frase com atenção. Ninguém tinha dito que o caderno de 1987 estava "
            "incompleto, e ela guardara essa dúvida só para si.",
        ],
        "resumo": "Marta se acerta com Dona Cecília, dona da pensão, que tranca todas as manhãs a sala "
                  "dos fundos e diz que ali há só assunto de família. Marta decide esperar. No farol, "
                  "Otávio deixa escapar que sabe do caderno de 1987, de que ela nunca falara.",
        "fatos": ["Dona Cecília tranca a sala dos fundos da pensão às oito da manhã."],
        "personagens": {"Dona Cecília": "dona da pensão, pequena e firme, avental azul, guarda a sala dos fundos"},
        "lugares": {},
        "termos": {},
        "abre": [FIO_SALA],
        "fecha": [],
    },
    {
        "titulo": "O porto",
        "pedido": "Marta vai a Porto Velho em busca do caderno que falta e volta com uma carta.",
        "paragrafos": [
            "Porto Velho ficava a duas horas de ônibus, pela estrada da costa, e Marta foi até lá "
            "numa quinta-feira de chuva fina, com a intenção de consultar o arquivo da capitania. "
            "A cidade era maior que a vila e menos amável: ruas largas, guindastes parados, gente "
            "com pressa sob guarda-chuvas pretos. O prédio da capitania tinha cheiro de cola e "
            "de pedra molhada, e o funcionário que a atendeu, um rapaz de óculos, ouviu o pedido "
            "como se ouvisse uma piada.",
            "— Cadernos de 1987? De Gaivotas? — repetiu ele. — A senhora tem o número do protocolo?",
            "— Não tenho. Tenho só a certeza de que existiu um caderno completo.",
            "— Então vai ter que esperar.",
            "Marta esperou quatro horas, lendo o próprio caderninho, até que o rapaz voltou "
            "com uma pasta amarelada e um ar contrariado. Havia, sim, uma cópia do caderno de "
            "1987, enviada para o arquivo da capitania por exigência de um inspetor, e nela "
            "estavam todas as páginas, inclusive as que faltavam na vila. Marta fotografou "
            "folha por folha, com as mãos firmes, e só então percebeu que, ao fundo da pasta, "
            "havia um envelope fechado, sem selo, com o nome de Otávio escrito a lápis.",
            "— Isso não é meu — disse o rapaz. — Chegou há uns meses, para ser entregue lá. "
            "Ninguém foi buscar.",
            "A viagem de volta foi lenta. O ônibus parou duas vezes para deixar passar um rebanho, e Marta, com o nariz colado no vidro molhado, repassou o que sabia: um caderno copiado em segredo, um inspetor que ninguém lembrava, e agora um envelope sem selo. Cada peça pesava pouco sozinha. Juntas, formavam o desenho de uma história que a vila inteira parecia conhecer pela metade.",
            "Marta guardou o envelope na bolsa, agradeceu e voltou para o ônibus, sentindo o peso "
            "do papel contra o quadril durante todo o caminho de volta.",
        ],
        "resumo": "Em Porto Velho, depois de quatro horas de espera, Marta encontra na capitania a cópia "
                  "completa do caderno de 1987, com as páginas que faltavam na vila. No fundo da pasta "
                  "há um envelope sem selo, com o nome de Otávio, que ela leva consigo.",
        "fatos": ["A capitania de Porto Velho guarda uma cópia completa do caderno de 1987."],
        "personagens": {},
        "lugares": {"Porto Velho": "cidade de guindastes e chuva fina, a duas horas de ônibus da vila"},
        "termos": {},
        "abre": [FIO_CARTA],
        "fecha": [FIO_PAGINAS],
    },
    {
        "titulo": "A maré cinza",
        "pedido": "Marta lê as páginas de 1987, decifra a luz-guia e descobre quem acende o farol.",
        "paragrafos": [
            "Marta leu as páginas fotografadas numa só noite, na mesa da pensão, com a luz baixa "
            "para não acordar Dona Cecília. O caderno de 1987 contava um inverno difícil. Em "
            "março, três barcos tinham saído pela manhã e, à tarde, uma névoa densa descera "
            "sobre o mar, tão cinza que os pescadores a chamaram de maré cinza e passaram a "
            "temê-la. O faroleiro daquele ano, pai de Otávio, anotara cada piscada da luz-guia "
            "e o que ela queria dizer: três curtas, volte já; duas longas, fique em terra.",
            "A conta fechou na hora. O padrão que piscava a cada dez minutos era o aviso de "
            "maré cinza, o mais antigo de todos, e só se repetia quando o barômetro do farol "
            "caía. Marta pegou o caderninho, riscou as dúvidas uma por uma e escreveu embaixo, "
            "com a letra firme de quem acerta: não é defeito, é previsão.",
            "Na manhã seguinte contou tudo a Otávio, que a ouviu sentado, de mãos juntas, e "
            "depois confessou, quase num sussurro, o que ninguém sabia.",
            "— Eu durmo, Marta. Faz anos. Cansei de lutar contra isso. Acordo de manhã e a luz "
            "já apagou, o livro está preenchido, a tinta é de outra caneta. Acho que me levanto "
            "no sono e faço tudo certo, como meu pai fazia.",
            "— O senhor acende o farol dormindo — disse ela, devagar.",
            "— É o único jeito que meu corpo conhece. Tenho vergonha de contar. Um faroleiro que "
            "dorme não deveria ser faroleiro.",
            "Ficaram em silêncio por um tempo, ouvindo o vento mexer nas vidraças. Marta lembrou-se dos cadernos, de tantas noites anotadas com a mesma letra e tintas diferentes, e entendeu que o livro das noites era, sem querer, o diário de um homem que nunca tinha confessado a ninguém o próprio cansaço, e que o confiara, de olhos fechados, ao papel.",
            "Marta pensou em responder, mas calou. Na janela, a luz-guia começava a piscar, "
            "como se confirmasse a história, e ela achou que, naquela noite, nem o mar "
            "precisava de explicação.",
        ],
        "resumo": "Nas páginas de 1987, Marta lê a história da maré cinza e aprende o código da "
                  "luz-guia: o padrão que pisca a cada dez minutos é o aviso de maré cinza, "
                  "acionado quando o barômetro cai. Otávio confessa que acende o farol dormindo, "
                  "como o pai fazia.",
        "fatos": ["A luz-guia avisa da maré cinza quando o barômetro do farol cai.",
                  "Otávio acende o farol sonâmbulo, como o pai fazia."],
        "personagens": {},
        "lugares": {},
        "termos": {"maré cinza": "névoa densa que desce sobre o mar, o pior aviso da luz-guia"},
        "abre": [],
        "fecha": [FIO_FAROL, FIO_CODIGO],
    },
    {
        "titulo": "A carta",
        "pedido": "Marta entrega a carta a Otávio e Dona Cecília abre a sala dos fundos.",
        "paragrafos": [
            "A carta ficou três dias na bolsa de Marta, até ela decidir que guardar o que "
            "não era seu também era um modo de mentir. Entregou-a a Otávio ao entardecer, "
            "no alto do farol, e ele a abriu sem pressa, com o canivete. Leu duas vezes, "
            "dobrou, tornou a ler. Quando levantou os olhos, estavam úmidos, mas não "
            "de tristeza.",
            "— É do meu irmão — disse. — O que foi embora faz trinta anos. Escreve que "
            "está vivo, que mora no sul, que quer voltar para ver o mar.",
            "— Por que a carta veio parar em Porto Velho?",
            "— Porque ele não sabia onde eu estava. Meu irmão nunca soube escrever endereço.",
            "No mesmo dia, de volta à pensão, Marta encontrou a sala dos fundos aberta. "
            "Dona Cecília estava sentada num banquinho, com o avental azul no colo e uma "
            "caixa de sapatos entre os joelhos. Fez sinal para que Marta entrasse. Dentro "
            "da caixa havia cartas, dezenas de cartas, todas endereçadas a Otávio e todas "
            "interceptadas pela própria Dona Cecília ao longo de anos, por medo de que "
            "ele partisse atrás do irmão e deixasse o farol sem luz.",
            "— Fui egoísta — disse ela. — Pensei na vila, não nele. Agora que a senhora "
            "descobriu tudo, acho que está na hora de contar.",
            "A caixa era mais pesada do que parecia. Marta leu três cartas ao acaso, sem abrir as demais, e em todas encontrou a mesma letra inclinada e o mesmo pedido: que Otávio escrevesse de volta, que dissesse se ainda tinha o relógio do pai, que contasse como andava o mar. Eram cartas simples, e foi a simplicidade delas que a deixou sem palavras diante de Dona Cecília.",
            "Marta apertou a mão da velha, sem dizer nada. Lá fora, ao longe, o farol "
            "acendia sozinho, e a luz, pela primeira vez em muito tempo, pareceu a ela "
            "apenas uma luz.",
            "Restava saber quem a acenderia quando Otávio, enfim, fosse ver o irmão.",
        ],
        "resumo": "Marta entrega a carta a Otávio, que a reconhece como do irmão distante. Na pensão, "
                  "Dona Cecília abre a sala dos fundos e confessa guardar as cartas do irmão que "
                  "interceptou durante anos, por medo de perder o faroleiro. Resta saber quem manterá "
                  "o farol aceso.",
        "fatos": ["A carta de Porto Velho era do irmão de Otávio, que mora no sul.",
                  "Dona Cecília interceptou por anos as cartas do irmão de Otávio."],
        "personagens": {},
        "lugares": {},
        "termos": {},
        "abre": [FIO_SUCESSOR],
        "fecha": [FIO_SALA, FIO_CARTA],
    },
    {
        "titulo": "O último caderno",
        "pedido": "Marta termina o catálogo e deixa a vila; o farol ganha um novo guardião.",
        "paragrafos": [
            "As três semanas terminaram sem que Marta percebesse, e o catálogo, enfim, estava "
            "pronto: oitenta e dois cadernos descritos, numerados e embalados em papel neutro, "
            "com o de 1987 completo no meio da fileira, as páginas da capitania coladas "
            "com cuidado nos lugares certos. Ela passou a última tarde na sala da prefeitura "
            "relendo as fichas, apagando um erro de data aqui, acrescentando uma nota ali, "
            "com a calma de quem fecha uma casa onde foi feliz.",
            "À noite, subiu ao Farol do Norte para se despedir. Otávio a esperava na porta, "
            "de mala feita, com o boné novo que Dona Cecília lhe dera. Ao lado dele, um "
            "menino de uns doze anos segurava, orgulhoso, um caderno de capa azul.",
            "— Este é o Tiago — disse Otávio. — Foi ele quem me perguntou sobre a luz-guia "
            "no primeiro dia. Vai aprender o ofício comigo antes de eu viajar.",
            "Marta reconheceu o menino da pipa, o mesmo que a recebera na praça. Sorriu, "
            "agachou-se e examinou o caderno que ele trazia: na primeira folha, com letra "
            "ainda torta, estava escrito o nome da torre, a data e a pergunta que ela "
            "mesma fizera ao chegar.",
            "Desceram juntos até a beira da água, onde Otávio quis mostrar a Marta o lugar exato em que seu pai costumava sentar para ouvir a maré. Era uma pedra lisa, gasta pelo uso, e o menino sentou nela com a naturalidade de quem já a conhecia. Marta pensou que os lugares também guardam cadernos, e que eles se escrevem sozinhos, a cada vez que alguém se senta.",
            "— Quanto tempo vai levar até alguém aparecer? — leu ela, em voz alta.",
            "— Já apareceu — respondeu o menino.",
            "Marta riu, abraçou os dois e desceu a estrada de pedra sob o vento. Na praça, "
            "o ônibus já esperava. Quando olhou para trás, a luz-guia piscou três vezes, "
            "curtas, e ela soube, sem precisar do caderninho, o que o farol queria dizer: "
            "volte quando quiser.",
        ],
        "resumo": "Marta termina o catálogo dos oitenta e dois cadernos, com o de 1987 completo, e "
                  "vai se despedir no farol. Otávio, de partida para ver o irmão, deixa o ofício ao "
                  "menino Tiago, e a luz-guia se despede dela com um recado simples.",
        "fatos": ["O catálogo ficou com oitenta e dois cadernos, o de 1987 completo.",
                  "Tiago, o menino da pipa, vai assumir o farol depois de Otávio."],
        "personagens": {"Tiago": "menino de doze anos, curioso, aprendiz de faroleiro"},
        "lugares": {},
        "termos": {},
        "abre": [],
        "fecha": [FIO_SUCESSOR],
    },
]

# Visão geral que abre todo resumo corrido: dá ao resumo o corpo de um resumo de verdade (de 400 a
# 800 palavras) desde o primeiro capítulo; as linhas de cada capítulo vêm depois.
RESUMO_PREMISSA = (
    "Este livro é um romance curto e calmo, narrado em terceira pessoa, sobre uma arquivista "
    "chamada Marta, mulher de poucas palavras e método rigoroso, que anota tudo num caderninho "
    "e confia mais nos papéis do que nas pessoas. Ela é contratada para passar três semanas "
    "num povoado de pescadores, catalogando os cadernos de bordo que a prefeitura guarda desde "
    "a fundação do lugar. O trabalho, descrito como simples, vai aos poucos revelando que um "
    "arquivo nunca é só papel: cada lombada rachada guarda uma decisão, um silêncio ou um "
    "medo que alguém preferiu não registrar.\n\n"
    "O cenário é uma vila de casas baixas, azuis e brancas, à beira de um mar que muda de "
    "humor depressa. O vento é um personagem constante: levanta poeira nas praças, bate de "
    "lado nas subidas e obriga todos a segurar o que carregam. O ritmo do livro acompanha esse "
    "vento, com capítulos de tamanho parecido, frases de comprimento médio e diálogos curtos, "
    "quase sempre trocados em cozinhas, escadas e portas entreabertas. A voz da narradora é "
    "sensorial: cheiro de óleo e sal, de cola e pedra molhada, de café requentado.\n\n"
    "Três ideias organizam a história. A primeira é a da memória incompleta: há sempre uma "
    "folha que falta, e quem a esconde raramente age por maldade, quase sempre por cuidado "
    "mal pensado. A segunda é a da linguagem esquecida: os moradores guardam costumes cujo "
    "sentido já perderam, e basta alguém de fora prestar atenção para que o costume volte a "
    "falar. A terceira é a do ofício que passa de mão em mão: o que sustenta a vila não é uma "
    "pessoa, mas a corrente de quem aprende com quem.\n\n"
    "A cada capítulo, a ficha de continuidade deve crescer sem se contradizer: nomes, lugares "
    "e termos inventados seguem sempre a mesma grafia, os fatos já estabelecidos não são "
    "desmentidos e todo fio solto aberto no começo é fechado antes das últimas páginas. O "
    "resumo abaixo acompanha o livro capítulo por capítulo, sempre na ordem em que os "
    "acontecimentos foram escritos, para que o capítulo seguinte saiba o que já foi dito, "
    "o que ficou prometido e o que o leitor já conhece, sem repetir cenas nem contrariar o "
    "que veio antes.\n\n"
)


def _paragrafos(numero: int) -> list[str]:
    return CAPITULOS[numero - 1]["paragrafos"]


def texto_do_capitulo(numero: int, renomear: tuple[str, str] | None = None) -> str:
    texto = "\n\n".join(_paragrafos(numero))
    if renomear:
        texto = texto.replace(*renomear)
    return texto


def resumo_ate(numero: int) -> str:
    linhas = " ".join(CAPITULOS[n]["resumo"] for n in range(numero))
    return RESUMO_PREMISSA + linhas


def _briefing_do_livro() -> str:
    partes = [BRIEFING_GLOBAL]
    for n, cap in enumerate(CAPITULOS, start=1):
        partes.append(f"#CAP{n} {cap['titulo']}\n{cap['pedido']}")
    return "\n\n".join(partes) + "\n"


# --- o provedor falso -----------------------------------------------------------------------

class ProvedorFalso:
    """Faz o papel do modelo. Reconhece os três tipos de pedido que o motor faz, pelo que o motor
    realmente manda (os prompts de referencias/prompts.md e o formato das mensagens), e falha alto
    diante de qualquer outro.

    - capítulo: duas mensagens; a do sistema começa em "BRIEFING DO LIVRO" e a do usuário em
      'Escreva o capítulo N, "título".';
    - resumo: o sistema é o prompt "resumo" e o usuário começa em "RESUMO ATUAL";
    - ficha: o sistema é o prompt "ficha" e o usuário começa em "FICHA ATUAL".

    `renomear=(capitulo, de, para)` troca um nome na prosa de um capítulo, sem avisar a ficha.
    """

    def __init__(self, falhar_no_capitulo=None, renomear=None):
        self.chamadas = []                 # (tipo, numero_do_capitulo, mensagens)
        self.falhar_no_capitulo = falhar_no_capitulo
        self.renomear = renomear
        self._numero_do_texto = {}         # texto devolvido -> capítulo, para reconhecer o que volta

    def listar_modelos(self):
        return ["modelo-falso"]

    # -- reconhecimento --
    def _tipo(self, mensagens):
        if (len(mensagens) == 2 and mensagens[0]["texto"].startswith("BRIEFING DO LIVRO")
                and mensagens[1]["texto"].startswith("Escreva o capítulo ")):
            return "capitulo"
        if (len(mensagens) == 2 and mensagens[0]["texto"] == no_idioma(carregar_prompt("resumo"), "pt")
                and mensagens[1]["texto"].startswith("RESUMO ATUAL\n")):
            return "resumo"
        if (len(mensagens) == 2 and mensagens[0]["texto"] == no_idioma(carregar_prompt("ficha"), "pt")
                and mensagens[1]["texto"].startswith("FICHA ATUAL\n")):
            return "ficha"
        raise AssertionError(f"pedido que o provedor falso não reconhece: {str(mensagens)[:300]}")

    def _capitulo_novo(self, mensagens):
        """Número do capítulo cujo texto vem depois de 'CAPÍTULO NOVO' (resumo e ficha)."""
        _, _, texto = mensagens[1]["texto"].partition("\n\nCAPÍTULO NOVO\n")
        assert texto in self._numero_do_texto, "o motor mandou um texto que este provedor não escreveu"
        return self._numero_do_texto[texto], texto

    # -- respostas --
    def gerar(self, modelo, mensagens, max_tokens):
        tipo = self._tipo(mensagens)
        if tipo == "capitulo":
            return self._capitulo(mensagens)
        numero, _ = self._capitulo_novo(mensagens)
        self.chamadas.append((tipo, numero, mensagens))
        return self._resumo(numero) if tipo == "resumo" else self._ficha(numero, mensagens)

    def _capitulo(self, mensagens):
        achado = re.match(r'Escreva o capítulo (\d+), "(.+)"\.', mensagens[1]["texto"])
        assert achado, mensagens[1]["texto"][:200]
        numero, titulo = int(achado.group(1)), achado.group(2)
        assert CAPITULOS[numero - 1]["titulo"] == titulo, "o motor pediu um título que o livro não tem"
        self.chamadas.append(("capitulo", numero, mensagens))
        if numero == self.falhar_no_capitulo:
            raise provedores.FalhaDoProvedor("429: limite de uso do provedor")
        renomear = None
        if self.renomear and self.renomear[0] == numero:
            renomear = self.renomear[1:]
        texto = texto_do_capitulo(numero, renomear)
        self._numero_do_texto[texto] = numero
        return texto

    def _resumo(self, numero):
        return resumo_ate(numero)

    def _ficha(self, numero, mensagens):
        """Devolve, como o prompt da ficha pede, só o que este capítulo trouxe, mais a lista completa
        das pendências que seguem abertas: as anteriores, menos as fechadas, mais as novas."""
        cabecalho = mensagens[1]["texto"].partition("\n\nCAPÍTULO NOVO\n")[0]
        anterior = json.loads(cabecalho.removeprefix("FICHA ATUAL\n"))
        cap = CAPITULOS[numero - 1]
        for fio in cap["fecha"]:
            assert fio in anterior["pendencias"], f"o capítulo {numero} fecha um fio que não estava aberto"
        diferenca = {
            "personagens": cap["personagens"],
            "lugares": cap["lugares"],
            "termos": cap["termos"],
            "fatos": cap["fatos"],
            "pendencias": [p for p in anterior["pendencias"] if p not in cap["fecha"]] + cap["abre"],
        }
        if numero == 1:
            diferenca["estilo"] = ESTILO
        return json.dumps(diferenca, ensure_ascii=False, indent=2)

    # -- o que os testes perguntam --
    def pedidos(self, tipo):
        return [(n, m) for t, n, m in self.chamadas if t == tipo]

    def capitulos_pedidos(self):
        return [n for n, _ in self.pedidos("capitulo")]


# --- apoio para dirigir a linha de comando --------------------------------------------------

def rodar(*args):
    """Chama o main do arkenbook.py como um usuário chamaria e devolve o código de saída."""
    try:
        return arkenbook.main([str(a) for a in args])
    except SystemExit as saida:
        return saida.code


def usar_provedor(monkeypatch, falso):
    monkeypatch.setattr(provedores, "criar", lambda nome: falso)


def criar_livro(pasta, formato="celular"):
    briefing = pasta.parent / f"{pasta.name}-briefing.md"
    briefing.write_text(_briefing_do_livro(), encoding="utf-8")
    codigo = rodar("novo", pasta, "--briefing", briefing, "--titulo", "A luz das Gaivotas",
                   "--autor", "Ana Souza", "--formato", formato)
    assert codigo == 0
    return pasta


def escrever_livro_inteiro(pasta, falso, monkeypatch):
    usar_provedor(monkeypatch, falso)
    return rodar("escrever", pasta, "--provedor", "openai", "--modelo", "modelo-falso")


def tem_pdftotext():
    return shutil.which("pdftotext") is not None


def texto_do_pdf(pdf, *, layout=False):
    comando = ["pdftotext", *(["-layout"] if layout else []), str(pdf), "-"]
    resultado = subprocess.run(comando, capture_output=True, text=True, check=True, timeout=60)
    return resultado.stdout


@pytest.fixture(scope="module")
def livro_pronto(tmp_path_factory):
    """O livro de oito capítulos, escrito e exportado uma vez para o módulo todo."""
    pasta = tmp_path_factory.mktemp("livro-6x9") / "livro"
    falso = ProvedorFalso()
    with pytest.MonkeyPatch.context() as mp:
        criar_livro(pasta, formato="6x9")
        assert escrever_livro_inteiro(pasta, falso, mp) == 0
    if motivo_sem_impressao() is None:   # sem Chromium, os testes que leem o PDF são pulados
        assert rodar("exportar", pasta, "--pdf") == 0
    return pasta, falso


# --- os três testes do brief ----------------------------------------------------------------

@pytest.mark.pdf
def test_oito_capitulos_viram_um_pdf(livro_pronto):
    pasta, _ = livro_pronto
    livro = carregar(pasta)
    assert len(livro.capitulos) == 8
    assert all(c.estado == "pronto" and c.texto.strip() for c in livro.capitulos)
    assert (pasta / "livro.pdf").read_bytes().startswith(b"%PDF-")


def test_a_ficha_acumulou_ao_longo_do_livro(livro_pronto):
    pasta, falso = livro_pronto
    ficha = json.loads((pasta / "continuidade.json").read_text(encoding="utf-8"))["ficha"]
    assert len(ficha["fatos"]) >= 8
    # acumulou de verdade, um pedido de cada vez: a ficha de cada chamada tinha um fato a mais
    fatos_antes = [len(json.loads(m[1]["texto"].partition("\n\nCAPÍTULO NOVO\n")[0]
                                  .removeprefix("FICHA ATUAL\n"))["fatos"])
                   for _, m in falso.pedidos("ficha")]
    assert fatos_antes == sorted(fatos_antes) and fatos_antes[0] == 0 and fatos_antes[-1] >= 7
    assert {"Marta", "Otávio", "Dona Cecília", "Tiago"} <= set(ficha["personagens"])
    assert {"Vila das Gaivotas", "Farol do Norte", "Porto Velho"} <= set(ficha["lugares"])
    assert {"luz-guia", "maré cinza"} <= set(ficha["termos"])


def test_o_livro_gerado_passa_na_verificacao_de_coerencia(livro_pronto, capsys):
    pasta, _ = livro_pronto
    ficha, resumo = ler_continuidade(pasta)
    assert verificar(carregar(pasta), ficha) == []
    assert verificar(carregar(pasta), ficha, resumo) == []
    capsys.readouterr()
    assert rodar("verificar", pasta) == 0
    assert "passou na verificação" in capsys.readouterr().out


# --- o provedor falso é plausível -----------------------------------------------------------

def test_o_livro_do_provedor_falso_e_um_livro_de_verdade(livro_pronto):
    pasta, falso = livro_pronto
    livro = carregar(pasta)
    contagens = [len(c.texto.split()) for c in livro.capitulos]
    assert min(contagens) >= 300, contagens
    mediana = statistics.median(contagens)
    assert all(0.7 * mediana <= n <= 1.3 * mediana for n in contagens), contagens
    todo = " ".join(c.texto for c in livro.capitulos)
    assert "luz-guia" in todo and "—" in todo
    # o elenco volta ao longo dos capítulos
    assert sum("Marta" in c.texto for c in livro.capitulos) == 8
    assert sum("Otávio" in c.texto for c in livro.capitulos) >= 5
    # o resumo ficou no tamanho pedido em todas as chamadas, e o do fim é o último que o falso deu
    resumos = [resumo_ate(n) for n in range(1, 9)]
    assert all(400 <= len(r.split()) <= 800 for r in resumos), [len(r.split()) for r in resumos]
    assert ler_continuidade(pasta)[1] == resumos[-1]
    # três pedidos por capítulo, na ordem em que o motor os faz
    assert [t for t, _, _ in falso.chamadas] == ["capitulo", "resumo", "ficha"] * 8


def test_o_motor_entrega_ao_modelo_o_que_o_livro_ja_tem(livro_pronto):
    """A continuidade chega ao pedido de cada capítulo: sumário, resumo, ficha e a cauda do anterior."""
    pasta, falso = livro_pronto
    for numero, mensagens in falso.pedidos("capitulo"):
        sistema = mensagens[0]["texto"]
        assert "SUMÁRIO DA OBRA" in sistema and "O último caderno" in sistema
        if numero == 1:
            assert "(ainda não há resumo)" in sistema
            assert "FINAL DO CAPÍTULO ANTERIOR" not in sistema
            continue
        anterior = " ".join(texto_do_capitulo(numero - 1).split()[-12:])
        assert anterior in " ".join(sistema.split())
        assert resumo_ate(numero - 1)[:200] in sistema
        assert "Marta" in sistema   # a ficha do capítulo anterior já tinha a protagonista


def test_os_fios_soltos_abrem_e_fecham_ao_longo_do_livro(livro_pronto):
    """A lista de pendências do modelo substitui a anterior: os fios fechados saem, o livro acaba sem nenhum."""
    pasta, falso = livro_pronto
    abertas_depois_de = {}
    for numero, mensagens in falso.pedidos("ficha"):
        cabecalho = mensagens[1]["texto"].partition("\n\nCAPÍTULO NOVO\n")[0].removeprefix("FICHA ATUAL\n")
        abertas_depois_de[numero - 1] = json.loads(cabecalho)["pendencias"]   # o que a ficha trazia antes
    final = json.loads((pasta / "continuidade.json").read_text(encoding="utf-8"))["ficha"]["pendencias"]
    abertas_depois_de[8] = final
    assert abertas_depois_de[0] == []
    assert abertas_depois_de[4] == [FIO_PAGINAS, FIO_FAROL, FIO_CODIGO, FIO_SALA]
    assert FIO_PAGINAS not in abertas_depois_de[5] and FIO_CARTA in abertas_depois_de[5]
    assert abertas_depois_de[6] == [FIO_SALA, FIO_CARTA]
    assert abertas_depois_de[7] == [FIO_SUCESSOR]
    assert final == []


# --- a verificação tem dentes neste mesmo livro ----------------------------------------------

def test_um_personagem_renomeado_no_meio_de_um_capitulo_e_pego(tmp_path, monkeypatch, capsys):
    pasta = criar_livro(tmp_path / "livro")
    # A ficha do falso não sabe da troca: como se o modelo tivesse escrito "Marina" no capítulo 4
    # sem registrar. Em todo o capítulo, "Marta" aparece no meio de frases.
    falso = ProvedorFalso(renomear=(4, "Marta", "Marina"))
    assert "Marta" in texto_do_capitulo(4)
    assert escrever_livro_inteiro(pasta, falso, monkeypatch) == 0
    capsys.readouterr()
    assert rodar("verificar", pasta) == 3
    saida = capsys.readouterr().out
    assert "Capítulo 4:" in saida and '"Marina" lembra "Marta"' in saida   # nome-parecido-com-a-ficha
    assert "Capítulo 1:" not in saida   # só o capítulo trocado é apontado
    assert "Nomes que não estão na ficha" not in saida   # e não é uma simples observação


# --- queda e retomada ------------------------------------------------------------------------

def test_queda_no_capitulo_5_e_retomada_sem_pagar_de_novo(tmp_path, monkeypatch, capsys):
    pasta = criar_livro(tmp_path / "livro")

    caiu = ProvedorFalso(falhar_no_capitulo=5)
    assert escrever_livro_inteiro(pasta, caiu, monkeypatch) == 1
    capsys.readouterr()
    livro = carregar(pasta)
    assert [c.estado for c in livro.capitulos] == ["pronto"] * 4 + ["erro"] + ["pendente"] * 3
    assert all(c.texto == texto_do_capitulo(c.numero) for c in livro.capitulos[:4])
    assert "429: limite de uso do provedor" in livro.capitulos[4].erro
    assert caiu.capitulos_pedidos() == [1, 2, 3, 4, 5]

    assert rodar("status", pasta) == 0
    assert "429: limite de uso do provedor" in capsys.readouterr().out

    retomada = ProvedorFalso()
    assert escrever_livro_inteiro(pasta, retomada, monkeypatch) == 0
    assert retomada.capitulos_pedidos() == [5, 6, 7, 8]     # nenhum dos capítulos 1 a 4 foi pedido de novo
    assert all(n >= 5 for _, n, _ in retomada.chamadas)
    livro = carregar(pasta)
    assert all(c.estado == "pronto" and c.erro == "" for c in livro.capitulos)
    # a retomada continuou com a continuidade do disco: o livro fechou coerente
    assert rodar("verificar", pasta) == 0


# --- o PDF do livro principal ---------------------------------------------------------------

@pytest.mark.pdf
def test_o_pdf_tem_paginas_de_um_livro(livro_pronto):
    pasta, _ = livro_pronto
    pdf = pasta / "livro.pdf"
    assert pdf.read_bytes().startswith(b"%PDF-")
    assert contar_paginas(pdf) > 8     # capa, sumário e oito capítulos


@pytest.mark.pdf
@pytest.mark.skipif(not tem_pdftotext(), reason="pdftotext (poppler-utils) não está instalado")
def test_todos_os_titulos_aparecem_no_texto_do_pdf(livro_pronto):
    pasta, _ = livro_pronto
    texto = " ".join(texto_do_pdf(pasta / "livro.pdf").split()).casefold()
    for capitulo in CAPITULOS:
        # no sumário e no cabeçalho do capítulo; a caixa alta do estilo não conta
        assert texto.count(capitulo["titulo"].casefold()) >= 2, capitulo["titulo"]
    assert "a luz das gaivotas" in texto and "ana souza" in texto


# --- a linha real, medida no PDF impresso ----------------------------------------------------

PAGINAS_DE_CORPO_MINIMO = 12      # só páginas com ao menos 12 linhas entram: capa e sumário ficam de fora
FRACAO_DE_LINHA_CHEIA = 0.8


def medianas_de_linha_cheia(texto_layout: str) -> float:
    """Mediana, em caracteres, das linhas cheias do corpo do texto no PDF impresso.

    Linha cheia: linha não vazia (sem os espaços das pontas) com ao menos 80% do comprimento da
    linha mais longa da sua página. Isso deixa de fora títulos, números de página e a última linha
    de cada parágrafo, que são mais curtos que a coluna. Só contam páginas com 12 linhas ou mais."""
    comprimentos = []
    for pagina in texto_layout.split("\f"):
        linhas = [len(linha.strip()) for linha in pagina.splitlines() if linha.strip()]
        if len(linhas) < PAGINAS_DE_CORPO_MINIMO:
            continue
        mais_longa = max(linhas)
        comprimentos += [n for n in linhas if n >= FRACAO_DE_LINHA_CHEIA * mais_longa]
    assert comprimentos, "nenhuma linha de corpo encontrada no PDF"
    return statistics.median(comprimentos)


FAIXAS = {"celular": (30, 48), "a4": (55, 80), "a5": (55, 80), "6x9": (55, 80)}


@pytest.fixture(scope="module", params=list(FAIXAS))
def pdf_do_formato(request, tmp_path_factory):
    formato = request.param
    pasta = tmp_path_factory.mktemp(f"livro-{formato}") / "livro"
    with pytest.MonkeyPatch.context() as mp:
        criar_livro(pasta, formato=formato)
        assert escrever_livro_inteiro(pasta, ProvedorFalso(), mp) == 0
    assert rodar("exportar", pasta, "--pdf") == 0
    return formato, pasta / "livro.pdf"


@pytest.mark.pdf
@pytest.mark.skipif(not tem_pdftotext(), reason="pdftotext (poppler-utils) não está instalado")
def test_a_linha_impressa_tem_a_medida_do_formato(pdf_do_formato):
    formato, pdf = pdf_do_formato
    mediana = medianas_de_linha_cheia(texto_do_pdf(pdf, layout=True))
    minimo, maximo = FAIXAS[formato]
    assert minimo <= mediana <= maximo, f"{formato}: mediana de {mediana} caracteres, faixa {minimo}-{maximo}"


# --- o capítulo bagunçado que um modelo de verdade devolve ---------------------------------------

CAPITULO_BAGUNCADO = """# Capítulo 1: A massa

Claro! Aqui está o capítulo:

## A massa básica
A manteiga precisa estar mole.

### Ingredientes

- 200 g de farinha
- 3 ovos
- 1 xícara de açúcar

1. Bata a manteiga.
2. Junte os ovos.

> Dica: nunca abra o forno antes de 20 minutos.

---

Use o forno a 180 graus. ***Importante*** e *itálico*.

* * *

Linha um do poema
Linha dois do poema
"""


class ProvedorBaguncado:
    def gerar(self, modelo, mensagens, max_tokens):
        texto = mensagens[-1]["texto"]
        if texto.startswith("RESUMO ATUAL"):
            return "Resumo."
        if texto.startswith("FICHA ATUAL"):
            return "{}"
        return CAPITULO_BAGUNCADO


@pytest.mark.pdf
@pytest.mark.skipif(not tem_pdftotext(), reason="pdftotext (poppler-utils) não está instalado")
def test_capitulo_com_markdown_baguncado_vira_pagina_de_livro(tmp_path, monkeypatch):
    pasta = tmp_path / "livro"
    briefing = tmp_path / "b.md"
    briefing.write_text("Livro de bolos.\n#CAP1 A massa\nExplique a massa.\n", encoding="utf-8")
    assert rodar("novo", pasta, "--briefing", briefing, "--titulo", "Bolos", "--autor", "Ana") == 0
    usar_provedor(monkeypatch, ProvedorBaguncado())
    assert rodar("escrever", pasta, "--provedor", "openai", "--modelo", "m") == 0
    assert rodar("exportar", pasta, "--pdf") == 0
    texto = texto_do_pdf(pasta / "livro.pdf")
    linhas = [linha.strip() for linha in texto.splitlines() if linha.strip()]
    assert "#" not in texto
    assert not any(l.startswith("- ") or l.startswith(">") for l in linhas), linhas
    for item in ("200 g de farinha", "3 ovos", "1 xícara de açúcar", "Bata a manteiga.", "Junte os ovos."):
        assert sum(item in l for l in linhas) == 1, item
    assert not any("farinha" in l and "ovos" in l for l in linhas)
    assert not any("Bata a manteiga" in l and "Junte" in l for l in linhas)
    assert "Capítulo 1: A massa" not in texto   # o título repetido do alto saiu
