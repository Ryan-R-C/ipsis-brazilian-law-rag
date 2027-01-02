# Questões de produto — Ipsis (RAG jurídico com autovalidação de citações)

> Cópia do documento de decisões de produto, feita em 30/11/2026. A especificação que o código implementa é [regras-de-negocio.md](regras-de-negocio.md); quando os dois divergirem, valem as regras.

30/11/2026

## Resumo

O produto é um assistente de pesquisa jurídica com RAG que, antes de mostrar a resposta, extrai cada citação de lei, confere o dispositivo na fonte oficial e corrige ou sinaliza o que estiver errado. Nove decisões precisam de resposta antes do código (próxima seção); as demais podem ser fechadas durante o MVP.

O problema já tem custo no Brasil: o [TJSC aplicou multa por litigância de má-fé em fevereiro de 2025](https://www.tjsc.jus.br/pt/web/imprensa/-/tjsc-multa-autor-de-recurso-por-jurisprudencia-falsa-gerada-por-ia) em um recurso com jurisprudência e doutrina inexistentes geradas por IA, e há [casos semelhantes no TRF3 e no TRF4 em 2025](https://turivius.com/portal/advogados-multados-uso-inteligencia-artificial/), um deles com norma inexistente.

Cada pergunta traz o motivo e uma sugestão para o MVP. Quando decidir, troque a sugestão pela decisão.

## As decisões que destravam o início

Com estas nove respostas já dá para começar; a coluna Detalhes aponta para as perguntas das seções seguintes.

| # | Decisão | Sugestão para o MVP | Detalhes | Status |
| --- | --- | --- | --- | --- |
| 1 | Peça de portfólio ou produto com usuários reais? | Apenas portfólio, sem usuários reais. | OBJ-1, OBJ-4 | Decidida |
| 2 | Quem é o usuário principal? | Advogados e estudantes de Direito, que sabem ler um artigo e julgar uma correção. | USR-1, USR-2 | Decidida |
| 3 | Qual o recorte de legislação? | Só federal, lista fechada de 10 diplomas: CF/88, CC, CPC/2015, CP, CPP, CLT, CDC, CTN, ECA e LGPD. | ESC-1 a ESC-3 | Decidida |
| 4 | Jurisprudência entra? | Não. Súmulas do STF e do STJ são a primeira extensão. | ESC-4 | Decidida |
| 5 | Quais erros o MVP detecta? | Os tipos verificáveis por regra (T1 a T7 e T9); afirmação sem suporte (T8) como experimento medido. | ERR-1, ERR-2 | Decidida |
| 6 | Corrigir sozinho ou só sinalizar? | Corrigir só com candidato único e checagem determinística; nos demais casos, sinalizar e mostrar candidatos. | COR-1, COR-2 | Decidida |
| 7 | Qual a entrada do validador? | Dois modos sobre o mesmo validador: perguntar ao RAG e colar texto de qualquer LLM. | UX-1 | Decidida |
| 8 | Qual texto vale: o de hoje ou o da data dos fatos? | Só o vigente na data da base, com essa data visível na interface. | ESC-7, ESC-10 | Decidida |
| 9 | Como saber se funcionou? | Conjunto de teste rotulado antes do código; meta principal: correções indevidas próximas de zero. | AVA-1 a AVA-3 | Decidida |

## Objetivo do projeto e portfólio

O objetivo define o tamanho de tudo: um projeto de portfólio precisa de um recorte pequeno e de um número que prove que funciona.

| ID | Pergunta | Por que importa | Sugestão para o MVP |
| --- | --- | --- | --- |
| OBJ-1 | O objetivo é aprender, chamar a atenção de recrutadores ou validar um negócio? | Define quanto investir em UX, infraestrutura e cobertura jurídica. | Portfólio com padrão de produto; validação de negócio fica de fora. |
| OBJ-2 | Quem vai avaliar o portfólio: recrutador técnico, de produto ou de lawtech? | Muda o que destacar: arquitetura e avaliação, decisões de produto ou domínio jurídico. | README que sirva aos três, com um resumo de 1 minuto no topo. |
| OBJ-3 | Qual é o prazo e quantas horas por semana você tem? | Dez diplomas cabem em semanas; a legislação federal inteira, não. | Fixar uma data para a demo e cortar escopo até caber nela. |
| OBJ-4 | Qual frase-manchete você quer poder dizer no fim? | A avaliação precisa produzir exatamente esse número. | "O validador detecta X% das citações erradas e corrige Y% sem introduzir nenhum erro novo." |
| OBJ-5 | A demo será pública, em vídeo ou só no repositório? | Demo aberta tem custo de LLM e risco de abuso; vídeo não tem. | Demo pública com limite de uso e um vídeo de 2 minutos como reserva. |
| OBJ-6 | O código será aberto? Com qual licença? | Afeta o reuso de bibliotecas e o que pode ser publicado. | Código aberto (MIT ou Apache-2.0) e um script que reconstrói a base a partir das fontes oficiais. |
| OBJ-7 | Interface e documentação em português, inglês ou ambos? | O produto é para o Direito brasileiro, mas o portfólio pode mirar vagas fora. | Interface em português; README bilíngue. |

## Usuário e problema

A sugestão é mirar quem já sabe ler um artigo de lei, porque é esse usuário que consegue aceitar ou recusar uma correção com segurança.

| ID | Pergunta | Por que importa | Sugestão para o MVP |
| --- | --- | --- | --- |
| USR-1 | Quem é o usuário principal: advogado, estudante, servidor público ou cidadão leigo? | Define linguagem, nível de confiança esperado e riscos; o leigo tende a tomar a resposta como conselho. | Advogado e estudante de Direito. |
| USR-2 | Em que momento do trabalho ele usa o produto: pesquisa inicial, redação ou revisão antes de protocolar? | Pesquisa pede respostas; revisão pede um verificador de texto pronto. | Revisão antes de protocolar como caso principal; pesquisa como secundário. |
| USR-3 | Como ele resolve isso hoje? | Mostra o concorrente real: conferência manual no Planalto, vade mecum ou ferramentas pagas. | Conversar com 3 a 5 advogados ou estudantes antes de fechar o MVP. |
| USR-4 | Qual dor pesa mais: o tempo gasto conferindo ou o risco de protocolar uma citação errada? | Tempo pede velocidade e automação; risco pede transparência e rastreabilidade. | Risco. Proposta de valor: nenhuma citação sem fonte conferida. |
| USR-5 | O usuário prefere que a ferramenta corrija sozinha ou que mostre a fonte e deixe a decisão com ele? | Define o comportamento padrão da correção (seção de correção). | Mostrar a fonte e sugerir; corrigir sozinha só em casos inequívocos. |
| USR-6 | Se leigos puderem usar, como o produto evita parecer consultoria jurídica? | Consultoria jurídica é atividade privativa da advocacia (Lei 8.906/1994, art. 1º, II). | Posicionar como ferramenta de pesquisa e verificação, não de orientação para casos concretos. |
| USR-7 | Uso individual ou por escritório, com vários usuários e histórico compartilhado? | Equipe traz login, permissões e dados de clientes para o escopo. | Individual e sem login no MVP. |

## Escopo jurídico e fontes oficiais

Só dá para afirmar que um artigo não existe se a base tiver o diploma inteiro, vindo de fonte oficial: por isso o recorte precisa ser fechado.

| ID | Pergunta | Por que importa | Sugestão para o MVP |
| --- | --- | --- | --- |
| ESC-1 | Só legislação federal, ou também estadual e municipal? | Fontes estaduais e municipais são heterogêneas, e muitas não têm texto compilado confiável. | Só federal. |
| ESC-2 | Quais tipos de norma: Constituição, leis, decretos-lei, medidas provisórias, decretos, resoluções? | CLT, Código Penal e CPP são decretos-lei: um filtro "só leis" os deixaria de fora. | Constituição, leis complementares, leis ordinárias e decretos-lei. |
| ESC-3 | Quais diplomas entram no MVP? | A lista fechada é o que permite dizer "este artigo não existe" com segurança. | CF/88, CC, CPC/2015, CP, CPP, CLT, CDC, CTN, ECA e LGPD. |
| ESC-4 | Jurisprudência e súmulas entram? | A maior parte dos casos de sanção envolve precedentes inventados, mas validar jurisprudência exige outra base e outra lógica. | Fora do MVP; súmulas do STF e do STJ como primeira extensão. |
| ESC-5 | Qual fonte é a verdade e qual é a reserva? | Fontes oficiais podem divergir em redação e em data de atualização (tabela abaixo). | Uma fonte canônica por diploma, registrada na base com a data de coleta. |
| ESC-6 | Até que nível validar: artigo, parágrafo, inciso, alínea, item? | Cada nível exige parsing mais fino da estrutura do texto. | Todos os níveis, se o parser estrutural der conta; senão, até inciso. |
| ESC-7 | Validar contra o texto vigente hoje ou contra o vigente na data dos fatos? | Casos tratam de fatos passados, e um artigo pode ter mudado de redação desde então. | Só o texto vigente, com aviso quando o dispositivo foi alterado recentemente. |
| ESC-8 | Como tratar dispositivos revogados, vetados ou declarados inconstitucionais? | Citar um artigo revogado é um erro diferente de citar um inexistente. | Guardar o status de cada dispositivo e mostrar "revogado por…" em vez de "não encontrado". |
| ESC-9 | Como reconhecer apelidos e abreviações ("Lei Maria da Penha", "CDC", "NCPC")? | Usuários e LLMs raramente escrevem o número completo da lei. | Dicionário manual de apelidos para os diplomas do MVP. |
| ESC-10 | Com que frequência a base é atualizada, e como o usuário sabe a data? | Uma lei nova pode deixar a base errada sem aviso. | Atualização semanal por script e data da base visível na interface. |
| ESC-11 | Incluir diplomas revogados que os LLMs confundem com os atuais, como CPC/1973 e CC/1916? | Sem eles, não dá para diagnosticar "esse número é do código antigo". | Sim, marcados como revogados e usados só para diagnóstico. |

Fontes oficiais candidatas (tabela de 30/11/2026; o resultado dos testes vem logo depois):

| Fonte | O que oferece | Ponto de atenção |
| --- | --- | --- |
| Planalto | Texto compilado das leis federais, referência usual na prática | HTML sem estrutura padronizada; parsing frágil |
| [normas.leg.br (Senado)](https://www25.senado.leg.br/web/atividade/legislacao/legislacao-federal) | Compilação estruturada do CC, do CPC e das leis a partir de 2019, com histórico por dispositivo e anotações de alteração, regulamentação e controle de constitucionalidade | Diplomas anteriores a 2019 têm compilação manual; acesso programático não confirmado |
| [LexML](https://www12.senado.leg.br/dados-abertos/legislativo/legislacao/acervo-do-portal-lexml) | API de busca no padrão SRU, com resposta em XML; URN LexML como identificador de normas | Confirmar se o texto integral dos dispositivos vem pela API ou só metadados |
| [Dados abertos do Senado](https://www12.senado.leg.br/dados-abertos/legislativo/legislacao) | Normas jurídicas federais, com pesquisa por tipo, número e ano | Verificar formato do texto e limites de requisição |

**Resultado (01 a 03/12/2026), registrado nas RN e em `docs/memoria/`:**

- **normas.leg.br:** a API pública responde com a árvore e as versões de cada dispositivo. Ela é a fonte canônica de CF, CC, CPC e LGPD.
- **Planalto:** recusa conexão a partir da nuvem. Os outros seis diplomas e os dois de diagnóstico (CPC/1973 e CC/1916) vêm do HTML compilado, baixado pelo usuário no navegador e versionado no repositório com o hash de cada arquivo.
- **LexML:** a busca SRU fica atrás de verificação anti-robô. O resolvedor de URN responde e serve para a existência da norma (T1) e para a data da norma alteradora (RN-107).
- **Câmara:** a compilação está atrasada em relação à árvore do normas.leg.br, e ficou de fora.

## O que conta como citação errada

"Citação errada" precisa virar uma lista fechada de tipos, porque cada tipo pede um verificador e uma correção diferentes. A proposta abaixo é o ponto de partida; o conjunto de teste deve ter exemplos de cada tipo.

| Tipo | Exemplo | Como verificar | No MVP? |
| --- | --- | --- | --- |
| T1 · Diploma inexistente | "Lei 99.999/2023" | Buscar número e ano na base | Detecta |
| T2 · Dispositivo inexistente | "art. 2.100 do Código Civil" (o CC vai até o art. 2.046) | Buscar o dispositivo dentro do diploma | Detecta e sugere candidato |
| T3 · Número trocado | Atribuir ao art. 186 do CC o dever de indenizar, que está no art. 927 | Comparar a afirmação com o artigo citado e com os que podem sustentá-la | Detecta e sugere candidato |
| T4 · Diploma trocado | Número de artigo do CPC/1973 citado como se fosse do CPC/2015 | Procurar o trecho citado em diplomas correlatos, inclusive revogados | Detecta e corrige |
| T5 · Texto citado divergente | Trecho entre aspas que não bate com a redação oficial | Comparação textual tolerante a pontuação e espaços | Detecta e corrige |
| T6 · Dispositivo revogado ou alterado | Citar a redação antiga de um artigo que mudou | Status e data da última alteração do dispositivo | Detecta |
| T7 · Hierarquia errada | "art. 5º, § LXXVIII, da CF", quando LXXVIII é inciso | Validar a estrutura do dispositivo | Detecta e corrige |
| T8 · Afirmação sem suporte | O artigo existe, mas não diz o que a resposta afirma | Juiz semântico (LLM ou modelo de inferência) | Experimento medido |
| T9 · Referência ambígua | "art. 5º da Lei de Licitações": Lei 8.666/1993 ou Lei 14.133/2021? | Dicionário de apelidos e contexto da resposta | Sinaliza e pede esclarecimento |

| ID | Pergunta | Por que importa | Sugestão para o MVP |
| --- | --- | --- | --- |
| ERR-1 | Quais tipos o MVP detecta e quais corrige? | Define o escopo do validador e a composição do conjunto de teste. | Como na última coluna da tabela acima. |
| ERR-2 | A validação semântica (T8) pode ser probabilística? | É o erro mais perigoso e o único sem verificação determinística. | Sim, mas exibida como "possível divergência", nunca como "conferida". |
| ERR-3 | Como mostrar a confiança ao usuário? | Um selo binário esconde a diferença entre "o artigo existe" e "o artigo sustenta o argumento". | Quatro estados por citação: conferida, corrigida, divergente e fora da base. |
| ERR-4 | Citações sem número ("conforme o Código Civil") entram na validação? | São comuns e não têm dispositivo para conferir. | Não; contar quantas aparecem e mostrar como "referência genérica". |

## Comportamento de correção

O pior resultado não é deixar passar um erro, é "corrigir" uma citação certa para uma errada; o desenho da correção deve tornar isso quase impossível.

| ID | Pergunta | Por que importa | Sugestão para o MVP |
| --- | --- | --- | --- |
| COR-1 | Quando corrigir automaticamente e quando só sinalizar? | Uma correção automática errada destrói a confiança no produto. | Corrigir só com candidato único e checagem determinística; sinalizar o resto. |
| COR-2 | A correção aparece no próprio texto ou ao lado dele? | Trocar em silêncio esconde que a resposta original estava errada. | Original riscado, correção ao lado e link para o dispositivo oficial. |
| COR-3 | Sem dispositivo correto, o que fazer com a afirmação: remover, manter com alerta ou regenerar a resposta? | Remover pode quebrar o argumento; manter pode enganar. | Modo pergunta: regenerar uma vez com o erro como feedback. Modo texto colado: só alertar. |
| COR-4 | Quantas tentativas de regeneração? | Cada tentativa soma custo e latência. | Uma. |
| COR-5 | E se o artigo correto não sustentar o argumento da resposta? | Corrigir só o número gera uma resposta certa na forma e errada no conteúdo. | Marcar como divergente e explicar; nunca corrigir em silêncio. |
| COR-6 | Como diferenciar "incorreta" de "fora da base"? | Tratar o desconhecido como erro gera alarme falso; tratar como certo gera falsa segurança. | Estado próprio "fora da base", em cinza, com aviso. |
| COR-7 | O usuário pode aceitar, recusar ou reportar uma correção? | O retorno do usuário vira dado de avaliação. | Botões de aceitar e reportar; reportes guardados sem o texto do usuário. |

## Experiência e interface

O usuário precisa ver o estado de cada citação num relance e chegar ao texto oficial com um clique.

| ID | Pergunta | Por que importa | Sugestão para o MVP |
| --- | --- | --- | --- |
| UX-1 | Qual é a entrada: pergunta ao RAG, texto colado de outro LLM, ou os dois? | O texto colado testa o validador isolado e atende quem já usa ChatGPT ou similares. | Os dois, sobre o mesmo validador. |
| UX-2 | Qual formato: chat, editor de documento, extensão de navegador ou API? | Cada formato muda o esforço de front-end. | Página única com duas abas: Perguntar e Verificar texto. |
| UX-3 | Mostrar a resposta enquanto é gerada, ou só depois de validada? | Streaming parece mais rápido, mas exibe citações ainda não conferidas. | Streaming com as citações em estado "conferindo…" até a validação terminar. |
| UX-4 | Como exibir o estado de cada citação? | É o coração da experiência. | Destaque com cor, ícone e rótulo (não só cor); ao passar o mouse, o texto oficial e o link. |
| UX-5 | O usuário pode exportar um relatório da verificação? | Útil para revisar a peça e registrar a diligência. | Depois do MVP: relatório em PDF ou Markdown no modo texto colado. |
| UX-6 | Haverá login e histórico? | Login traz dados pessoais e LGPD para o escopo. | Sem login; histórico só no navegador. |
| UX-7 | Qual tempo de resposta é aceitável? | A validação soma etapas depois da geração. | Fixar uma meta (por exemplo, até 10 s para 5 citações), medir e publicar no README. |
| UX-8 | Celular é prioridade? | Revisão de peça costuma acontecer no computador. | Desktop primeiro; no celular, apenas legível. |

## Avaliação e métricas de sucesso

O conjunto de teste deve existir antes do sistema, porque é ele que produz o número da manchete do portfólio (OBJ-4).

| ID | Pergunta | Por que importa | Sugestão para o MVP |
| --- | --- | --- | --- |
| AVA-1 | Como montar o conjunto de teste? | Sem dados rotulados não há como provar que o validador funciona. | Três fontes: respostas reais de LLMs a 50–100 perguntas, rotuladas à mão; erros injetados em citações corretas (troca de número, de diploma, de texto); casos públicos de peças sancionadas. |
| AVA-2 | Quais métricas acompanhar? | Cada etapa do pipeline falha de um jeito diferente. | Extração: recall de citações encontradas. Detecção: precisão e recall por tipo de erro. Correção: taxa de acerto. Segurança: taxa de correções indevidas. Operação: latência e custo por resposta. |
| AVA-3 | Contra o que comparar? | Sem linha de base, o número não diz nada. | Três versões: LLM sozinho, RAG sem validador e RAG com validador. |
| AVA-4 | Quem revisa os rótulos? | Rotular "afirmação sem suporte" (T8) exige leitura jurídica. | Pedir a um advogado ou professor que revise uma amostra. |
| AVA-5 | A qualidade geral da resposta entra na avaliação? | Um validador perfeito sobre uma resposta ruim ainda entrega uma resposta ruim. | Medir só a fidelidade às fontes; qualidade jurídica geral fica fora do escopo. |
| AVA-6 | A avaliação roda sozinha a cada mudança? | Evita regressões silenciosas e é um bom sinal de maturidade no portfólio. | Sim, no CI, com o relatório versionado no repositório. |

## Decisões técnicas com impacto no produto

Algumas escolhas técnicas mudam o que o produto promete; o fluxo abaixo mostra em que etapa cada uma entra.

```mermaid
flowchart LR
    T[Verificar texto<br/>pasted text] --> E[Extract citations]
    Q[Perguntar<br/>question] --> R[RAG answer] --> E
    E --> N[Normalize] --> L[Look up canonical ID] --> V[Existence and force] --> X[Compare quoted text] --> K[Decide state]
    K --> S1[CONFERIDA]
    K --> S2[CORRIGIDA]
    K --> S3[DIVERGENTE]
    K --> S4[FORA_DA_BASE]
    S3 -.->|Perguntar only: regenerate once, COR-3| R
```

*(Redesenhado a partir da descrição do diagrama original. O caminho completo da validação está em [`docs/architecture/validation.md`](architecture/validation.md).)*

As duas abas passam pelo mesmo validador; só o modo pergunta regenera a resposta quando uma citação diverge (COR-3).

| ID | Pergunta | Por que importa | Sugestão para o MVP |
| --- | --- | --- | --- |
| TEC-1 | Extrair citações com regras (regex e parser) ou com LLM? | Regras são auditáveis e baratas; o LLM pega formas livres, mas pode errar a própria extração. | Híbrido: regras primeiro, LLM só no que as regras não reconhecem, medido à parte. |
| TEC-2 | Qual identificador canônico para cada dispositivo? | Sem um ID único não dá para comparar citações escritas de formas diferentes. | URN LexML, o padrão de identificação de normas brasileiras. |
| TEC-3 | Qual a unidade de recuperação do RAG: artigo inteiro, dispositivo ou trecho de tamanho fixo? | Recortes arbitrários separam o caput dos parágrafos e geram citações parciais. | Artigo inteiro, com parágrafos, incisos e alíneas. |
| TEC-4 | LLM por API ou modelo aberto rodando localmente? | Afeta custo, qualidade em português, privacidade e o que a demo aguenta. | API no MVP, com uma camada que permita trocar de modelo. |
| TEC-5 | Qual o orçamento mensal para LLM e hospedagem? | Limita a demo pública e o tamanho das rodadas de avaliação. | Definir um teto mensal e limitar requisições por IP na demo. |
| TEC-6 | Reaproveitar ferramentas existentes de parsing de normas? | O projeto LexML mantém um [parser de remissões entre normas](https://github.com/lexml/lexml-linker) que pode acelerar a extração. | Avaliar antes de escrever um parser próprio. |

## Riscos, ética e conformidade

O maior risco ético é o selo "conferida" reduzir a conferência humana; o produto precisa dizer exatamente o que verificou e o que não verificou.

| ID | Pergunta | Por que importa | Sugestão para o MVP |
| --- | --- | --- | --- |
| RSK-1 | O que exatamente o selo "conferida" garante? | O usuário pode ler "verificado" como "argumento correto" e parar de conferir. | Garantir só que o dispositivo existe, está vigente e o texto confere, e dizer isso na interface. |
| RSK-2 | Como o produto se alinha às recomendações da OAB sobre IA generativa? | O [Conselho Federal da OAB aprovou recomendações em novembro de 2024](https://www.oab.org.br/noticia/62711/confira-versao-final-da-recomendacao-do-cfoab-sobre-o-uso-de-ia-na-pratica-juridica) sobre legislação aplicável, confidencialidade e privacidade, prática ética e comunicação do uso de IA. | Ler a recomendação e ligar cada diretriz a uma decisão do produto. |
| RSK-3 | Usuários vão colar peças com dados de clientes? | Sigilo profissional e LGPD; o texto pode seguir para a API de um terceiro. | Não armazenar textos; pedir que anonimizem; informar qual provedor de LLM recebe os dados. |
| RSK-4 | Quem responde se a ferramenta errar e a peça for protocolada? | Tribunais tratam citação inexistente como conduta sancionável de quem assina. | Aviso claro de que a responsabilidade pela peça é do profissional; nunca prometer "garantido". |
| RSK-5 | O marco legal de IA (PL 2.338/2023) afeta o projeto? | Aprovado no Senado em dezembro de 2024, ainda aguardava parecer na comissão especial da Câmara em novembro de 2026 ([situação](https://radiocorredor.com.br/posts/marco-legal-da-ia-pl-2338-camara)). | Acompanhar; não é lei e não bloqueia o MVP. |
| RSK-6 | Se o público incluir tribunais, a Resolução CNJ 615/2025 se aplica? | A [resolução](https://atos.cnj.jus.br/atos/detalhar/6001) rege desenvolvimento, uso e governança de IA no Judiciário. | Tribunais fora do público do MVP; registrar como requisito caso mude. |
| RSK-7 | As fontes permitem coleta automatizada? | Textos de lei não são protegidos por direito autoral (Lei 9.610/1998, art. 8º, IV), mas sites privados têm termos de uso. | Só fontes oficiais, respeitando limites de requisição. |

## Fora de escopo e roadmap

Tudo o que não está na fase MVP fica fora de escopo por enquanto; a passagem para a próxima fase depende da meta principal de avaliação.

*[Diagrama no documento original: roadmap · 3 fases, 1 portão. Não exportado para o repositório.]*

As fases não têm datas porque o prazo (OBJ-3) ainda não foi definido.

## Próximos passos

A ordem sugerida começa pelo conjunto de teste e pelo validador isolado, e deixa o RAG por último.

Situação em 04/12/2026:

- [x] Responder as nove decisões bloqueantes e mudar o status para Decidida
- [ ] Conversar com 3 a 5 advogados ou estudantes de Direito (USR-3)
- [x] Baixar um mesmo diploma de cada fonte oficial e escolher a canônica (ESC-5)
- [x] Montar o conjunto de teste com erros injetados, antes de escrever o validador (AVA-1)
- [x] Construir o validador isolado (modo texto colado) e medir contra o conjunto de teste: 440/440, 0 correções indevidas
- [x] Ligar o RAG (aba Perguntar, com regeneração)
- [ ] Comparar as três versões (AVA-3): o código e as 150 perguntas estão prontos; a rodada precisa de chave do provedor
- [ ] Respostas reais de LLM rotuladas à mão (RN-802), para medir fora do conjunto injetado

## Fontes

- [TJSC multa autor de recurso por jurisprudência falsa gerada por IA](https://www.tjsc.jus.br/pt/web/imprensa/-/tjsc-multa-autor-de-recurso-por-jurisprudencia-falsa-gerada-por-ia) — TJSC, fevereiro de 2025
- [Advogados multados por mau uso de IA: casos no TJSC, TRF3 e TRF4](https://turivius.com/portal/advogados-multados-uso-inteligencia-artificial/) — Turivius
- [Versão final da recomendação do CFOAB sobre uso de IA na prática jurídica](https://www.oab.org.br/noticia/62711/confira-versao-final-da-recomendacao-do-cfoab-sobre-o-uso-de-ia-na-pratica-juridica) — OAB
- [Resolução CNJ 615/2025](https://atos.cnj.jus.br/atos/detalhar/6001) — CNJ
- [Marco legal da IA: situação do PL 2.338 na Câmara](https://radiocorredor.com.br/posts/marco-legal-da-ia-pl-2338-camara) — novembro de 2026
- [Acervo do portal LexML (API SRU)](https://www12.senado.leg.br/dados-abertos/legislativo/legislacao/acervo-do-portal-lexml) — Senado Federal
- [Dados abertos: legislação](https://www12.senado.leg.br/dados-abertos/legislativo/legislacao) — Senado Federal
- [Legislação federal e normas.leg.br](https://www25.senado.leg.br/web/atividade/legislacao/legislacao-federal) — Senado Federal
- [lexml-linker: parser de remissões entre normas](https://github.com/lexml/lexml-linker) — GitHub
