# Decisões Arquiteturais

Este arquivo registra as decisões técnicas tomadas durante o desenvolvimento do app, com contexto e justificativa. Serve como memória do projeto — "por que foi feito desse jeito e não de outro".

Formato inspirado em ADRs (Architecture Decision Records), simplificado.

---

## ADR-001 — Persistência: SQLite no backend

**Data:** 2026-10-15
**Status:** Decidido

### Contexto

O app precisa persistir lançamentos, categorias, tetos e metadados. Duas opções foram consideradas:
- **A:** SQLite num servidor Flask (dados centralizados, API REST)
- **B:** IndexedDB no navegador (dados locais no celular, sem servidor)

### Decisão

**SQLite no backend (Opção A).**

### Justificativa

1. Dados centralizados permitem acessar o app de múltiplos dispositivos do mesmo usuário (celular, outro celular, tablet).
2. Habilidade transferível: SQL + API REST são universais no mercado de dados/dev, enquanto IndexedDB é nichado.
3. Alinhamento com a futura trilha Flutter, que também usará SQLite (modelo de dados reaproveitável como referência).
4. Backup, exportação e debugging mais simples (basta copiar o arquivo .db).
5. Risco de perda por limpeza de cache do navegador fica eliminado.

### Trade-offs aceitos

- Precisa hospedar o backend em algum lugar (começa local; depois tiers gratuitos de Railway/Render/Fly.io quando for pro celular fora de casa).
- Mais código a escrever (API Flask com rotas CRUD).

---

## ADR-002 — Data de parcelas: mês atual da fatura

**Data:** 2026-10-15
**Status:** Decidido

### Contexto

Ao importar uma fatura que contém compras parceladas (ex: "MAGAZINE LUIZA 4/10"), a parcela daquele mês representa uma compra feita vários meses atrás. Qual data atribuir ao lançamento?

Opções consideradas:
- **A:** Data original da compra
- **B:** Mês atual da fatura
- **C:** Guardar as duas datas em colunas separadas

### Decisão

**Mês atual da fatura (Opção B)**, com proteção: campos parcela_atual e parcela_total adicionados ao lançamento, e descrição com sufixo " - Parcela X/Y" para rastreabilidade visual.

Exemplo de lançamento gerado:
- Descrição: "DECATHLON NITEROI - Parcela 5/6"
- Data: "08/05"
- Valor: 66.66
- parcela_atual: 5
- parcela_total: 6

### Justificativa

1. A pergunta principal do app é "estou no controle este mês?" — resolvida com data de cobrança, não data de compra.
2. Alinha com a realidade do bolso: o dinheiro sai no mês da fatura, não no mês da compra.
3. Dashboard de qualquer mês soma os lançamentos daquele mês diretamente, sem lógica extra.
4. A informação "foi parcelado" é preservada em campos dedicados (parcela_atual, parcela_total).

### Implementado em

Etapa 2 do parser Bradesco (backend/app/fatura/leitor.py).

### Trade-offs aceitos

- Perde a informação precisa da data original da compra (precisa consultar fatura antiga para auditoria).
- Análise anual tipo "quanto gastei em março" fica distorcida — ok para a v1.

### Reabrir se:

Análise histórica por data de compra virar necessidade real → migrar para ADR-002b com Opção C.

---

## ADR-003 — Transações internacionais: adiado (revisado com dados reais)

**Data original:** 2026-10-15
**Status:** Decidido → Revisto no mesmo dia após teste com fatura real, decisão adiada

### Contexto original (invalidado)

A ADR original assumia que a fatura Bradesco mostra transações internacionais em formato de "dupla moeda" (ex: USD 15,99 R$ 89,47), e que suas descrições seriam poluídas (ex: NETFLIX*.COM). A decisão foi: marcar essas linhas para revisão manual (chip de aviso na UI).

### Realidade descoberta ao testar o parser com fatura real (15/10/2026)

- A fatura Bradesco NÃO mostra transações internacionais em dupla moeda. O valor aparece já convertido em reais, sem indicação visual de moeda estrangeira na linha.
- A única compra internacional recorrente do usuário é a assinatura do Claude Pro (~R$ 110/mês).
- O IOF da transação internacional aparece como lançamento separado, com descrição clara: "IOF S/ TRANS INTER REAIS".
- Descrições de internacionais (ex: "ANTHROPIC* CLAUDE SUB 110,00ANTHROPIC.C") vêm com texto embutido, mas não com dupla moeda.

### Nova decisão

**Adiar o tratamento especial de transações internacionais até que:**
1. O volume de compras internacionais aumente significativamente, OU
2. Padrões reais de "ruído" na descrição sejam identificados após uso contínuo do app

**Enquanto isso:**
- Transações internacionais entram no app como lançamentos normais (sem flag especial)
- Usuário categoriza manualmente ao importar fatura (ex: "Assinaturas", "Outros")
- IOF entra como lançamento normal também (pode ser categorizado como "Outros" ou criada subcategoria "Impostos")

### Justificativa

Investir código para resolver um problema que afeta 1 lançamento recorrente por mês é desproporcional ao escopo da v1. O princípio do app é "fricção baixa + aprender com o uso" — a decisão certa aqui é aguardar dados reais antes de projetar solução.

### Reabrir quando:

- O usuário tiver 5+ transações internacionais/mês de origens variadas
- Padrões de descrição mal formatada forem identificados
- Houver demanda real por análise específica de gastos internacionais

---

## ADR-004 — SQL puro em vez de ORM

**Data:** 2026-10-18
**Status:** Decidido

### Contexto

Para persistir dados no SQLite, duas abordagens foram consideradas:
- **A:** SQLAlchemy ou outro ORM (mapeamento objeto-relacional)
- **B:** SQL puro usando o módulo `sqlite3` nativo do Python

### Decisão

**SQL puro (Opção B).**

### Justificativa

1. SQL é habilidade universal no mercado de analista de dados (área que o usuário quer migrar). SQLAlchemy é específico de dev Python backend.
2. Transparência total: cada operação é explícita, sem "mágica" por baixo.
3. Zero dependência adicional (sqlite3 já vem com Python).
4. Escopo pequeno (4 tabelas) não justifica a complexidade de um ORM.
5. Alinhado com o aprendizado ativo — expor o SQL em vez de abstrai-lo.

### Trade-offs aceitos

- Mais linhas de código em operações CRUD repetitivas (INSERT, UPDATE, DELETE escritos manualmente).
- Risco de SQL injection se queries forem concatenadas manualmente (mitigado usando sempre `cursor.execute(sql, params)` com parâmetros).

### Reabrir se:

Projeto crescer para 15+ tabelas com relacionamentos complexos, OU houver necessidade de trocar o banco (PostgreSQL, MySQL).

---

## ADR-005 — Estrutura de categorias: duas tabelas separadas

**Data:** 2026-10-18
**Status:** Decidido

### Contexto

As categorias do app têm hierarquia fixa de 2 níveis: 8 categorias macro fixas (Alimentação, Lazer, Compras, Saúde, Educação, Esporte, Transporte, Outros) + subcategorias customizáveis pelo usuário.

Duas estruturas foram consideradas:
- **A:** Uma única tabela `categorias` com campo `tipo` ("macro" ou "sub") e campo `categoria_pai_id` auto-referente
- **B:** Duas tabelas separadas: `categorias_macro` e `subcategorias` com foreign key

### Decisão

**Duas tabelas separadas (Opção B).**

### Justificativa

1. Reflete a natureza real do domínio: hierarquia fixa de exatamente 2 níveis.
2. Impossível misturar macro com sub por engano (constraint estrutural).
3. Queries mais limpas (sem self-join, sem filtro `WHERE tipo = ...`).
4. Mais intuitivo para iniciante entender e manter.

### Trade-offs aceitos

- Se um dia precisar de sub-sub-categoria (nível 3), precisaria criar nova tabela. Isso é improvável para um app de controle financeiro pessoal.

---

## ADR-006 — Teto por mês (não fixo)

**Data:** 2026-10-18
**Status:** Decidido

### Contexto

Cada categoria macro tem um teto de orçamento mensal. Duas opções foram consideradas:
- **A:** Teto fixo (um valor por categoria, vale pra todo mês)
- **B:** Teto por mês/ano (cada mês pode ter seu próprio teto por categoria)

### Decisão

**Teto por mês/ano (Opção B).**

### Justificativa

1. Realidade do usuário: dezembro (festas, 13º) e janeiro (volta das férias) têm padrões financeiros diferentes do resto do ano.
2. Preserva histórico de evolução dos tetos ao longo do tempo.
3. Custo adicional de implementação é mínimo (2 colunas: `mes` e `ano`).
4. Migração futura de A para B seria custosa (reescrita, risco de perda de dados). Fazer certo na origem é mais barato.

### Trade-offs aceitos

- Setup inicial exige definir tetos para pelo menos o mês atual (não é "cria uma vez e esquece").
- Lógica da API precisa decidir o que fazer quando não há teto definido para um mês específico (herdar do anterior? mostrar vazio? default?). Essa decisão será feita na etapa de API, não na modelagem.

---

## ADR-007 — Data dos lançamentos importados: primeiro dia do mês da fatura

**Data:** 2026-10-18
**Status:** Decidido

### Contexto

Quando lançamentos são importados do PDF da fatura Bradesco, o parser extrai apenas `DD/MM` (sem ano) e podem representar compras parceladas de meses anteriores. É necessário decidir qual data (completa, com ano) atribuir ao campo `data` da tabela `lancamentos`.

Opções consideradas:
- **1:** Dia de fechamento da fatura
- **2:** Dia de vencimento da fatura
- **3:** Primeiro dia do mês de competência da fatura (ex: 2026-10-01 para fatura de outubro/2026)
- **4:** Preservar o dia original + apenas inferir o ano

### Decisão

**Opção 3 — primeiro dia do mês de competência da fatura.**

### Justificativa

1. Honra a ADR-002 (data = mês da fatura, não da compra original).
2. Dia específico dentro do mês é irrelevante para o controle de teto mensal — o que importa é "é um gasto deste mês".
3. Simples de calcular (não precisa parsear datas específicas).
4. Dashboard mostra "outubro/2026" sem precisar entrar em detalhe de dia.

### Regra consolidada de preenchimento do campo `data`

| Origem do lançamento | Formato da data |
|---|---|
| Importado da fatura | `AAAA-MM-01` (primeiro dia do mês de competência) |
| Registrado manualmente | Data real escolhida pelo usuário (default = hoje) |

### Trade-offs aceitos

- Perde a informação do dia específico da compra para lançamentos de fatura. Aceitável — já perdemos a data real da compra parcelada por decisão da ADR-002.

---

## ADR-008 — Matching de aprendizado: descrição completa limpa

**Data:** 2026-10-18
**Status:** Decidido

### Contexto

A tabela `aprendizados` guarda mapeamentos "padrão de descrição → subcategoria" para que o app sugira automaticamente a categoria em importações futuras. Precisa-se decidir como identificar que duas descrições diferentes são "do mesmo tipo" para fazer match.

Opções consideradas:
- **A:** Prefixo da descrição (primeira palavra)
- **B:** Descrição completa normalizada (remove sufixos variáveis como " - Parcela X/Y")
- **C:** Palavras-chave com LIKE SQL
- **D:** Usuário escolhe o padrão na interface no momento de categorizar

### Decisão

**Opção B — descrição completa limpa, com Opção D guardada como melhoria futura.**

### Regra de normalização para o campo `padrao_descricao`

Antes de salvar na tabela `aprendizados`, remover da descrição:
- Sufixo " - Parcela X/Y"
- Números soltos no final da string
- Mantém o resto como-está

Exemplos:
- `DECATHLON NITEROI - Parcela 5/6` → padrão: `DECATHLON NITEROI`
- `DECATHLON NITEROI - Parcela 6/6` → padrão: `DECATHLON NITEROI` → **match!**

### Justificativa

1. Menor risco de agrupar erroneamente lançamentos diferentes com mesmo prefixo (ex: "PÃO DE AÇÚCAR" vs "PÃO DE QUEIJO").
2. Simples de implementar na v1.
3. Especificidade suficiente para o caso comum (reconhecer repetições de mesmo lugar).

### Trade-offs aceitos

- Menos genérico que Opção A: se usuário comprar na DECATHLON de outra cidade, não reconhece automaticamente.
- Se usuário sentir que B é restritivo demais, considerar migrar para Opção D (deixar usuário escolher o padrão na UI).

### Reabrir se:

- Usuário relatar fricção com a Opção B em uso real (muitos aprendizados similares sendo criados para variações mínimas).
- Volume de aprendizados crescer e análise mostrar que a Opção B gera dicionário com muitos duplicados "semânticos".

---

## ADR-009 — Competência da fatura: mês/ano do vencimento

**Data:** 2026-10-18
**Status:** Decidido

### Contexto

A ADR-007 define que lançamentos importados recebem a data `AAAA-MM-01` do mês de competência da fatura. O parser, porém, só extrai `DD/MM` de cada lançamento (sem ano), então é preciso descobrir o mês/ano de competência de outra forma.

Investigação no PDF real (fatura de 10/10/2026) mostrou que:
- Não existe "período de competência" nem "data de fechamento desta fatura" no texto.
- Existe a **data de vencimento** no cabeçalho da 1ª página (rótulo "Vencimento" numa linha, data `DD/MM/AAAA` na linha seguinte), repetida no boleto.
- Existe apenas a previsão de fechamento da **próxima** fatura (não serve).

Opções consideradas:
- **A:** Mês/ano do vencimento, extraído do PDF
- **B:** Sempre pedir mês/ano ao usuário no upload
- **C:** Inferir pelas datas dos lançamentos (ex: a data mais recente)

### Decisão

**Opção A, com o formulário como fallback e prioridade.**

- O endpoint lê o vencimento do cabeçalho e usa o seu mês/ano como competência.
- Se o formulário enviar `mes` e `ano`, eles têm prioridade sobre o detectado.
- Se não detectar e o formulário não enviar, o endpoint retorna 422 com `"pedir_do_usuario": true`, e o frontend pergunta ao usuário.
- A resposta informa a fonte (`"fonte": "pdf"` ou `"formulario"`).

### Justificativa

1. Vencimento é o momento em que o dinheiro sai — coerente com a ADR-002 ("o dinheiro sai no mês da fatura").
2. Está sempre presente no PDF (é um dado obrigatório do boleto).
3. Zero fricção no caso comum; o usuário só é consultado quando o PDF falha.
4. Opção C é frágil: parcelas antigas têm datas de meses anteriores.

### Proteção adicional

O total oficial do cabeçalho ("Total de fatura") também é extraído e comparado com a soma dos lançamentos (`total_confere` na resposta). Se o layout da fatura mudar e o parser perder linhas, a divergência aparece na hora.

### Trade-offs aceitos

- Depende do rótulo "Vencimento" no cabeçalho do Bradesco. Mudança de layout quebra a detecção (mitigado pelo fallback 422).
- Uma fatura com vencimento em dia 1º–5º pode concentrar gastos majoritariamente do mês anterior; aceito, pois o critério é a saída do dinheiro.

### Reabrir se:

- Outro banco/cartão for suportado (cada layout terá sua regra).
- O usuário preferir competência pelo mês de fechamento.
- Gabriel quer reavaliar competência pelo mês da compra após uso real (decidido manter em 2026-11-11). Contexto: a fatura com vencimento em 10/10 traz compras de setembro e é contada em outubro — o que o projeto chamava de "fatura de outubro" é a "fatura que vence em outubro". Mudar envolveria parser, ADRs 002/007/009, deduplicação e testes (etapa própria).

---

## ADR-010 — Deduplicação de lançamentos de fatura por contagem

**Data:** 2026-10-18
**Status:** Decidido

### Contexto

Reimportar a mesma fatura não pode duplicar lançamentos. A chave natural de um lançamento de fatura é: descrição + valor + data + parcela_atual + parcela_total.

Problema: pela ADR-007, todo lançamento importado recebe o dia `01`, então o dia original da compra se perde. Dois lançamentos **legítimos e diferentes** — ex: dois cafés de R$ 8,00 no mesmo lugar, em dias distintos — passam a ter **a mesma chave**.

Opções consideradas:
- **A:** Chave única (UNIQUE / SELECT simples): se a chave já existe, ignora
- **B:** Contagem: insere a diferença entre ocorrências no PDF e no banco
- **C:** Guardar o dia original (DD/MM) numa coluna extra e incluí-lo na chave

### Decisão

**Opção B — deduplicação por contagem.**

Para cada chave: `n` = ocorrências no PDF, `m` = ocorrências já no banco (`origem = 'fatura'`). Insere `max(0, n − m)`.

| Situação | n | m | Inseridos |
|---|---|---|---|
| 1ª importação com 2 cafés iguais | 2 | 0 | 2 |
| Reimportação da mesma fatura | 2 | 2 | 0 |
| Importação anterior interrompida | 2 | 1 | 1 |

### Justificativa

1. A Opção A **perde gastos reais silenciosamente** já na primeira importação — inaceitável num app financeiro.
2. Reimportação continua idempotente.
3. Toda a importação roda numa transação única: ou entra a fatura inteira, ou nada.
4. Custo igual ao da Opção A (um COUNT por chave).

### Detalhe de implementação

A comparação das parcelas usa `IS` em vez de `=`: em SQL, `NULL = NULL` não é verdadeiro, e com `=` os lançamentos não parcelados nunca seriam reconhecidos como duplicata.

### Trade-offs aceitos

- Se o banco emitir uma fatura **corrigida** com um lançamento a menos, a reimportação não apaga o excedente (só insere, nunca remove).
- Um lançamento manual idêntico não conta como duplicata (só `origem = 'fatura'` entra na contagem) — por design.

### Reabrir se:

- Surgirem faturas corrigidas/retificadas na prática.
- A Opção C for necessária por outro motivo (ex: análise por dia da compra, ver ADR-002 "Reabrir se").

---

## ADR-011 — Design dos endpoints CRUD de categorias

**Data:** 2026-10-18
**Status:** Decidido

### Contexto

A Etapa 6 expõe categorias e subcategorias via API para o frontend. Três questões de design precisavam de resposta: como entregar a hierarquia macro → sub, o que fazer ao deletar uma subcategoria em uso, e se macro podem ser deletadas.

### Decisões

**1. `GET /categorias/macro` devolve cada macro com as subcategorias embutidas.**
Uma única resposta com a árvore inteira (8 macro + suas subs), em vez de um endpoint para macro e outro para subs.

**2. DELETE de subcategoria em uso é bloqueado (409), nunca em cascata nem SET NULL.**
Se houver lançamentos ou aprendizados vinculados, a resposta informa as duas contagens (`lancamentos_vinculados`, `aprendizados_vinculados`) e nada é apagado.

**3. Não existe DELETE de categoria macro.**
Macro são fixas (ADR-005). A remoção excepcional foi movida para a Etapa de Admin pós-v1 (ver BACKLOG.md).

### Justificativa

1. **Embutir:** o volume é minúsculo (8 macro + poucas dezenas de subs), e toda tela que mostra categorias precisa das duas camadas juntas. Uma requisição só = menos round-trips e frontend mais simples.
2. **Bloquear:** princípio "nada é deletado silenciosamente". Cascata apagaria gastos reais; SET NULL "descategorizaria" lançamentos sem aviso, distorcendo o dashboard. O 409 com contagem deixa o usuário decidir (recategorizar antes, ou desistir).
3. **Sem DELETE de macro:** remover uma macro afeta tetos, subs e lançamentos em cadeia. Exige confirmação, auditoria e autenticação — escopo de uma etapa própria.

### Trade-offs aceitos

- Para apagar uma subcategoria em uso, o usuário precisa recategorizar os lançamentos antes (não há "mover tudo para X" nesta etapa).
- Se o número de subs crescer muito, a resposta embutida fica maior — irrelevante na escala de um app pessoal.

### Reabrir se:

- Usuário pedir "apagar e mover lançamentos para outra subcategoria" (endpoint de merge).
- A Etapa de Admin for iniciada (DELETE de macro).

---

## ADR-012 — Consistência de nomes e ordenação de subcategorias

**Data:** 2026-10-18
**Status:** Decidido

### Contexto

Três detalhes finos apareceram ao planejar o CRUD de subcategorias, todos com impacto direto na qualidade dos dados e na experiência de uso:

1. O `UNIQUE (nome, categoria_macro_id)` do SQLite diferencia maiúsculas/minúsculas: "Delivery" e "delivery" passariam como subcategorias distintas.
2. A tabela `aprendizados` também referencia `subcategorias` (com `NOT NULL`). Deletar uma sub com aprendizados geraria erro de foreign key (500).
3. O `ORDER BY nome` do SQLite compara bytes: "Água" vai depois de "Zoológico", e minúsculas depois de todas as maiúsculas.

### Decisões

**1. Duplicata detectada sem diferenciar maiúsculas/minúsculas, no Python (`casefold()`).**
Antes de inserir ou renomear, o nome é comparado (normalizado em NFC + `casefold()`) com as subs da mesma macro. "AÇAÍ" colide com "açaí". O UNIQUE do schema continua como rede de segurança para o nome exato. Renomear uma sub para o próprio nome com outra capitalização é permitido.

**2. Aprendizados vinculados também bloqueiam o DELETE (409).**
Mesma regra dos lançamentos (ADR-011). A resposta traz `aprendizados_vinculados` — sempre 0 até a Etapa 9, mas o código já está pronto.

**3. Subcategorias ordenadas no Python, sem acento e sem diferenciar maiúsculas.**
Chave de ordenação: decomposição Unicode (NFKD), remoção dos acentos, `casefold()`. Resultado: `açaí, Água, bar, Delivery, Restaurante, Zoológico`.

### Justificativa

1. **casefold no Python e não `COLLATE NOCASE`:** o NOCASE do SQLite só trata letras ASCII — "AÇAÍ" e "açaí" continuariam diferentes. Para um app em português, isso anula o propósito.
2. **Bloquear por aprendizados:** consistência com "nada é deletado silenciosamente" e evita um 500 por violação de foreign key.
3. **Ordenação natural:** listas são a interface principal de escolha de categoria; ordem errada degrada o app inteiro.

### Trade-offs aceitos

- A checagem de duplicata lê as subs da macro a cada inserção (custo irrelevante: poucas dezenas de linhas).
- Nomes que diferem só por acento ("Acai" vs "Açaí") **são** considerados diferentes na duplicata (só a ordenação ignora acentos).
- Ordenar no Python impede paginar/ordenar via SQL — irrelevante neste volume.

### Reabrir se:

- Usuário criar duplicatas "por acento" na prática (considerar ignorar acentos também na duplicata).
- O volume de subcategorias crescer a ponto de exigir paginação.

---

## ADR-013 — Herança de tetos: mês anterior mais recente, calculada em runtime

**Data:** 2026-10-18
**Status:** Decidido

### Contexto

A ADR-006 definiu teto por mês/ano e deixou em aberto: "o que fazer quando não há teto definido para um mês específico (herdar do anterior? mostrar vazio? default?)". Sem uma regra, o usuário teria de recadastrar os 8 tetos todo mês — fricção alta para um app cujo princípio é "fricção baixa".

Opções consideradas:
- **A:** Mostrar vazio (usuário cadastra todo mês)
- **B:** Herdar do mês anterior mais recente, calculando na hora da consulta
- **C:** Herdar copiando (materializando) a linha no banco quando o mês é consultado ou virado
- **D:** Um teto "padrão" por categoria, sobrescrito por mês

### Decisão

**Opção B — herança do mês anterior mais recente, em runtime, sem gravar nada.**

Para cada categoria macro, no `GET /tetos?mes=&ano=`:
1. Procura o teto do mês/ano exato. Se existe → `herdado: false`, origem = o próprio mês.
2. Senão, procura o mais recente **estritamente anterior**: `(ano < ? OR (ano = ? AND mes < ?)) ORDER BY ano DESC, mes DESC LIMIT 1`. Se existe → `herdado: true`, origem = mês/ano do registro encontrado.
3. Senão → `valor: null`, `herdado: false`, origem `null`.

A resposta sempre traz as 8 macro, com `origem_mes`/`origem_ano` para o frontend mostrar "herdado de setembro/2026".

### Justificativa

1. Fricção mínima: define uma vez, vale até mudar — mas o histórico por mês da ADR-006 continua possível.
2. Runtime em vez de materializar: o banco guarda só o que o usuário **decidiu**. Mudar o teto de outubro reflete automaticamente em novembro, dezembro… sem rotina de "virada de mês" nem linhas copiadas para limpar depois.
3. Só olha para trás: um teto definido para dezembro não vale para outubro. Planejar o futuro não reescreve o passado.
4. O flag `herdado` deixa explícito na UI o que foi decidido e o que é automático.
5. Funciona cruzando o ano (01/2027 herda de 10/2026).

### Trade-offs aceitos

- Até 16 queries por GET (8 macro × 2) — desprezível neste volume; mantido pela legibilidade, passo a passo.
- Alterar um teto antigo muda retroativamente os meses seguintes que herdavam dele. Para "congelar" um mês, basta defini-lo explicitamente.
- `0` e `null` são diferentes: `0` = "não gastar nada" (decidido); `null` = "sem teto".

### Reabrir se:

- O usuário quiser que meses passados fiquem congelados automaticamente (considerar materializar ao fechar o mês).
- Surgir necessidade de teto padrão anual (Opção D).

---

## ADR-014 — Tetos: PUT como upsert e DELETE que devolve à herança

**Data:** 2026-10-18
**Status:** Decidido

### Contexto

Um teto é identificado pela combinação natural `(categoria_macro_id, mes, ano)` — já protegida pelo `UNIQUE` do schema. Era preciso definir os verbos HTTP e o significado do DELETE num modelo com herança (ADR-013).

Opções consideradas para escrita:
- **A:** POST para criar + PUT para atualizar (o cliente precisa saber se já existe)
- **B:** PUT único com semântica de upsert

### Decisão

**1. `PUT /tetos` único, com upsert.**
Corpo: `{categoria_macro_id, mes, ano, valor}`. Se a combinação existe, atualiza o valor; senão, cria. Sempre 200 com o teto gravado. Implementado como **uma única instrução atômica**:
`INSERT ... ON CONFLICT (categoria_macro_id, mes, ano) DO UPDATE SET valor = excluded.valor`

**2. `DELETE /tetos?categoria_macro_id=&mes=&ano=` apaga a linha do mês exato.**
204 se apagou, 404 se não havia teto definido naquele mês. Depois do DELETE, o GET daquele mês passa a mostrar a herança do anterior (ou `null`).

**3. PUT e DELETE agem só no mês/ano exato — nunca na herança.**
Não dá para "apagar um teto herdado" (404); para mudar um mês que herda, faz-se PUT nele.

### Justificativa

1. **PUT idempotente:** "o teto de Alimentação em 10/2026 é 800" — repetir a requisição dá o mesmo resultado. Encaixa perfeitamente em um recurso com chave natural.
2. **Frontend mais simples:** a tela de tetos só faz "salvar", sem precisar saber se a linha existe.
3. **ON CONFLICT em vez de SELECT + INSERT/UPDATE:** operação atômica, sem janela de corrida entre a checagem e a escrita; reaproveita o UNIQUE do schema.
4. **DELETE = "voltar a herdar":** com herança em runtime, apagar não deixa o mês "sem teto" — devolve-o à regra automática. É a forma natural de desfazer uma exceção pontual (ex: teto maior só em dezembro).

### Trade-offs aceitos

- PUT não distingue criação de atualização na resposta (sempre 200) — irrelevante para o frontend.
- PUT no corpo e DELETE em query string (DELETE com corpo é mal suportado por clientes HTTP e proxies).
- Para "zerar" um mês sem herdar, é preciso PUT com `valor: 0`; DELETE não serve para isso.

### Reabrir se:

- O frontend precisar saber se o PUT criou ou atualizou (considerar 201 na criação).
- Surgir necessidade de operações em lote (definir os 8 tetos de uma vez).

---

## ADR-015 — Data de lançamento manual: até 90 dias no passado, nunca no futuro

**Data:** 2026-10-21
**Status:** Decidido

### Contexto

A ADR-007 definiu que lançamentos manuais usam a data real escolhida pelo usuário. Faltava definir os limites: sem nenhum, um erro de digitação (2062 em vez de 2026, ou 2016) jogaria o gasto num mês que ninguém olha, distorcendo dashboards e tetos sem que o usuário perceba.

### Decisão

- **Futuro bloqueado:** data posterior a hoje → 400.
- **Até 90 dias no passado:** `hoje − 90` é aceito; `hoje − 91` → 400 (leitura literal de "mais de 90 dias").
- O limite é a constante `DIAS_RETROATIVO_MAXIMO = 90` no topo do `main.py`, fácil de ajustar.
- Formato estrito `AAAA-MM-DD` (regex + `date.fromisoformat`): recusa `21/10/2026`, `20261021`, `2026-W43-3` e datas impossíveis como `2026-02-30`.
- No PUT, a janela só é checada **se a data mudar** (ver ADR-016): editar o valor de um lançamento antigo, reenviando a mesma data, continua funcionando.

### Justificativa

1. Futuro não faz sentido para despesa já realizada; bloquear pega erro de digitação na hora.
2. 90 dias cobrem o caso real ("esqueci de lançar aquele almoço do mês passado") com folga, sem permitir reescrever o histórico antigo.
3. Constante nomeada torna a regra explícita e trivial de mudar.

### Trade-offs aceitos

- **Fuso horário:** "hoje" é `date.today()`, o relógio do servidor. Na máquina local é o horário de Brasília. Ao hospedar o backend (Railway/Render costumam usar UTC), entre 21h e 0h a fronteira dos 90 dias pode deslocar 1 dia. A data futura não é afetada (o servidor em UTC está sempre à frente do Brasil). Usar `ZoneInfo("America/Sao_Paulo")` exigiria o pacote `tzdata` no Windows; ficou como TODO no código, ao lado da constante, para resolver no deploy.
- Despesas com mais de 90 dias não podem ser lançadas manualmente — aceitável para v1; basta ajustar a constante se virar necessidade.

### Reabrir se:

- O backend for hospedado (resolver o TODO de fuso).
- O usuário precisar lançar gastos mais antigos com frequência.

---

## ADR-016 — Edição de lançamentos importados: só subcategoria e nota

**Data:** 2026-10-21
**Status:** Decidido

### Contexto

Lançamentos importados (`origem = "fatura"`) refletem a fatura do banco, que é a fonte da verdade. Lançamentos manuais pertencem ao usuário. O `PUT /lancamentos/<id>` precisava de regras diferentes para cada origem, e de um DELETE coerente com isso.

### Decisão

**1. Três níveis de campo:**

| Campo | Manual | Importado |
|---|---|---|
| `subcategoria_id`, `nota` | editável | editável |
| `data`, `descricao`, `valor` | editável | **403** `campos_bloqueados` |
| `id`, `origem`, `parcela_atual`, `parcela_total`, `criado_em` | **400** `campos_nao_permitidos` | **400** `campos_nao_permitidos` |

O 400 vale também para o POST: `origem` é sempre forçada como `"manual"` e parcelas sempre NULL — enviar esses campos é erro do cliente, não é ignorado em silêncio.

**2. Só conta como alteração o que difere do banco.**
Antes de bloquear ou validar, cada campo enviado é normalizado (`"48.63"` → `48.63`, espaços removidos) e comparado com o valor atual. Reenviar o objeto inteiro com valores iguais não dispara 403 nem a janela de datas da ADR-015. `campos_bloqueados` lista só os campos que de fato mudariam.

Por isso a ordem das checagens no PUT é: 404 → 400 (corpo vazio / campos não permitidos) → 400 (formato) → 400 (janela de data, só manual e só se a data mudou) → 403. O formato precisa vir antes do 403 porque a comparação exige valores já normalizados.

**3. DELETE é definitivo, para qualquer origem.**
`DELETE FROM lancamentos WHERE id = ?` — sem soft delete, sem lixeira, sem endpoint de restaurar. A proteção contra exclusão acidental fica na UI (confirmação), em etapa futura.

### Justificativa

1. **Fatura como fonte da verdade:** valor, data e descrição de um importado vêm do banco; mudá-los criaria divergência com o extrato real. Categorizar e anotar são enriquecimentos do usuário, não alterações do fato.
2. **Mantém a ADR-010 correta:** a chave de deduplicação é descrição + valor + data + parcelas. Se esses campos pudessem ser editados, a reimportação da mesma fatura não reconheceria o lançamento editado e criaria uma duplicata. O bloqueio é o que garante a idempotência da importação.
3. **400 vs 403:** 400 = "esse campo não existe para edição" (erro do cliente); 403 = "o campo existe, mas não é permitido para este lançamento" (regra de negócio). Mensagens distintas facilitam o tratamento no frontend.
4. **Comparação com o atual:** frontends costumam enviar o objeto inteiro; sem isso, categorizar um importado daria 403 e editar o valor de um manual antigo daria 400.
5. **Hard delete:** simplicidade; dados de um app pessoal, sem requisito de auditoria.

### Interação com a ADR-010 (registrada conscientemente)

Como o DELETE é definitivo e a deduplicação é por contagem, **apagar um lançamento importado e reimportar a mesma fatura faz ele voltar** (n = 1 no PDF, m = 0 no banco). Comportamento considerado correto: a fatura é a fonte da verdade; o DELETE remove o registro, não "desmente" a fatura. Lançamentos importados apenas categorizados ou anotados não duplicam na reimportação (testado).

### Trade-offs aceitos

- Um importado com erro do próprio banco não pode ser corrigido no app (só anotado); a correção virá na próxima fatura.
- Exclusão acidental não tem desfazer na API.
- Para "esconder" um importado de vez, não basta apagar se a fatura for reimportada.

### Reabrir se:

- Surgir necessidade de "ignorar" importados permanentemente (considerar flag de oculto em vez de DELETE).
- Exclusões acidentais virarem problema real mesmo com confirmação na UI (considerar soft delete).

---

## ADR-017 — Categorização: PUT silencioso agora, categorização com aprendizado na Etapa 9

**Data:** 2026-10-21
**Status:** Decidido

### Contexto

Há dois jeitos de atribuir uma subcategoria a um lançamento:
- **Silencioso:** só grava `subcategoria_id` no lançamento.
- **Aprendendo:** grava e também cria/atualiza uma entrada em `aprendizados` (ADR-008), para que lançamentos futuros com a mesma descrição limpa sejam sugeridos automaticamente.

### Decisão

- **Etapa 8:** `PUT /lancamentos/<id>` com `subcategoria_id` faz a categorização **silenciosa** — nunca toca na tabela `aprendizados`.
- **Etapa 9:** um endpoint próprio, `POST /lancamentos/<id>/categorizar`, fará a categorização **com aprendizado**.

### Justificativa

1. **Responsabilidade única:** o PUT edita campos de um recurso; aprender é um efeito colateral sobre *outro* recurso (`aprendizados`). Misturar os dois num PUT genérico esconderia esse efeito.
2. **Correções sem poluir o dicionário:** recategorizar um caso pontual (ex: uma compra atípica numa loja de sempre) não deve ensinar o app errado.
3. **PUT continua previsível e idempotente;** o POST de categorizar deixa explícito, no próprio verbo e na rota, que há uma ação com consequências.
4. **Entrega incremental:** a Etapa 8 já permite categorizar manualmente; a lógica de aprendizado (normalização da ADR-008, confiança, atualização) ganha uma etapa própria.

### Trade-offs aceitos

- Duas formas de categorizar: o frontend precisa escolher qual chamar (provavelmente "categorizar" como ação padrão na tela de importação, e PUT na edição avulsa).
- Até a Etapa 9, nada é aprendido — toda categorização é manual.

### Reabrir se:

- Na prática, o usuário sempre quiser aprender ao categorizar (considerar parâmetro `aprender=true` no PUT, ou unificar).

---

## ADR-018 — Sugestão de categoria embutida no GET, com 1 query em lote

**Data:** 2026-10-21
**Status:** Decidido

### Contexto

Com a tabela `aprendizados` (ADR-008) alimentada pela categorização, o app pode sugerir a subcategoria de lançamentos ainda não categorizados. Era preciso decidir onde a sugestão aparece e como buscá-la sem degradar o desempenho.

Opções consideradas:
- **A:** Endpoint separado (`GET /lancamentos/<id>/sugestao`) — o frontend faz 1 chamada por lançamento
- **B:** Campo embutido em cada lançamento do `GET /lancamentos`, buscado em lote
- **C:** Campo embutido, mas com 1 query por lançamento (N+1)

### Decisão

**Opção B.** Todo lançamento traz a chave `subcategoria_sugerida`:
- Sem categoria + padrão aprendido → `{id, nome, categoria_macro_id, categoria_macro_nome, confianca}`
- Sem categoria + nenhum aprendizado → `null`
- Já categorizado → `null` (não precisa de sugestão)

A busca é **uma única query** para a lista inteira: os padrões dos lançamentos sem categoria são normalizados, deduplicados e consultados com `WHERE padrao_descricao IN (?, ?, …)`, já com JOIN em `subcategorias` e `categorias_macro` (os nomes vêm na mesma ida ao banco). O resultado vira um dict em memória e é distribuído para os lançamentos.

O mesmo enriquecimento é aplicado nas respostas de lançamento único (POST, PUT, categorizar), para que o lançamento tenha **o mesmo formato em qualquer endpoint**.

### Justificativa

1. **Uma requisição só** para a tela de importação/histórico: o frontend recebe a lista pronta para exibir "sugerido: Equipamento".
2. **Evita o N+1:** com 1 query por lançamento, um mês com 80 lançamentos faria 80 consultas. Medido nos testes: um GET de 27 lançamentos executa 2 queries no total, 1 em `aprendizados`.
3. **Chave sempre presente** (mesma convenção dos campos de parcela): o frontend não precisa checar existência, só `null`.

### Trade-offs aceitos

- O GET faz trabalho extra mesmo quando o frontend não exibe sugestões (custo: 1 query).
- Respostas de lançamento único fazem 1 query extra para manter o formato uniforme.
- A lista do `IN (...)` cresce com o número de padrões distintos do mês — muito abaixo do limite de variáveis do SQLite (32 766).

### Reabrir se:

- O volume de lançamentos por consulta crescer a ponto de a lista do `IN` pesar (considerar JOIN direto com uma coluna de padrão materializada em `lancamentos`).

---

## ADR-019 — Regras de aprendizado e normalização do padrão

**Data:** 2026-10-21
**Status:** Decidido

### Contexto

O endpoint `POST /lancamentos/<id>/categorizar` (ADR-017) atribui a subcategoria **e** alimenta `aprendizados`. Era preciso definir o que acontece em cada combinação de estado, e consolidar a normalização do padrão prevista na ADR-008.

### Decisão

**1. Normalização do padrão** (`normalizar_padrao`), estendendo a ADR-008:
- Remove o sufixo `" - Parcela X/Y"` (o que o parser grava, Etapa 2).
- Remove números **soltos** no final, inclusive com `.` e `,`: regex `(\s+\d[\d.,]*)+\s*$` — `"UBER 12,50"` → `"uber"`. Exigir espaço antes evita cortar `"...SUB 110,00ANTHROPIC.C"`.
- **Extensão:** junta espaços repetidos e aplica `casefold()` (com normalização Unicode NFC). Só na chave de aprendizado; a descrição do lançamento não muda.

**2. Ações ao categorizar** (`acao` na resposta, em português como o resto da API):

| Situação | `acao` | `confianca` |
|---|---|---|
| Padrão sem aprendizado | `criado` | 1 |
| Aprendizado na **mesma** subcategoria | `reforcado` | +1 |
| Aprendizado em **outra** subcategoria | `sobrescrito` | volta a 1 |
| Lançamento **já estava** nessa subcategoria e o aprendizado já aponta para ela | `inalterado` | sem mudança |
| `subcategoria_id: null` e o aprendizado aponta para a subcategoria **que o lançamento tinha** | `apagado` | null |
| `subcategoria_id: null` sem aprendizado, ou aprendizado de **outra** subcategoria | `nenhuma` | null |

**3. Implementação atômica:**
- Criar/reforçar/sobrescrever é **uma única instrução**: `INSERT … ON CONFLICT (padrao_descricao) DO UPDATE SET confianca = CASE WHEN aprendizados.subcategoria_id = excluded.subcategoria_id THEN confianca + 1 ELSE 1 END, …  RETURNING confianca`.
- Atualizar o lançamento e o aprendizado acontece **numa só transação**: nunca fica um lançamento categorizado sem o aprendizado correspondente, nem o contrário.

### Justificativa

1. **casefold e espaços:** importados vêm sempre em maiúsculas do banco, mas manuais são digitados à mão — sem isso, "Padaria", "padaria" e "Padaria  Central" seriam padrões diferentes. Cumpre o "Reabrir se" da ADR-008 (muitos aprendizados quase iguais).
2. **`reforcado` / `sobrescrito`:** a confiança mede quantas confirmações seguidas o padrão tem; uma troca de opinião do usuário zera a contagem na nova subcategoria.
3. **`inalterado`:** clique duplo, ou recategorizar para a mesma subcategoria, não traz informação nova — não deve inflar a confiança. A confiança conta **lançamentos distintos** que confirmam o padrão.
4. **`apagado` só do que o lançamento alimentou:** descategorizar um lançamento que estava em "Mercado" (por PUT silencioso) não deve apagar um aprendizado "Equipamento" com confiança 5 construído por outros lançamentos.
5. **Atomicidade:** a mesma filosofia do upsert de tetos (ADR-014) — sem janela entre ler e escrever.

### Trade-offs aceitos

- `casefold()` funde padrões que só diferem em maiúsculas — desejado. Acentos **não** são ignorados ("ACAI" ≠ "AÇAÍ"), mantendo a mesma regra das subcategorias (ADR-012).
- Um padrão tem uma única subcategoria (UNIQUE em `padrao_descricao`): lojas que vendem de tudo (ex: supermercado com roupas) vão alternar entre `sobrescrito` e confiança baixa.
- Remover números finais pode juntar lançamentos distintos de uma mesma loja (ex: filiais "LOJA X 01" e "LOJA X 02") — desejado na maioria dos casos.

### Reabrir se:

- Padrões ambíguos (lojas multi-categoria) gerarem sugestões erradas com frequência (considerar várias subcategorias por padrão, com contagem).
- Surgir necessidade de ignorar acentos também no padrão.

---

## ADR-020 — Sugestão a partir de 1 confirmação (threshold = 1 na v1)

**Data:** 2026-10-21
**Status:** Decidido

### Contexto

Com a `confianca` registrada por padrão (ADR-019), era preciso decidir a partir de quantas confirmações uma sugestão aparece.

Opções consideradas:
- **A:** Threshold fixo maior (ex: só sugere com confiança ≥ 3)
- **B:** Sugerir sempre que o padrão existir (threshold = 1) e deixar o frontend decidir a apresentação pela `confianca`
- **C:** Auto-categorizar (aplicar sem perguntar) acima de um threshold

### Decisão

**Opção B.** A sugestão aparece sempre que existe aprendizado para o padrão, com a `confianca` no payload. O backend **nunca categoriza sozinho**: a sugestão só vira categoria quando o usuário confirma (via `categorizar`, o que reforça o aprendizado).

### Justificativa

1. **Utilidade imediata:** num app pessoal, a maioria dos padrões aparece poucas vezes por mês; exigir 3 confirmações faria a sugestão demorar meses para surgir.
2. **Separação de responsabilidades:** o backend informa (`confianca`), o frontend decide a forma (ex: confiança 1 = sugestão discreta; ≥ 3 = destaque com "aceitar" em um toque).
3. **Sem risco de erro silencioso:** como nada é aplicado automaticamente, uma sugestão errada custa um toque, não um gasto mal categorizado sem o usuário perceber.
4. **Ajustável sem migração:** mudar o threshold é uma regra no frontend (ou um filtro no backend), sem tocar no banco.

### Trade-offs aceitos

- Sugestões com confiança 1 podem estar erradas (uma categorização atípica vira sugestão). Mitigado pela exibição graduada e pelo `sobrescrito`, que corrige na próxima confirmação diferente.
- Toda sugestão exige uma ação do usuário — sem auto-categorização na v1.

### Reabrir se:

- Sugestões de confiança baixa gerarem ruído na prática (subir o threshold).
- O usuário quiser auto-categorização para padrões muito confiáveis (Opção C, com limite alto e possibilidade de desfazer).

---

## ADR-021 — Dashboard agregado e categoria virtual "Sem categoria"

**Data:** 2026-10-22
**Status:** Decidido

### Contexto

A tela principal do app responde "estou no controle este mês?". Ela precisa de total gasto, orçamento, situação de cada categoria e os lançamentos recentes. Montar isso no frontend exigiria várias chamadas (lançamentos, tetos, categorias) e duplicaria regras de cálculo no cliente.

### Decisão

**Um endpoint agregado, `GET /dashboard?mes=&ano=`**, que devolve tudo calculado:

- `dias_restantes_no_mes` — mês passado: 0; mês atual: último dia − hoje (sem contar hoje); mês futuro: o mês inteiro.
- `hero` — total do mês vs orçamento (cálculo na ADR-022).
- `quantidade_sem_categoria` / `valor_sem_categoria` — atalho para o aviso "X lançamentos para categorizar".
- `categorias` — breakdown com **9 itens sempre**: as 8 macro + a categoria **virtual** "Sem categoria".
- `ultimos_lancamentos` — os 3 mais recentes, no mesmo formato do `GET /lancamentos` (JOIN + sugestão), ordenados por data, `criado_em` e id (DESC).

**Formato uniforme dos itens:** todos têm as mesmas chaves — `categoria_macro`, `categoria_virtual_nome`, `gasto`, `quantidade`, `teto`, `percentual`, `status`, `diferenca` (`teto − gasto`: positivo sobrou, negativo estourou), `convite_definir_teto`.
- Macro reais: `categoria_virtual_nome: null`; `convite_definir_teto: true` só quando não há teto (nem herdado).
- "Sem categoria": `categoria_macro: null`, `categoria_virtual_nome: "Sem categoria"`, `status: "sem_teto"`, `convite_definir_teto: false` (não é possível definir teto para ela). **Sempre presente**, mesmo com gasto 0 e quantidade 0.
- Macro sem lançamentos no mês aparecem com `gasto: 0` e `quantidade: 0`.

**"Sem categoria" é virtual:** não existe em `categorias_macro`; é montada em memória a partir da linha `NULL` do `GROUP BY`.

### Justificativa

1. **Uma requisição por tela**, com os números já consistentes entre si (o frontend não faz conta e não diverge).
2. **"Sem categoria" no breakdown:** o hero mostra o total real (tudo que saiu); sem a categoria virtual, a soma das barras não fecharia com o total, e o usuário não veria quanto ainda falta categorizar. Virtual, e não uma 9ª macro, para não violar a ADR-005 (8 macro fixas) nem aceitar teto.
3. **Formato fixo e item sempre presente:** o frontend renderiza sem `if` de existência — uniformidade vale mais que economizar um item vazio.

### Desempenho

**De 15 a 20 SELECTs** por chamada: 1 agregada para gasto/quantidade por macro; 1 + 1 ou 2 por macro para os tetos efetivos (reaproveitando `tetos.listar_tetos`: 1 se a macro tem teto próprio no mês, 2 se precisa buscar a herança da ADR-013); 1 para os últimos lançamentos e 1 para as sugestões (só se houver lançamento sem categoria). **Máximo de 20**, quando todos os tetos são herdados (medido nos testes da ADR-024). Aceitável: é uma chamada por tela, num SQLite local, e não um N+1 por item. Reaproveitar `listar_tetos` mantém a regra de herança num único lugar.

### Trade-offs aceitos

- Até 20 queries quando uma versão dedicada faria ~4.
- A lista inline dos lançamentos sem categoria (alternativa "D3") ficou de fora: o dashboard traz só contagem e valor; a lista vem de `GET /lancamentos?sem_categoria=true`.
- "Hoje" é o relógio do servidor (mesmo TODO de fuso da ADR-015).

### Reabrir se:

- O dashboard ficar lento (otimizar `listar_tetos` para uma query única com window function).
- O frontend precisar da lista de não categorizados no próprio dashboard (opção D3).

---

## ADR-022 — Status por threshold e cálculo do hero

**Data:** 2026-10-22
**Status:** Decidido

### Contexto

Cada categoria (e o hero) precisa de um status visual simples. E o hero tem uma armadilha: o total gasto inclui categorias sem teto, mas o orçamento só soma os tetos existentes — dividir um pelo outro mistura grandezas diferentes (ex: só Alimentação com teto de 800 e R$ 1.699 gastos no total daria "212% estourado", com Alimentação dentro do teto).

### Decisão

**1. Status de uma categoria** (`classificar(gasto, teto)`), com `THRESHOLD_QUASE_NO_TETO = 0.80` no topo de `dashboard.py`:

| Situação | `status` | `percentual` |
|---|---|---|
| teto `null` (nem definido nem herdado) | `sem_teto` | `null` |
| teto `0` e gasto `0` | `folgado` | `0` |
| teto `0` e gasto `> 0` | `estourado` | `null` (seria infinito) |
| gasto/teto `> 1` | `estourado` | gasto/teto × 100 |
| `0,80 ≤` gasto/teto `≤ 1` | `quase_no_teto` | idem |
| gasto/teto `< 0,80` | `folgado` | idem |

O status usa a razão **sem arredondar**; o `percentual` (2 casas) é só exibição. Assim, 100,004% é `estourado` mesmo aparecendo como `100.0`. Exatamente 100% é `quase_no_teto` (gastou tudo, mas não passou).

**2. Cálculo do hero (fluxo):**

1. `total_gasto` = soma de **todos** os lançamentos do mês (tudo que saiu, inclusive sem categoria)
2. `gasto_com_teto` = soma do gasto **só das macro com teto** (definido ou herdado; teto 0 conta)
3. `total_teto` = soma **só dos tetos existentes** (definidos ou herdados)
4. `gasto_sem_teto` = `total_gasto − gasto_com_teto` (macro sem teto + "Sem categoria")
5. **SE** `total_teto == 0`: `percentual_uso = null`, `status = "sem_teto"`
6. **SENÃO**: `percentual_uso = gasto_com_teto / total_teto × 100`, `status` pela mesma regra do item 1

Todos os valores em reais são arredondados a 2 casas; `gasto_sem_teto` é calculado no backend para o frontend não precisar derivá-lo (e divergir).

### Justificativa

1. **80%** dá tempo de reagir antes de estourar; constante nomeada para ajustar com o uso.
2. **Comparar só o comparável:** `percentual_uso` relaciona o gasto que *tem* orçamento com o orçamento — o indicador continua honesto mesmo com tetos incompletos. O total real continua visível em `total_gasto`, e o que está fora do orçamento, em `gasto_sem_teto`.
3. **Teto 0** é uma decisão válida ("não gastar nada", ADR-013): sem gasto está ok; qualquer gasto é estouro, sem percentual infinito no JSON.
4. **Razão sem arredondar** evita status incoerente com o valor real nas fronteiras.

### Trade-offs aceitos

- **O hero agrega e pode esconder um estouro:** com Alimentação em 204% e outras macro com teto sobrando, o hero mostra ~94% (`quase_no_teto`). O breakdown (ordenado pela ADR-023, estourados primeiro) é onde o estouro aparece; o frontend deve exibir os dois.
- Se todos os tetos definidos forem 0, `total_teto == 0` e o hero fica `sem_teto`, mesmo havendo decisão explícita de "não gastar" — caso raro, aceito pela simplicidade do fluxo.

### Reabrir se:

- O usuário achar 80% cedo ou tarde demais (ajustar a constante).
- O hero esconder estouros na prática (considerar status do hero = pior status entre as categorias).

---

## ADR-023 — Ordenação do breakdown por status

**Data:** 2026-10-22
**Status:** Decidido

### Contexto

O breakdown tem 9 itens. A ordem canônica (ADR-005) é estável, mas não responde "o que precisa da minha atenção agora?".

### Decisão

Ordenar por grupo de status e, dentro dele, por urgência:

1. **`estourado`** — percentual DESC (teto 0 com gasto, percentual `null`, conta como infinito e vem primeiro)
2. **`quase_no_teto`** — percentual DESC
3. **`folgado`** — percentual DESC (o menos folgado primeiro, perto dos "quase")
4. **`sem_teto`** — por `categoria_macro.id` (ordem canônica da ADR-005)
5. **"Sem categoria"** — sempre o último item

Empates de percentual são desempatados pelo id da macro (ordem determinística).

### Justificativa

1. **Atenção primeiro:** o que estourou ou está perto aparece no topo, sem o usuário procurar.
2. **Folgados em DESC** formam uma gradação contínua a partir dos "quase" — o próximo a virar problema fica logo abaixo deles.
3. **`sem_teto` no fim**, com o convite para definir teto (`convite_definir_teto`): é configuração pendente, não alerta.
4. **"Sem categoria" por último:** não é uma categoria de orçamento, é um lembrete de trabalho pendente.
5. **Ordem determinística** (desempate por id): a lista não "pula" entre recarregamentos com valores iguais.

### Trade-offs aceitos

- A posição de cada macro muda ao longo do mês conforme o gasto — o usuário não decora "Lazer é a 2ª linha". Para quem prefere posição fixa, a ordem canônica fica disponível em `GET /tetos` e `GET /categorias/macro`.

### Reabrir se:

- O usuário preferir posição fixa no dashboard (oferecer as duas ordens, com a escolha no frontend).

---

## ADR-024 — Testes automatizados: pytest, cobertura mínima e CI

**Data:** 2026-10-22
**Status:** Decidido

### Contexto

Até a Etapa 10, cada etapa foi validada com scripts avulsos (mais de 200 verificações), executados um a um e guardados em `backend/tests/legado/`. Não havia um comando único para rodar tudo, nem execução automática: qualquer mudança no backend — inclusive as que o frontend vai exigir — podia quebrar algo sem aviso.

### Decisões

**1. Framework: pytest** (+ `pytest-cov` para cobertura e `pytest-mock` para simular dependências). É o padrão de fato em Python: fixtures, parametrização e relatórios legíveis.

**2. Localização e organização: `tests/` na raiz**, separado do código de produção:

| Pasta | O que testa |
|---|---|
| `tests/unit/` | Funções puras: parser (com `pdfplumber` simulado), normalização do padrão, validadores, regras do dashboard e das categorias |
| `tests/integration/` | Um arquivo por recurso: schema, importação, categorias, tetos, lançamentos, aprendizados, dashboard — módulos de `app/db/` e endpoints via `test_client` |
| `tests/e2e/` | Fluxos de vários passos: importar → categorizar → sugerir → reimportar → dashboard |

Configuração em `pyproject.toml` (`pythonpath = ["backend"]`, `--import-mode=importlib`, `--strict-markers`). Dependências de teste em `requirements-dev.txt` (`-r requirements.txt` + ferramentas), para o deploy da API não instalá-las.

**3. Isolamento e determinismo (fixtures em `tests/conftest.py`):**
- **Banco temporário em todo teste que toca dados:** `monkeypatch` em `inicializar.CAMINHO_BANCO`. Funciona porque todo acesso passa por `conectar()`, que lê o atributo na hora da chamada — nenhum módulo importa o caminho diretamente. O `financas.db` real nunca é aberto.
- **"Hoje" congelado em 2026-10-22** (`hoje_fixo`, automática): a janela de 90 dias (ADR-015) e os dias restantes (ADR-021) não quebram quando o mês vira.
- **Pasta temporária vigiada** (`pasta_temp_monitorada`, automática): o upload do PDF é gravado numa pasta do teste; se sobrar algum `.pdf`, o teste falha.
- **Factory de lançamentos** (`lancamento_manual`) que grava direto no banco, inclusive com `origem="fatura"` e datas fora da janela — os testes de lançamentos e aprendizados não dependem do PDF.

**4. A fatura real fica fora do Git e do CI.** O PDF tem dados sensíveis. Testes que o usam recebem a fixture `fatura_teste`, que lê `FATURA_PDF_PATH` e **pula o teste** se a variável não existir; esses testes ganham automaticamente o marcador `fatura_real`. O parser continua coberto no CI pelos testes unitários com `pdfplumber` simulado. Uma fatura sintética (mock do layout Bradesco) ficou como ideia para etapa futura.

**5. Convenções:** todo teste tem uma docstring de 1 linha descrevendo o cenário (aparece no relatório de falha); fronteiras e listas de entradas inválidas usam `@pytest.mark.parametrize`, com `ids` legíveis.

**6. Cobertura mínima de 80%** (`fail_under` no `pyproject.toml`), com o relatório listando as linhas descobertas. Na migração: **98,93%** (748 instruções, 8 descobertas — todas proteções contra concorrência, como `UNIQUE` disparado depois da checagem em Python).

**7. CI no GitHub Actions** (`.github/workflows/tests.yml`): a cada push (qualquer branch) e pull request, em `ubuntu-latest` com **Python 3.13** — o menor suportado, alinhado com a máquina principal; o desenvolvimento local pode usar 3.13 ou mais novo. Instala `requirements-dev.txt` e roda `pytest --cov`; o job falha se algum teste falhar ou se a cobertura ficar abaixo de 80%.

**8. Migração completa e remoção dos legados.** Todos os scripts de `backend/tests/legado/` foram portados (330 testes no total; 318 rodam no CI, 12 dependem da fatura real) e a pasta foi apagada, para ninguém rodar a versão antiga por engano.

### Justificativa

1. **Um comando** (`pytest`) valida o backend inteiro em ~1 minuto, localmente e no CI.
2. **Isolamento total** (banco e pasta temporários, data congelada): os testes são repetíveis, não dependem da máquina nem do dia, e nunca tocam dados pessoais.
3. **80% é piso, não meta:** evita regressão de cobertura sem incentivar testes artificiais; as 8 linhas descobertas exigiriam simular corridas.
4. **CI em toda branch:** permite validar uma mudança numa branch antes de levá-la à `main` — foi assim que esta própria etapa foi validada.

### Trade-offs aceitos

- O CI não exercita o PDF real: uma mudança de layout do Bradesco só é pega pelos testes `fatura_real` na máquina do dev (e pelo `total_confere` em produção, ADR-009).
- O Python mais novo (3.14) não roda no CI; só a máquina do trabalho o usa.
- A data congelada não testa o "hoje" de verdade — a lógica de data é testada com datas explícitas.

### Reabrir se:

- O layout da fatura mudar ou surgir outro banco (criar a fatura sintética para o CI).
- O frontend ganhar testes próprios (decidir se entram neste workflow ou num separado).
- O tempo da suíte passar de alguns minutos (separar testes lentos com marcador).

---

## ADR-025 — CORS: origens de desenvolvimento em lista fechada

**Data:** 2026-11-08
**Status:** Decidido

### Contexto

O frontend PWA (Etapa 12) será servido em outra origem (outra porta) e consumirá a API em `http://127.0.0.1:5000`. Sem headers CORS, o browser impede o JavaScript de ler as respostas.

### Decisões

**A. Origens em lista fechada** (`ORIGENS_PERMITIDAS`, no topo de `backend/main.py`): `localhost` e `127.0.0.1` nas portas 5500 (Live Server) e 8000 (`http.server`). As duas formas de host entram porque o browser as trata como origens diferentes.

**B. Métodos e headers no padrão permissivo do flask-cors**, aplicado a todas as rotas.

**C. `always_send=False`:** o padrão do flask-cors devolve a primeira origem da lista mesmo a quem não envia `Origin`. Sem `Origin`, a resposta sai sem headers CORS.

### Justificativa

1. Lista fechada em vez de `*`: a API lida com dados financeiros pessoais, e só estes dois servidores de desenvolvimento são usados.
2. Restringir métodos e headers não acrescentaria proteção: o frontend usa todos os verbos da API, e a lista precisaria ser mantida a cada mudança.
3. Constante no código: com 4 origens fixas de desenvolvimento, variável de ambiente seria complexidade sem uso.

### Trade-offs aceitos

- **Segurança em camadas, com a origem como camada principal:** qualquer método e header é aceito, mas só das origens da lista.
- **CORS não impede a execução, só a leitura:** a origem fora da lista recebe a resposta sem `Allow-Origin`, e quem bloqueia é o browser. PUT, DELETE e POST com JSON passam por preflight e são barrados antes do envio; POST de formulário ou multipart não tem preflight. Como a API aceita formulário e não tem autenticação, uma página maliciosa aberta na máquina do dev consegue criar lançamentos ou importar fatura em `127.0.0.1:5000`, sem ler o retorno. O risco já existia antes do CORS e é limitado ao ambiente local.
- **`file://` não funciona:** o browser envia `Origin: null`, fora da lista; o frontend precisa ser servido por um dos dois servidores.

### Reabrir se:

- Houver deploy em produção: adicionar o domínio real, considerar variável de ambiente para as origens e, junto com autenticação, exigir JSON nas escritas ou adicionar proteção CSRF.
- O frontend passar a usar outra porta ou servidor de desenvolvimento.

---

## ADR-026 — Arquitetura do frontend PWA

**Data:** 2026-11-10 (decisões, 12.1) / 2026-11-11 (implementação, 12.2)
**Status:** Decidido; A, B e F atualizadas pela [ADR-026-v2](#adr-026-v2--arquitetura-do-frontend-bibliotecas-locais-em-vendor-e-a-6ª-tela)

### Contexto

A Etapa 12 implementa o frontend PWA que consome a API Flask (CORS habilitado na Etapa 11.5, ADR-025). As decisões abaixo foram tomadas na sub-etapa 12.1, antes de qualquer código, e ajustadas no setup da 12.2 com o que a implementação revelou.

### Decisões

**A. Stack: Alpine.js (CDN)**
- HTML + CSS + JavaScript simples, sem build process
- Alpine.js 3.x via CDN para reatividade declarativa
- Zero dependências de desenvolvimento (npm/yarn)
- **(12.2) Versões exatas, nunca `@3.x`:** Alpine.js 3.17.5 e Tabler Icons 3.51.0, ambos do cdnjs, com `integrity` (SRI) e `crossorigin="anonymous"`. Atualizar é uma decisão explícita: trocar a versão e o hash juntos.

**B. Estrutura: SPA (Single Page Application)**
- Um `index.html` com as 4 telas como `<section>`
- Alpine gerencia qual seção está visível via `x-show`; `x-cloak` evita as 4 telas piscarem antes de o Alpine iniciar
- Zero recarregamento de página

**C. Estado: híbrido (store global + locais)**
- `Alpine.store('app')` para dados compartilhados: `telaAtiva`, `mes`, `ano`, `categorias`, `tetos`, além de `carregando` e `erroApi` (faixa de erro quando o backend não responde)
- Cada tela tem seu próprio estado via `Alpine.data()` (`js/telas/`)
- `trocarMes` normaliza mês fora de 1–12 (ex.: mês 13 → janeiro do ano seguinte) e recarrega os tetos, que dependem do mês (herança, ADR-013)
- **(12.2) Registro no evento `alpine:init`, sem `Alpine.start()`.** A build CDN do Alpine se inicializa sozinha ao carregar; chamar `Alpine.start()` de novo o iniciaria duas vezes. Por isso:
  - store e telas são registrados em `document.addEventListener('alpine:init', ...)`, que dispara antes de o Alpine processar o HTML;
  - a carga inicial (categorias + tetos) fica no `init()` do store, chamado automaticamente pelo Alpine;
  - ordem dos scripts, todos com `defer`: `api.js` → `telas/*.js` → `app.js` → **Alpine por último**.

**D. Chamadas à API: fetch nativo**
- Módulo `js/api.js` centraliza todas as rotas do backend
- `BASE_URL` em constante (futura variável de ambiente)
- **(12.2) Script comum, não módulo ES:** sem build, é o que deixa `api` global — inclusive no console do navegador (`await api.categorias()`), útil para depuração
- **(12.2) Tratamento no helper:** erro HTTP vira `Error("409: <mensagem do backend>")`, com o `{"erro": ...}` da API (status e dados também ficam no objeto do erro); respostas 204 (DELETE) não são lidas como JSON; o upload da fatura usa `FormData` sem `Content-Type` manual (o navegador gera o boundary do multipart). Falha de rede (`TypeError`) vira mensagem amigável no store.

**E. Design system: minimalista preto-e-branco com arquitetura futura**
- Visual E1 (P&B) implementado agora
- Variáveis CSS em 3 camadas: **base** (cores primitivas), **tema** (papéis: fundo, texto, borda, estados do teto) e **categorias** (uma por macro); componentes usam só tema e categorias
- Camada de categorias existe, mas aponta para o neutro na v1 (preparo para E2)
- Camada de tema prepara o dark mode futuro (E3)
- Espaçamento em múltiplos de 4px; fonte do sistema e monoespaçada (tabular) para números

**F. Navegação: bottom bar fixa**
- Barra inferior com 5 posições: Dashboard, Histórico, **+** (Registrar), Importar, Configurações
- Botão + destacado (preto sólido, circular, 48px)
- Ícones Tabler via webfont
- **(12.2) Acessibilidade:** `<button>` reais com `aria-label` (só ícone) e `aria-current="page"` na tela ativa; foco visível por teclado. Configurações aparece desativada (`disabled`, "Em breve") até a tela existir
- **(12.2) Safe area:** a barra e o conteúdo usam `env(safe-area-inset-bottom)` — a barra não fica sob a área de gestos do iPhone e não cobre o fim do conteúdo

### Justificativa

1. Stack simples casa com o princípio "fricção baixa" da v1
2. SPA é essencial para a sensação de app nativo
3. Estado híbrido evita duplicação (tudo local) e inchaço (tudo global)
4. fetch nativo evita dependência externa para operações simples
5. E1 com arquitetura futura = velocidade agora + preparo para evoluir sem retrabalho
6. Bottom bar é o padrão mobile ergonomicamente superior
7. Versões exatas + SRI: um CDN comprometido ou uma versão nova com mudança incompatível não altera o app em silêncio

### Validação (12.2)

- Por linha de comando: arquivos servidos na porta 5500; CORS conferido com `Origin: http://127.0.0.1:5500` e `http://localhost:5500` (GET e preflight de POST com JSON) e recusado para origem não listada
- No navegador: console sem erros, navegação entre as 4 telas, destaque da tela ativa, `await api.categorias()` retornando as 8 macro e o store exibindo "8 categorias carregadas da API"
- Sem testes automatizados de frontend nesta etapa (etapa própria futura); o CI continua validando o backend

### Trade-offs aceitos

- Alpine.js e Tabler Icons são dependências externas via CDN
- **Offline (Etapa 12.7, Service Worker):** os arquivos de CDN precisarão entrar no cache do Service Worker ou virar cópia local (vendor) para o app funcionar offline. No Tabler 3.51, o CSS carrega a fonte dividida em dezenas de `.woff2` sob demanda — o cache precisa cobri-los (ou usar só os ícones necessários)
- SPA precisa de "mini-router" manual (Alpine `x-show` resolve)
- O mini-router não lida com o botão voltar do navegador nem com links diretos para uma tela (aceito para a v1)
- CSS mais estruturado hoje = mais linhas, mas preparado para evoluir
- Sem build, o JavaScript fica em escopo global compartilhado entre scripts — `api.js` usa uma IIFE e expõe só `window.api`
- Sem Node na máquina do trabalho, não há checagem de sintaxe JS por linha de comando: a validação é pelo console do navegador

### Reabrir se:

- O volume de código JS crescer muito (> 1000 linhas) — considerar um framework completo
- A PWA for validada e Gabriel decidir evoluir sem Flutter — migrar para React/Vue
- Aparecer necessidade de deep links (URL por tela) — adicionar `history.pushState`
- A arquitetura E2 (cores por categoria) for pedida — etapa própria
- A arquitetura E3 (dark mode) for pedida — etapa própria
- Chegar a Etapa 12.7 — decidir cache vs. vendor dos CDNs; incluir `manifest.json`, ícones e `favicon` (hoje o `favicon.ico` dá 404, sem efeito no app)

---

## ADR-027 — Dashboard: exibição, estados e formatação

**Data:** 2026-11-11 (decisões e implementação, 12.3)
**Status:** Decidido

### Contexto

Primeira tela do frontend com dados reais. O backend já calcula e ordena tudo em `GET /dashboard` (ADRs 021–023): hero, breakdown das 8 macro + "Sem categoria" e os 3 últimos lançamentos. O frontend **só exibe**: não recalcula valores nem reordena categorias. Os nomes de campo usados são os do `dashboard.py` (ex.: "sem nenhum teto" é `hero.total_teto === 0`; `convite_definir_teto` existe por categoria, não no hero).

### Decisões

**A. Navegação de mês compartilhada com o store**
- Chevrons ‹ › no cabeçalho chamam `$store.app.trocarMes` (que já trata a virada dez → jan); o mês exibido é o do store, o mesmo das outras telas.
- Fora do mês atual, faixa discreta "Mês encerrado" ou "Mês futuro" com o atalho "Voltar para hoje"; no mês atual, não aparece.
- Cabeçalho "Olá, Gabriel" (`NOME_USUARIO`, v1 monousuário) e o mês por extenso ("Novembro 2026").

**B. Hero**
- **Com tetos:** "R$ X de R$ Y" com `gasto_com_teto` / `total_teto`, barra pelo `status` do hero e "N% do orçamento · <prazo>". Prazo: "faltam N dias" (ou "falta 1 dia" / "último dia do mês"), "mês fechado" no passado, "mês ainda não começou" no futuro.
- **Tetos parciais:** a barra mede só o gasto com teto; abaixo, "Em categorias sem teto: + R$ Z" (`gasto_sem_teto`) e "Total do mês: R$ T" — o total real nunca some (ADR-022).
- **Sem nenhum teto:** total do mês, sem barra, e convite só em texto: "Defina tetos por categoria para saber se está no controle."
- Barras limitadas a 100% de largura.

**C. Lista de categorias (na ordem do backend, ADR-023)**
- Visíveis: gasto > 0 **ou** teto definido. Cada linha: nome, "R$ gasto de R$ teto" e mini-barra pela cor do status (`quase_no_teto` usa as variáveis de "alerta"); estourada mostra "+R$ X acima do teto"; com gasto e sem teto, "R$ X · sem teto", sem barra.
- Teto 0 com gasto (percentual `null`, ADR-022): barra cheia vermelha. Teto 0 sem gasto: barra vazia.
- "Sem categoria" com valor aparece no fim da lista visível como "R$ X · N para categorizar"; com 0, vai para o recolhido.
- As demais (sem gasto e sem teto) ficam numa linha "N categorias sem movimento", que expande ao tocar. Em mês vazio, essa linha não aparece.
- A borda esquerda de cada categoria usa a camada 3 do CSS (`--cor-cat-*`, neutra na v1 — pronta para E2).

**D. Estados visualmente distintos**
- **Primeira carga** (sem dados ainda): "Carregando…".
- **Troca de mês:** o conteúdo anterior fica com opacidade reduzida até o novo chegar (sem piscar).
- **Erro:** faixa vermelha do store (ADR-026) + botão "Tentar de novo" na tela; uma busca bem-sucedida limpa a faixa.
- **Mês vazio** (todas as categorias com `quantidade` 0): hero em R$ 0,00 e "Nenhum gasto em <mês> ainda. Toque no + para registrar."

**E. Formatação centralizada em `js/util/formatadores.js`** (`window.formatar`, script comum como o `api.js`):
- `dinheiro` com `Intl.NumberFormat('pt-BR', BRL)` → "R$ 1.240,50" (espaço inquebrável após o "R$").
- `percentual` inteiro **arredondado para baixo**: 99,6% não aparece como "100%" sem o teto ter sido atingido.
- `dataCurta` **fatia o texto** "2026-11-03" → "03/11", sem `Date`: `new Date("2026-11-03")` é UTC e mostraria 02/11 no fuso de Brasília.
- `mes` monta `new Date(ano, mes - 1, 1)` (fuso local) → "Novembro 2026".
- Valores em fonte monoespaçada (classe `.numero`).

**F. Atualização sem cache**
- Busca `/dashboard` quando a tela fica visível e quando o mês muda.
- **(12.3) Uma chave única `ano-mes`** no `$watch`: na virada dez → jan, mês e ano mudam juntos e duas observações separadas disparariam duas buscas.
- **(12.3) Tela escondida não busca:** se o mês mudar em outra tela, o Dashboard recarrega ao voltar a ficar visível.
- **(12.3) Número de sequência:** só a resposta da busca mais recente é aplicada — cliques rápidos nos chevrons não deixam um mês antigo sobrescrever o atual.

### Justificativa

1. Exibir sem recalcular mantém uma única fonte de verdade (o backend testado, ADR-024) — o frontend não diverge dos números.
2. Mostrar o total real ao lado do gasto com teto evita a leitura enganosa de um hero "folgado" que esconde gasto fora do orçamento.
3. Recolher as categorias zeradas mantém o foco no que tem movimento, sem esconder que elas existem.
4. Estados distintos evitam tela em branco ou piscando — a troca de mês parece instantânea.
5. Formatação centralizada evita divergência entre telas e o erro clássico de fuso com datas ISO.

### Validação (12.3)

- **Headless (Edge):** a tela foi renderizada de verdade com a API real e com a demonstração, em 6 cenários (mês com tetos parciais e estouros, mês vazio com tetos herdados, mês futuro, mês sem tetos, mês atual vazio, API fora do ar), conferidos por screenshot.
- **Navegador (Gabriel):** os dois modos do roteiro, virada de ano com uma única requisição, cliques rápidos, console sem erros e largura de celular sem corte.
- **Backend inalterado:** 338 testes passando.

### Ferramenta de demonstração

`scripts/demo_dashboard.py` sobe a API num banco **novo, com dados fictícios** (nunca abre nem copia o `financas.db` real), com todos os cenários relativos ao mês atual — serve para testar as telas e demonstrar o app sem dados pessoais. Aceita `--porta` e **recusa porta ocupada**: no Windows, o Flask sobe numa porta já em uso sem acusar erro, e as requisições iriam para o outro servidor (com o banco real). Não é coletado pelo pytest nem entra na cobertura.

### Trade-offs aceitos

- **Duas requisições por troca de mês** (`/tetos` pelo store e `/dashboard` pela tela); o Dashboard não usa os tetos do store hoje, mas as próximas telas vão usar.
- **Sem skeleton:** a primeira carga é só "Carregando…" — suficiente com a API local.
- **Convite sem botão** enquanto a tela de editar tetos não existir.
- **Sem cache:** toda visita refaz a busca.
- **Amarelo de alerta** (`--amarelo-dark`) com aparência de mostarda na barra.
- **"R$ 0,00 de R$ 0,00"** para teto zero sem gasto.
- Lançamentos importados aparecem com o dia 01 (ADR-007), o que pode estranhar à primeira vista.
- A validação headless não cobre cliques nem larguras abaixo de ~500 px (limite do Windows); esses ficam no teste manual.

### Reabrir se:

- Registrar e Histórico existirem: rever as duas requisições por troca de mês (se ninguém usar os tetos do store, buscar só sob demanda).
- A rede hospedada deixar a primeira carga lenta: skeleton no polimento.
- A tela de tetos existir: botão no convite.
- O recarregamento ficar perceptível: cache por mês, invalidado nas escritas.
- Polimento visual: revisar o tom do amarelo de alerta; trocar "R$ 0,00 de R$ 0,00" por um texto como "sem gastos permitidos".

---

## ADR-028 — Registrar gasto: descrição automática, subcategoria obrigatória e máscara de centavos

**Data:** 2026-11-19 (decisões e implementação, 12.4)
**Status:** Decidido

### Contexto

Critério 1 da v1: registrar um gasto em **menos de 10 segundos**. A tela abre pelo botão + central e grava com `POST /lancamentos` (ADR-015). O backend exige `descricao`, aceita `valor` 0 e trata `subcategoria_id` como opcional; as regras abaixo, mais estritas, ficam no frontend. Etapa só de frontend: o backend não mudou.

### Decisões

**A. Descrição opcional**
- Vazia (ou só espaços) envia o **nome da subcategoria**, que aparece como placeholder do campo.
- Nota opcional atrás de uma pill "Adicionar nota" (até 500 caracteres, como no backend).

**B. Subcategoria obrigatória**
- Grade 4x2 das macro na ordem canônica (ADR-005), com ícones Tabler: `ti-tools-kitchen-2`, `ti-confetti`, `ti-shopping-bag`, `ti-heartbeat`, `ti-school`, `ti-ball-football`, `ti-car`, `ti-dots`. Escolhas marcadas com `aria-pressed`.
- Subcategorias em pills, na ordem da API (alfabética, ADR-012). Trocar de macro limpa a subcategoria.
- Macro sem subcategoria abre direto a criação.
- "Salvar gasto" só fica ativo com valor > 0, subcategoria e data válida. Abaixo do botão, o que falta: "Informe o valor", "Escolha a subcategoria", "Escolha uma data dos últimos 90 dias".

**C. Depois de salvar**
- Volta ao Dashboard **no mês da data do gasto** (`trocarMes`). Um gasto com "Outra data" no mês passado leva ao mês passado.
- Aviso global por ~5s, "Gasto salvo · R$ X em Sub · Desfazer", numa região `aria-live="polite"` que fica sempre no DOM.
- **Desfazer** faz `DELETE` e incrementa `$store.app.revisao`. O Dashboard observa esse contador e recarrega. Depois aparece "Gasto desfeito" por 3s.
- Botão desativado durante o envio: duplo clique não grava duas vezes.
- Erro no envio fica na própria tela e o botão volta a ficar ativo.

**D. Valor com máscara de centavos**
- Guardado como **inteiro de centavos** (3250 → R$ 32,50), sem erro de ponto flutuante até a divisão no envio.
- `inputmode="numeric"`, máximo de 9 dígitos (R$ 9.999.999,99), zeros à esquerda descartados, zero não salva, cursor sempre no fim.
- **Só o evento `input`, nunca `keydown`:** no teclado virtual do Android (Gboard, Samsung) o `keydown` chega com `keyCode 229`, sem a tecla real. A cada mudança, os dígitos do campo viram o novo valor e o campo é reescrito. Isso cobre teclado físico, virtual, colar ("R$ 1.234,56" → R$ 1.234,56) e apagar.
- O campo é reescrito à mão (não por `x-model`): se os centavos não mudam (ex.: digitou uma letra), o Alpine não re-renderizaria e a letra ficaria na tela.

**E. Data**
- Pills Hoje / Ontem / Outra data. "Outra data" abre um `<input type="date">` com `min` = hoje − 90 e `max` = hoje (janela da ADR-015).
- Datas sempre locais, com a nova `formatar.dataIso` (nunca `toISOString()`, que é UTC e depois das 21h em Brasília daria o dia seguinte).
- O intervalo é conferido de novo no envio, com o relógio daquele momento (o dia pode virar com o app aberto).

**F. Criação inline de subcategoria**
- O "+" abre um campo inline "Criar e usar" (Enter cria, Esc cancela). A subcategoria criada já fica selecionada, e o store recarrega as categorias para todas as telas.
- **409 (nome repetido):** a resposta não traz o `id`. O frontend recarrega `/categorias/macro`, acha o nome na macro com `NFC + minúsculas` (como a ADR-012 no backend, que usa `casefold`; para nomes em português o resultado é o mesmo) e seleciona a existente, com o aviso "já existia e foi selecionada".

**G. Foco automático (desvio declarado na 12.4)**
- O briefing previa `$watch` + `$nextTick` → `focus()`. Na implementação, **o foco falhava sem erro, inclusive no desktop**: o `x-show` do Alpine só exibe o elemento **no quadro seguinte** (`requestAnimationFrame`; `setTimeout` com a aba oculta), depois do `$nextTick`, e um `focus()` num elemento ainda com `display: none` é ignorado.
- Solução: `$watch` + `$nextTick` → `focarQuandoVisivel(elemento)`, que espera com **o mesmo agendador que o Alpine usa** (rAF com a aba visível, `setTimeout` com ela oculta). Assim o callback de foco entra sempre na fila depois do que exibe o elemento (até 10 tentativas). Também é usado no nome da nova subcategoria, no input de data e na nota.
- O formulário é limpo a cada abertura da tela.

### Justificativa

1. Descrição automática e subcategoria em dois toques tiram a digitação do caminho mais comum: o fluxo é valor → macro → sub → salvar.
2. Subcategoria obrigatória evita acumular "Sem categoria" em gastos manuais, que, ao contrário da fatura, não têm sugestão automática.
3. Centavos inteiros com máscara pela direita é o padrão de apps bancários: não exige achar a vírgula no teclado numérico.
4. Levar o Dashboard ao mês do gasto mostra o efeito do registro na hora, e o Desfazer reduz o custo de um erro a um toque.
5. Tratar o 409 selecionando a existente transforma o erro em resultado útil.

### Validação (12.4)

- **Critério 1:** cronometrado no desktop com o demo (abrir → + → valor → macro → sub → salvar, com subcategoria existente): **meta de < 10 s atingida** (tempo exato não anotado), com o valor digitado sem clicar no campo (foco automático funcionando).
- **Headless (Edge, tempo real, demo na porta 5001):** roteiro automático com 51 verificações, todas OK em duas rodadas com banco limpo. Cobre máscara, grade e ícones, descrição automática, Desfazer, Ontem/Outra data e limites (hoje−91 e amanhã bloqueiam, hoje−90 libera), mês do Dashboard, criação com nome repetido em maiúsculas e em NFD, duplo envio e erro de conexão.
- O `--virtual-time-budget` do headless **não serve** para esta tela: com tempo virtual o `requestAnimationFrame` atrasa ou não dispara. O roteiro rodou em tempo real e mandou o resultado por POST a um servidor local temporário.
- **Navegador (Gabriel):** roteiro completo OK, incluindo modo celular do DevTools e erro com o demo parado.
- **Backend inalterado:** 338 testes passando.

### Trade-offs aceitos

- **Duas buscas do Dashboard** quando o salvar muda o mês (os watchers de tela e de mês disparam); a `sequencia` da ADR-027 descarta a antiga.
- **Um gasto por vez:** depois de salvar volta ao Dashboard; registrar vários em sequência exige reabrir pelo +.
- **Subcategorias em ordem alfabética**, não por uso.
- O aviso de 5s não pausa com foco ou mouse em cima.
- O 10º dígito digitado no meio do valor (cursor reposicionado à mão) descarta o último dígito, não o digitado; o cursor volta ao fim a cada mudança.
- "Salvar gasto" fica no fim do formulário; com o teclado virtual aberto, pode exigir rolagem.

### A verificar no primeiro uso real no celular (12.8/12.9)

- **Teclado abrindo sozinho:** no iOS (e em alguns Android) o `focus()` fora do próprio toque do usuário pode focar o campo **sem abrir o teclado**, e o `focarQuandoVisivel` roda um quadro depois do toque no +. Não foi possível testar nesta etapa (o `api.js` aponta para 127.0.0.1, o CORS só libera localhost, rede corporativa).
- **Alternativa, se falhar:** um campo escondido que recebe o foco **dentro do próprio handler do toque no +** (o que abre o teclado) e repassa o foco ao campo de valor quando ele ficar visível.

### Reabrir se:

- Subcategorias mais usadas primeiro fizerem falta (exige backend: contagem por subcategoria).
- Subcategoria obrigatória atrapalhar no uso real: considerar uma "Geral" automática por macro.
- Registrar vários gastos em sequência for comum: opção "salvar e registrar outro".
- O foco no celular não abrir o teclado: implementar a alternativa do campo escondido.

---

## ADR-029 — Tela de tetos: edição em lote, herança visível e gasto como referência

**Data:** 2026-11-19 (decisões e implementação, 12.7)
**Status:** Decidido; A atualizada pela [ADR-029-v2](#adr-029-v2--a-engrenagem-abre-configurações-os-tetos-ficam-no-hub)

### Contexto

Critério 5 da v1: editar o teto de uma categoria. Feita antes da 12.5 porque, sem tetos, o Dashboard não serve no uso real. O backend já resolve tudo: herança do mês anterior mais recente em runtime (ADR-013), `PUT /tetos` como upsert e `DELETE` que devolve o mês à herança (ADR-014), e teto 0 diferente de "sem teto" (ADR-022). O frontend exibe e envia; não recalcula herança nem gasto. Etapa só de frontend.

### Decisões

**A. Acesso**
- A engrenagem da barra inferior deixa de estar desativada e abre "Tetos por categoria" (`aria-label`/`title`, `aria-current`).
- O convite do Dashboard sem nenhum teto ganha o botão "Definir tetos", que abre a tela no mesmo mês.

**B. Mês compartilhado**
- A tela edita o mês do store (o mesmo do Dashboard), com os chevrons ‹ › e o mês por extenso.
- Texto fixo: "Um teto vale para os meses seguintes até você mudar."

**C. Lista das 8 macro, edição em lote**
- Ordem canônica (ADR-005). Cada linha tem nome, campo de valor e uma linha de contexto: `<origem> [· não gastar nada] · gasto R$ X`, em que a origem é "definido neste mês", "herdado de <Mês Ano>" (`origem_mes`/`origem_ano`) ou "sem teto".
- O gasto vem do `/dashboard` do mesmo mês, sem recálculo.
- Visual: herdado com borda tracejada e valor em texto secundário; alterado e não salvo com borda de 2px na cor primária e a marca "Alterado"; falha com borda e mensagem na cor de estourado. Só variáveis de tema.
- Um único botão "Salvar tetos (N alterados)", ativo só com alterações, mais o link "Descartar alterações". Envia só as linhas alteradas.
- **Máscara de centavos compartilhada** com o Registrar, extraída para `js/util/mascara.js` (`window.mascaraCentavos`), sem duplicar a lógica da ADR-028 (só o evento `input`).

**D. Voltar a herdar (no lote)**
- Só em teto **definido neste mês**. A linha fica marcada "Volta a herdar ao salvar · Desfazer", conta no N, e o `DELETE /tetos` só sai no "Salvar". Regra única: **nada é gravado até salvar**, e "Descartar" também desfaz isso.
- Teto herdado ou sem teto não tem essa ação (o DELETE daria 404, ADR-014).

**E. Campo vazio × R$ 0 (menos ambíguo)**
- **Campo vazio = sem alteração**, em qualquer linha. Apagar tudo deixa o campo vazio enquanto se edita; ao sair, ele volta a mostrar o valor original.
- **R$ 0 só digitando 0.** Digitar ou colar "0" vira R$ 0,00 explícito ("não gastar nada"); apagar até não sobrar dígito nunca vira zero. A diferença vem do `inputType` do evento `input` (`delete…` × `insert…`), que também existe nos teclados do Android.
- Digitar o mesmo valor que a linha já tem (inclusive o herdado) não conta como alteração.

**F. Alterações não salvas ao sair (sem diálogo do navegador)**
- Com alterações, os chevrons e a barra inferior não navegam. A tentativa vira `navegacaoPendente` no store e aparece a faixa inline "N alterações não salvas · Salvar e continuar · Descartar · ×".
- "Salvar e continuar" executa a navegação **só se tudo salvar**. "Descartar" volta aos originais e navega. "×" cancela e continua editando.
- A guarda fica em `mostrarTela` do store, que pergunta à tela de Tetos quantas alterações há (`alteracoesNaoSalvas`).

**G. Salvar em sequência, com falha parcial tratada**
- As requisições saem **uma por vez**, não em paralelo: o SQLite serializa escritas, e PUTs simultâneos poderiam esperar a vez ou falhar com "database is locked", gerando uma falha parcial artificial. Com no máximo 8 requisições locais, o custo é desprezível.
- As linhas que deram certo viram o novo original. As que falharam mantêm o valor digitado e a marca de alterada, com "Não salvou: <motivo>" na própria linha. Mensagem geral: "2 de 3 tetos salvos. 1 não salvou: confira a linha marcada e tente de novo."
- Com pelo menos um sucesso: recarrega os tetos (atualizando o store e preservando as linhas que falharam) e faz `revisao++` (o Dashboard observa, ADR-028).

### Justificativa

1. Lote com um botão só: definir os tetos do mês é uma tarefa de uma vez só, e o contador deixa claro o que vai ser gravado.
2. Herança visível (origem + borda tracejada) mostra o que foi decidido e o que é automático, como pede a ADR-013.
3. O gasto ao lado do teto dá a referência para decidir o valor sem trocar de tela.
4. "Campo vazio = sem alteração" evita que apagar vire "não gastar nada" por acidente; zero é sempre uma decisão explícita (ADR-022).
5. A faixa inline protege as alterações sem `confirm()`, que bloqueia a página e não segue o visual do app.

### Validação (12.7)

- **Headless (Edge, tempo real, demo na 5001):** 46 verificações dos tetos, todas OK em duas rodadas com banco limpo. Cobre contexto e visual, zero explícito × apagar, mesmo valor herdado, guarda (chevron, barra, ×, Salvar e continuar, Descartar), falha parcial simulada com **no máximo 1 requisição em voo**, herança no mês seguinte, Voltar a herdar (com Desfazer), reflexo no Dashboard, gasto de referência e convite.
- **Regressão da 12.4:** 51 de 51 OK com a máscara extraída.
- **Navegador (Gabriel):** roteiro completo OK, incluindo os casos de zero e a largura de celular.
- **Backend inalterado:** 338 testes passando.

### Limitações (pendências de backend, depois da v1)

- **Não dá para tornar "sem teto daqui em diante" uma categoria que herda teto.** O `PUT /tetos` não aceita `null`, e o `DELETE` só apaga o teto do mês exato (a herança do anterior continua valendo). R$ 0 significa "não gastar nada", não "sem teto". Resolver exige o backend gravar um marcador de "sem teto" que interrompa a herança.
- **Não dá para "congelar" um valor herdado.** Digitar o mesmo valor herdado não conta como alteração, então o mês continua herdando. Só importa se um mês anterior for alterado depois (a mudança se propaga, ADR-013); é raro, e contornável definindo outro valor.

### Trade-offs aceitos

- **Fechar ou recarregar a aba perde as alterações:** sem `beforeunload`, que mostraria um diálogo do navegador.
- **Duas buscas de `/tetos` ao trocar de mês na tela** (a do `trocarMes` do store e a da tela, que também traz o `/dashboard`).
- **Linha definida e alterada mostra também "Voltar a herdar":** clicar descarta a edição e marca para herdar. Duas ações na mesma linha, mas as duas são válidas.
- **Borda tracejada discreta** (cor de borda do tema) nas herdadas.
- O cursor sempre no fim do campo (como no Registrar): para trocar um valor herdado, apaga-se e digita-se.

### Reabrir se:

- O backend ganhar "sem teto daqui em diante" (marcador que interrompe a herança): ação "Remover teto" na linha.
- "Congelar" um mês fizer falta: considerar que salvar o mesmo valor herdado conte como alteração.
- A borda tracejada não bastar para distinguir herdado no uso real: reforçar no polimento.
- Perder alterações ao fechar a aba acontecer na prática: rascunho local (`localStorage`) em vez de diálogo.
- O backend ganhar escrita em lote: trocar a sequência de PUTs por uma requisição só.

---

## ADR-030 — Histórico: agrupamento por macro, edição reaproveitando o Registrar e aprendizado só em importados

**Data:** 2026-11-19 (decisões e implementação, 12.5)
**Status:** Decidido

### Contexto

Critério 4 da v1: voltar 2 meses no histórico e ver uma categoria. O backend já entrega tudo: `GET /lancamentos` (data desc, com `subcategoria_sugerida`, ADR-018), `PUT` que só aplica o que mudou e trava data/descrição/valor de importados (ADR-016), `POST /lancamentos/<id>/categorizar` que categoriza e ensina (ADRs 017, 019 e 020), `DELETE` definitivo, e os totais por macro no `/dashboard` (ADR-021). Etapa de frontend; os desvios fora dela estão na seção própria abaixo.

### Decisões

**A. Lista agrupada por macro, com os números do backend**
- Mês do store, com chevrons e a faixa "Mês encerrado/futuro", como no Dashboard e nos Tetos.
- **Os grupos são as categorias do `/dashboard`** com `quantidade > 0`: nome, quantidade e total vêm de lá, sem soma no frontend. Ordenar pelo `gasto` (maior primeiro, empate na ordem do backend) é só exibição. "Sem categoria" fica sempre por último.
- As 2 maiores ficam abertas, o resto recolhido; "Sem categoria" fica aberta quando tem itens. Ao trocar de mês, volta ao padrão; na mesma visita, o que o usuário abriu ou fechou é mantido.
- Os itens são distribuídos por `categoria_macro_id`, na ordem da API (data desc). Cabeçalho do grupo: "nome · quantidade · total". Topo: "N lançamentos · R$ total" (`hero.total_gasto`; N é o tamanho da lista).
- Cada item mostra descrição, valor e "data curta · subcategoria · origem (manual/fatura)". Tocar revela "Editar · Apagar" (um item por vez). Ao voltar para a tela, as ações ficam fechadas.
- Estados: primeira carga, atualização, erro com "Tentar de novo", e mês vazio ("Nenhum lançamento em <mês>.").
- **Toda mudança recarrega a lista e o `/dashboard` juntos** (o Histórico observa `revisao`): depois de Aceitar ou Apagar, "Sem categoria", os grupos e o topo já refletem a mudança.

**B. Edição reaproveitando o Registrar**
- O store guarda `lancamentoEmEdicao` (o objeto do GET). `editarLancamento(l)` preenche e abre o Registrar; o botão + chama `novoGasto()`, que limpa a edição, inclusive no meio de uma. Sair do Registrar também limpa.
- O Registrar observa a chave `tela|idEmEdição` e, ao abrir, **preenche** (edição) ou **limpa** (novo), com a mesma máscara (ADR-028/029), grade, criação de subcategoria e regras de "o que falta".
- O `salvar()` só escolhe o caminho: **`criar()` é o código da 12.4, intacto**, e **`atualizar()` é novo**. Os 51 testes da 12.4 seguem passando sem mudança.
- Edição: título "Editar gasto", "Salvar alterações", "Cancelar" (volta ao Histórico) e foco no valor só em manual. Manda só o que mudou; se nada mudou, volta sem requisição.
- **Importado (ADR-016):** valor, descrição e data travados (data mostrada como texto, "data da fatura"), com "Veio da fatura: só categoria e nota podem mudar". A regra "valor > 0" não se aplica.
- Ao salvar, volta ao Histórico no mesmo mês, com o aviso "Gasto atualizado", sem Desfazer.

**C. Aprendizado só em importados; Aceitar sempre ensina**
- **Importado** com subcategoria trocada: `POST categorizar` (ensina, ADR-019).
- **Manual:** um único `PUT` com o que mudou; a subcategoria vai em silêncio (ADR-017).
- **Sugestão** (itens sem categoria com `subcategoria_sugerida`): "Sugestão: <sub>" com **Aceitar** (`POST categorizar`, sempre ensina, também em manual) e **Escolher** (abre a edição).

**D. Importado com subcategoria e nota alteradas: categorizar antes da nota**
- `categorizar` só aceita `subcategoria_id`, então a nota vai num `PUT` separado. Ordem: **primeiro o categorizar** (a ação principal, a que ensina), **depois o PUT da nota**.
- Se o categorizar falhar, o PUT nem é enviado; o erro fica na tela.
- Se **a nota falhar**: a categoria já salva vira a base local, o usuário continua na tela com "Categoria salva, mas a nota não: <motivo>. Toque em Salvar de novo.", e o novo Salvar **manda só a nota** (o categorizar não se repete).

**E. Data na edição de um manual**
- A pill marcada é a da data original (Hoje, Ontem, ou "Outra data" com o input preenchido).
- **A janela de 90 dias só vale se a data mudar** (ADR-015/016): a data original é sempre aceita, mesmo fora da janela. O input mantém `min` = hoje − 90 e `max` = hoje; com a original fora da janela, aparece a dica "dá para mantê-la ou trocar por uma recente".
- A data só é enviada se mudou.
- Se a data mudar de mês, a tela fica no mês exibido (o item some da lista) e o aviso diz "Gasto atualizado · agora em <Mês Ano>".

**F. Apagar com confirmação inline**
- "Apagar este gasto? Apagar · Cancelar" dentro do item, sem `confirm()`. Num importado, acrescenta "Ele volta se você reimportar a fatura." (ADR-016 × ADR-010).
- Depois de apagar: `revisao++`, e a lista e os totais recarregam.

### Justificativa

1. Números do `/dashboard`: o Histórico nunca diverge do Dashboard, e a regra "o frontend exibe, não recalcula" continua valendo.
2. Grupos pelo gasto, com os 2 maiores abertos: "ver uma categoria" (critério 4) é um toque, sem rolar por tudo.
3. Um só formulário para criar e editar: mesma máscara, grade e validação, sem duplicar código nem divergir.
4. Aprender só de importados mantém o dicionário limpo (ADR-017): descrições manuais são livres, e uma correção pontual não deve ensinar errado. Aceitar uma sugestão é uma confirmação explícita, por isso sempre ensina.
5. Categorizar antes da nota: se só uma das duas der certo, que seja a que ensina e muda os totais.

### Validação (12.5)

- **Headless (Edge, tempo real, demo na 5001):** 51 verificações do Histórico, todas OK em duas rodadas com banco limpo. Inclui critério 4, ordem e abertura dos grupos, totais depois de Aceitar e de Apagar, sugestão aparecendo no outro item igual, importado travado com falha simulada da nota (categorizar uma vez só), manual "nada mudou" sem requisição, mudança de mês, data antiga simulada e + no meio da edição.
- **Mês passado do demo intacto**, conferido pela API: hero R$ 963,45 de R$ 1.350,00, total R$ 1.314,95.
- **Regressões:** 12.4 (51/51) e 12.7 (46/46).
- **Navegador (Gabriel):** roteiro completo OK com `servidor_frontend.py` e o demo, inclusive largura de celular.
- **Backend inalterado:** 338 testes passando.

### Desvios aprovados fora do frontend

- **Semente do `scripts/demo_dashboard.py`:** 6 lançamentos no **mês retrasado** (o critério 4 caía num mês vazio), entre eles "APP DE TRANSPORTE" sem categoria, igual ao do mês passado; e um aprendizado para "LOJA ONLINE MARKETPLACE" → Roupas, com o padrão gerado por **`normalizar_padrao()` do backend**, não escrito à mão. O mês passado não mudou (os números citados na ADR-027 continuam valendo).
- **`scripts/servidor_frontend.py`:** o `python -m http.server` não manda `Cache-Control`, e o Chrome reaproveitou o `historico.js` antigo (placeholder da 12.2) com o `index.html` novo: tela em branco e `rotuloMes is not defined` no console. O script novo serve `frontend/` com **`Cache-Control: no-store`**, recusa porta ocupada (como o demo) e escuta em 127.0.0.1. Passa a ser o comando oficial do "Como rodar" no `CLAUDE.md`, com a armadilha registrada.

### Trade-offs aceitos

- **Sem descategorizar** pela edição: a subcategoria é obrigatória também ao editar (ADR-028).
- **Aviso de mudança de mês sem atalho** para o mês novo: o aviso só tem a ação Desfazer.
- **Sem Desfazer na edição nem no apagar:** a confirmação inline é a proteção (ADR-016).
- Corrigir um manual não ensina; para ensinar a partir de um manual, só aceitando uma sugestão.
- Duas requisições por carga (`/lancamentos` e `/dashboard`).

### Reabrir se:

- Ensinar a partir de manuais fizer falta: opção "lembrar para os próximos" no modo edição.
- O aviso "agora em <mês>" pedir atalho: generalizar o aviso com uma ação "Ver".
- Apagar por engano acontecer na prática: Desfazer com recriação do lançamento ou soft delete (ADR-016).
- O volume do mês deixar a lista longa: filtro por origem ou busca (a API já filtra por origem).
- Hospedar o frontend: cache com versão nos arquivos (o `no-store` é só para desenvolvimento).

---

## ADR-031 — Importação: prévia sem gravar, limite de upload e vencimento completo

**Data:** 2026-11-23 (decisões e implementação, 12.6a)
**Status:** Decidido

### Contexto

Mini-etapa de backend para a tela de importação (12.6b). A tela precisa de três coisas que o `POST /fatura/importar` não tinha: mostrar **antes de gravar** o que entraria e o que já existe, recusar com clareza um arquivo grande demais, e exibir a **data completa** do vencimento ("Fatura com vencimento em 10/10 · compras de setembro"). Nada muda na gravação: data `AAAA-MM-01` (ADR-007), competência = mês/ano do vencimento (ADR-009) e deduplicação por contagem (ADR-010).

### Decisões

**1. Prévia: `simular=true`, com a mesma função e sem nenhuma escrita**
- Campo opcional `simular` no formulário: `"true"` ou `"false"` (padrão false); qualquer outro valor dá 400, antes de processar o PDF.
- `salvar_lancamentos_fatura(..., gravar=True)`: com `gravar=False`, **o mesmo laço** decide o status de cada lançamento, e só o `INSERT` não é executado.
- **Por que isso dá exatamente o resultado da importação real:** o `m` (quantas vezes a chave já está no banco) é contado **uma vez por chave, antes de qualquer insert dessa chave**, e o status depende só de `m` e do contador de ocorrências no PDF, **nunca dos inserts** que a própria importação faz. Pular o insert não muda nenhuma decisão.
- **Por que não transação com rollback:** também reaproveitaria a regra, mas a prévia faria escritas de verdade (trava de escrita do SQLite durante a prévia) e dependeria de nunca esquecer o rollback. Com `gravar=False` a prévia **não executa nenhum SQL de escrita**: "nada gravado" é garantido pela estrutura, não por disciplina.
- A resposta tem **o mesmo formato** da importação real, com os mesmos status (`inserido` / `ignorado_duplicata`, que na prévia significam "seria inserido" / "já importado") e `"simulado": true` no topo. Toda resposta traz `simulado` (false na importação real).

**2. Limite de upload: 5 MB, com 413 em JSON**
- `MAX_CONTENT_LENGTH` = `TAMANHO_MAXIMO_UPLOAD_MB` (5) × 1024 × 1024. A fatura real tem ~200 KB: 25× de folga para faturas longas, e ainda pequeno para a memória.
- O Werkzeug levanta o 413 ao ler o upload, **antes** de qualquer PDF temporário ser criado: o arquivo grande não deixa nada para trás nem chega ao parser.
- `@app.errorhandler(RequestEntityTooLarge)` responde `413 {"erro": "arquivo maior que o limite de 5 MB"}`, no padrão da API (o do Flask é HTML). A resposta passa pelo `after_request`, então sai **com o cabeçalho CORS** e o navegador consegue lê-la (ADR-025).

**3. Vencimento completo**
- O leitor ganha `extrair_vencimento()` → `"AAAA-MM-DD"`, com a mesma regex do cabeçalho e validação por `date()` (31/02 vira `None`). `extrair_competencia()` passa a derivar dela.
- O `main.py` chama só `extrair_vencimento` e deriva mês/ano dela.
- A resposta traz `competencia.vencimento` **sempre presente** (`null` se o PDF não tiver, convenção da ADR-018): com fonte `pdf` e também com fonte `formulario` (o vencimento detectado vai junto, para a tela mostrar).

### Justificativa

1. Uma regra de deduplicação só, num lugar só: a prévia não pode divergir da importação, porque é o mesmo código.
2. Prévia sem escrita: o usuário pode simular quantas vezes quiser, sem risco e sem travar o banco.
3. Mesmos status e mesmo formato: a 12.6b usa um único renderizador para a prévia e para o resultado.
4. O 413 em JSON com CORS faz o erro chegar à tela como mensagem, não como falha de rede.
5. O vencimento completo resolve a confusão "vencimento × mês das compras" na tela, sem mexer na competência.

### Validação (12.6a)

- **pytest:** 359 testes passando, nenhum pulado (fatura real presente), cobertura de 98,97%. Novos: prévia não grava; prévia depois de importar (tudo já importado); prévia × importação real com banco parcial (contagens e status iguais, item a item); os dois "cafés" na prévia (n − m, e um manual idêntico não conta); `simular` inválido; 422 com prévia; 413 em JSON sem processar, sem gravar e sem temporário; 413 com CORS; vencimento no leitor (válido, dia ≠ mês, ausente, mês 13, 31/02) e e2e com a fatura real (`2026-10-10`, prévia batendo com a importação).
- **curl contra o demo:** prévia com 23 novos e nada gravado; importação com 23; nova prévia com 0 novos e 23 já importados; 6 MB → 413 em JSON com CORS, nada gravado e nenhum PDF temporário.
- **Servidor de desenvolvimento e o 413:** havia o risco de o Werkzeug fechar a conexão sem ler o corpo grande (o cliente veria "conexão resetada"). Não aconteceu: 413 em JSON com e sem `Expect: 100-continue` (o navegador não manda esse cabeçalho), 3 de 3. O navegador em si só será testado na 12.6b.

### Trade-offs aceitos

- Na prévia, `inserido` significa "seria inserido": a tela traduz (ex.: "novo" / "já importado").
- A prévia é um retrato do momento: se algo for importado entre a prévia e a confirmação, a importação real pode divergir dela (correta, pela mesma regra).
- A prévia processa o PDF inteiro, e a importação processa de novo (o arquivo é enviado duas vezes). Sem cache de upload no servidor, pela simplicidade.
- O limite vale para qualquer requisição da API, não só para o upload; nenhuma outra rota chega perto de 5 MB.

### Reabrir se:

- Uma fatura real passar de 5 MB (ajustar `TAMANHO_MAXIMO_UPLOAD_MB`).
- A 12.6b mostrar no navegador o reset de conexão que o curl não mostrou: a checagem de tamanho no frontend, antes de enviar, já fica prevista para a 12.6b de qualquer forma.
- O backend for hospedado: o limite passa a ser também do servidor de produção (proxy), não só do Flask.
- Enviar o arquivo duas vezes pesar: guardar o resultado da prévia no servidor com um token de confirmação.

---

## ADR-032 — Tela de importação: prévia, categorização em lista e aceitar sugestões em lote

**Data:** 2026-11-23 (decisões e implementação, 12.6b)
**Status:** Decidido

### Contexto

Último critério da v1: importar a fatura, categorizar e ver o impacto. O backend da 12.6a (ADR-031) já dá a prévia sem gravar (`simular`), o limite de 5 MB e o vencimento completo; o `POST categorizar` categoriza e ensina (ADRs 017, 019 e 020). Etapa só de frontend.

### Decisões

**A. Três passos na tela (ícone de upload da barra inferior)**
1. **Escolher o PDF.** O navegador confere a extensão `.pdf` e o **tamanho ≤ 5 MB antes de enviar** (mesmo limite da ADR-031): fora disso, a mensagem aparece na tela e nenhuma requisição sai.
2. **Prévia** (`simular=true`, nada gravado): "Vencimento DD/MM/AAAA · compras de <mês anterior> · entra em <Mês Ano>", "N novos · M já importados", o total e se confere com o total do PDF (ou o alerta "não confere: confira antes de importar"), e a lista dos novos (recolhível). **"Importar N lançamentos" é o único botão que grava.** Com N = 0: "Esta fatura já foi importada", com "Ver no Histórico de <mês>" e, se ainda houver itens dela sem categoria, "Categorizar os K que faltam".
3. **Categorizar:** a lista dos lançamentos daquela competência com origem `fatura` e sem categoria, com a barra "X de N categorizados".
- **Uma requisição dá a lista e a barra** (`GET /lancamentos?origem=fatura`): N é o tamanho, e o filtro "sem categoria" é feito no navegador, igual ao `sem_categoria=true`.
- **A lista recarrega depois de cada categorização:** como o categorizar ensina, os itens iguais ganham a sugestão na hora.

**B. Cada item e o seletor compacto**
- Descrição, valor e, nos parcelados, "Parcela X/Y · faltam Z" (`parcela_total − parcela_atual`, só exibição). A descrição aparece sem o sufixo " - Parcela X/Y" que o parser grava, porque a linha de baixo já diz a parcela.
- Com sugestão: "Sugestão: <sub>" com **Aceitar** e **Trocar**. Sem sugestão: **Escolher categoria**.
- **Seletor compacto** dentro do item (um aberto por vez): os 8 ícones de macro numa linha (sem rótulo, com `aria-label`), depois as pills de subcategoria e o "+" de criar (com o 409 da ADR-028). **Escolher (ou criar) a subcategoria já categoriza.**
- Tudo via `POST categorizar` (ensina, ADR-017), inclusive o seletor.

**C. "Aceitar N sugestões" em lote**
- Botão secundário com a contagem, abaixo da barra. Categoriza as sugeridas **em sequência**, uma requisição por vez (como os tetos, ADR-029).
- Falha parcial: "5 de 6 sugestões aceitas. 1 falhou: confira o item marcado e tente de novo"; a falha fica marcada no item, e a lista recarrega com o que deu certo.

**D. Sair a qualquer momento**
- **"Terminar depois"** e, ao concluir, **"Ver no Dashboard"** levam ao Dashboard **do mês da competência importada** (`trocarMes` antes de mostrar a tela). O que faltar fica em "Sem categoria" no Histórico e no Dashboard.
- **Sair e voltar retoma a lista:** o store guarda `importacaoEmAndamento = { mes, ano, vencimento }`. "Terminar depois" mantém; "Ver no Dashboard" (tudo categorizado) e "Importar outra fatura" encerram. **Só em memória:** recarregar a página volta ao passo 1 (os pendentes seguem acessíveis pelo Histórico ou por "Categorizar os K que faltam").

**E. Vencimento não detectado (422)**
- Em vez da prévia: "Não deu para ler o vencimento desta fatura. Em que mês ela entra?", com **dois `<select>` (mês e ano)**, começando no mês do store. O arquivo fica guardado em memória e é reenviado com `mes`/`ano`, tanto na prévia quanto na importação. Selects, e não `<input type="month">`, que o Firefox do desktop não tem.
- O cabeçalho passa a terminar em "(mês informado)".

**F. Seletor de categoria compartilhado com o Registrar**
- **Só a lógica** foi extraída para `js/util/seletor-categoria.js` (`seletorCategoria()`): macro, subcategoria, criação inline e o 409 da ADR-012, mais `focarQuandoVisivel` (ADR-028 G). O Registrar e a Importar a usam; os nomes de campo não mudaram.
- A mescla com cada tela **copia os descritores** (`mesclarComponente`, com `Object.getOwnPropertyDescriptors`): um `{...spread}` avaliaria os getters (como `subSelecionada`) uma vez só, e eles parariam de reagir.
- Gancho opcional `depoisDeEscolherSub(id)`: a Importar categoriza ao escolher; o Registrar não define e só seleciona.
- **O markup não é compartilhado:** a grade grande do Registrar ficou intacta, e a Importar tem o seletor compacto. Sem build, o Alpine não tem componente de template; duplicar só o HTML é o caminho mais seguro.

### "Compras de <mês anterior>" é aproximação

O cabeçalho diz "compras de setembro" para a fatura que vence em 10/10. A fatura do Bradesco fecha por volta do dia 27, então parte das compras é do fim do mês antes desse (ex.: de 27/08 a 31/08 numa fatura "de setembro"). É um texto de orientação para a confusão vencimento × mês das compras (ADR-009), não um dado exato; a competência continua sendo o mês do vencimento.

### Justificativa

1. Prévia antes de gravar: o usuário vê vencimento, quantidade e conferência do total antes de qualquer escrita, e uma fatura lida errada nunca entra.
2. Categorizar em lista, com a barra: categorizar 20 a 50 itens é a parte longa; a lista ordenada, o Aceitar em um toque e o lote reduzem isso a poucos toques depois da primeira fatura.
3. Tudo ensina: na importação, cada escolha é uma confirmação explícita de "essa loja é dessa categoria" (ADR-017).
4. Sair a qualquer momento sem perder nada: o que falta é visível em "Sem categoria".
5. Uma só lógica de seletor: o Registrar e a Importar não divergem nas regras de criação e do 409.

### Validação (12.6b)

- **Headless (Edge, tempo real, demo na 5001, fatura de teste via `FATURA_PDF_PATH` servida sem cópia):** 45 verificações da importação, todas OK em duas rodadas. Cobre: não-PDF e 6 MB recusados sem requisição; 422 com os selects; cabeçalho, contagens e "confere"; prévia sem gravar; importação; barra; texto de parcela; sair e voltar retomando; Aceitar; seletor compacto com criação e 409 (e o item igual de outro mês ganhando a sugestão); "Aceitar 3" em sequência com falha parcial simulada; "Terminar depois" e "Ver no Dashboard" no mês da competência; N = 0 com ida ao Histórico.
- **Regressões:** 12.4 (51/51), 12.5 (51/51) e 12.7 (46/46), depois da extração do seletor. `pytest`: 359 passando (backend inalterado).
- **Navegador (Gabriel), parte (a) com o demo:** roteiro completo OK.
- **Parte (b), uso real com o backend normal:** 7 faturas reais importadas, todas com "confere com a fatura" na prévia, cada uma no mês do próprio vencimento e sem duplicatas (com backup do banco antes). Duas faturas categorizadas pela tela, com subcategorias novas criadas pelo "+" e sugestões aceitas nas lojas repetidas: o aprendizado já tinha padrões com confiança > 1 ao fim do teste.
- **Só no PC:** toda a validação até aqui foi no desktop (headless e Chrome; o modo celular do DevTools testou só a largura). Toque, teclado virtual e foco no celular ficam para a 12.8/12.9.

### Trade-offs aceitos

- **A categorização em andamento fica só em memória:** recarregar a página volta ao passo 1.
- **O PDF é enviado duas vezes** (prévia e importação), como já previsto na ADR-031.
- **A barra conta todos os itens de fatura da competência**, inclusive os de importações anteriores do mesmo mês (na prática, a mesma fatura).
- **Lista sem ordenação própria:** segue a do `GET /lancamentos` (data desc, id desc).
- O markup do seletor existe em dois lugares (Registrar e Importar); a lógica é uma só.
- "Compras de <mês anterior>" é aproximação (seção própria acima).

### Reabrir se:

- Recarregar a página no meio da categorização acontecer na prática: guardar a competência em andamento no `localStorage`.
- O lote de sugestões ficar lento com muitas faturas: endpoint de categorização em lote no backend.
- O uso real mostrar sugestões erradas aceitas no lote: "Aceitar N" pedir revisão antes, ou só aceitar as de confiança alta (ADR-020).
- O celular (12.8/12.9) mostrar problemas no seletor compacto (alvos de toque de 8 ícones numa linha em 360 px).
- Outro banco for suportado: o "compras de <mês anterior>" depende do fechamento do Bradesco.

---

## ADR-026-v2 — Arquitetura do frontend: bibliotecas locais em vendor/ e a 6ª tela

**Data:** 2026-11-25 (decisões e implementação, 12.8a) / 2026-12-01 (validação)
**Status:** Decidido
**Atualiza:** [ADR-026](#adr-026--arquitetura-do-frontend-pwa) — decisões A (bibliotecas), B (telas) e F (barra). O resto da ADR-026 continua valendo.

### Contexto

A ADR-026 trazia Alpine.js 3.17.5 e Tabler Icons 3.51.0 do cdnjs, com SRI, e já previa no "Reabrir se" decidir entre cache e cópia local (vendor) quando o app virasse PWA. Na 12.8a, a casca offline (ADR-033) precisa abrir sem rede: a CDN deixa de servir. Além disso, a ADR-026 fala em 4 telas: antes da 12.8a o app já tinha 5 `<section>` (os Tetos entraram na 12.7), e a 6ª, Configurações, nasce nesta etapa.

### Decisões

**A. Bibliotecas locais em `frontend/vendor/`, no lugar da CDN**
- `vendor/alpinejs-3.17.5/cdn.min.js` e `vendor/tabler-icons-3.51.0/` (CSS + `fonts/tabler-icons.woff2`), **mesmas versões de antes**, com a versão no nome da pasta.
- Licenças junto: `LICENSE.md` do Alpine (tag `v3.17.5` do repositório oficial; o pacote do npm não traz o arquivo) e `LICENSE` do Tabler (pacote do npm). Ambas MIT.
- `vendor/LEIAME.md` registra, para cada arquivo, a origem, o tamanho, o SHA-256 e a prova.

**B. Prova de origem de cada arquivo (feita na entrada)**
- **Alpine `cdn.min.js` e o CSS do Tabler:** o SHA-512 do arquivo baixado é **igual ao SRI que o `index.html` já usava**. Prova de que são exatamente os arquivos de antes.
- **Fonte do Tabler (`tabler-icons.woff2`) e `LICENSE`:** extraídos do pacote `@tabler/icons-webfont@3.51.0` do registry do npm, cujo SHA-512 é **igual ao `dist.integrity` publicado pelo registry**. Conferência cruzada: o woff2 do pacote é byte a byte igual ao do cdnjs na mesma versão.

**C. Sem SRI nos arquivos locais**
- O SRI protege contra um servidor **de terceiros** trocar o arquivo. Os arquivos agora vêm **da mesma origem** do app, junto com o `index.html` que os referencia: quem pudesse trocar um poderia trocar o outro, e o SRI não acrescentaria proteção.
- A integridade fica com: o **Git** (qualquer mudança aparece no diff e na revisão), a **conferência na entrada** (decisão B) e o **carimbo da casca** (ADR-033), que faz o CI falhar se um arquivo do `vendor/` mudar sem uma versão nova do cache.

**D. Tabler: só woff2, num único `@font-face`**
- O CSS do Tabler 3.51 divide a fonte em **48 `@font-face`**, cada um com o seu woff2 e um `unicode-range`. O CSS local passou a ter **um único `@font-face`**, apontando para a fonte completa num arquivo só (511.560 bytes). As **5.296 classes `.ti-*` ficam intactas**, assim como o comentário de licença; nada mais mudou (o ajuste está descrito no `vendor/LEIAME.md`).
- Só o formato woff2 (sem woff nem ttf): é suportado por todos os navegadores-alvo.

**E. Telas: 6 `<section>`** (substitui "as 4 telas" da ADR-026 B)
- Dashboard, Registrar, Tetos (12.7), **Configurações** (12.8a), Histórico e Importar. A barra inferior continua com 5 posições; a engrenagem abre Configurações, e os Tetos ficam dentro dela (ADR-029-v2).

### Alternativas descartadas

- **B1 — continuar na CDN e o Service Worker guardar as respostas dela:** as respostas de outra origem exigem cuidado com CORS e respostas opacas, a casca dependeria do cdnjs estar no ar na primeira visita, e a 1ª instalação offline ficaria frágil. Local é mais simples de provar e de testar.
- **B3 — trocar a webfont por SVGs dos ícones usados:** reduziria muito o peso, mas muda o markup de todas as telas. Fica como evolução (abaixo).
- **Tabler "B" — manter o CSS do CDN e os 48 arquivos, pré-cacheando só os que contêm os ícones usados:** menos bytes, mas frágil: um ícone novo de outro grupo funcionaria online e **sumiria offline**.
- **Tabler "C" — manter os 48 arquivos e pré-cachear todos:** sem a fragilidade, mas 48 arquivos no vendor e no pré-cache para usar ~24 ícones.

### Justificativa

1. A casca abre sem rede e sem depender de terceiros.
2. As mesmas versões, provadas pelo SRI antigo e pelo `dist.integrity` do npm: a troca de origem não muda nenhum byte do que o app usava.
3. Um arquivo de fonte só: simples de guardar, de conferir e de reduzir depois.

### Validação (12.8a)

- Headless (Playwright + Edge): **nenhuma requisição à CDN** (só a própria origem e a API); Alpine e Tabler carregados de `vendor/`; os **24 ícones usados** com glifo e a fonte local com status `loaded` (um único `@font-face`).
- pytest (CI): o `index.html` não tem nenhum `http(s)://`; o CSS local aponta só para `./fonts/tabler-icons.woff2`, que está no pré-cache.
- Navegador (Gabriel): roteiro completo OK.

### Trade-offs aceitos

- **511 KB de fonte para ~24 ícones** no pré-cache (uma vez por versão).
- Atualizar uma biblioteca passa a ser manual: baixar, conferir a prova, trocar a pasta versionada e aumentar o carimbo.

### Evolução prevista (12.10)

- **Subsetting:** gerar um woff2 só com os ícones usados (de 511 KB para poucos KB).
- **B3:** ou trocar a webfont por SVGs inline dos ícones usados.

### Reabrir se:

- O peso da fonte pesar na primeira instalação (antecipar o subsetting).
- Uma biblioteca precisar de atualização de segurança (refazer a prova e o carimbo).
- O projeto ganhar build (aí um bundler pode cuidar das cópias).

---

## ADR-029-v2 — A engrenagem abre Configurações; os Tetos ficam no hub

**Data:** 2026-11-25 (decisão e implementação, 12.8a) / 2026-12-01 (validação)
**Status:** Decidido
**Atualiza:** [ADR-029](#adr-029--tela-de-tetos-edição-em-lote-herança-visível-e-gasto-como-referência) — decisão A (acesso). O resto da ADR-029 continua valendo.

### Contexto

Na 12.7, a engrenagem da barra inferior passou a abrir a tela de Tetos (ADR-029 A), porque ainda não havia Configurações. A 12.8a precisa de uma tela de Configurações (versão do app e "Atualizar", ADR-033), e a barra tem as 5 posições ocupadas.

### Decisão

- **A engrenagem abre Configurações**, um hub: no topo, **"Tetos por categoria ›"**; depois, a versão do app e o "Atualizar".
- Os Tetos ficam **a um toque pelo hub** e continuam **direto pelo "Definir tetos"** do convite do Dashboard.
- A engrenagem fica com `aria-current="page"` e o destaque de ativa **nas duas telas** (Configurações e Tetos), e recebe o ponto de versão nova (ADR-033).
- `aria-label` "Configurações" ("Configurações, nova versão disponível" quando há o ponto) e `title` "Configurações".

### Alternativas descartadas

- **Versão e "Atualizar" dentro da tela de Tetos:** nenhuma navegação mudaria, mas versão do app dentro de "Tetos" fica deslocado e não escala para outras configurações.
- **6ª posição na barra inferior:** apertaria os alvos de toque em 360 px (são 5 hoje, com o + maior no meio).

### Justificativa

1. A engrenagem passa a significar o que todo mundo espera dela: configurações.
2. Tetos é configuração (muda pouco, uma vez por mês); um toque a mais é aceitável, e o atalho do Dashboard cobre o primeiro uso.
3. O hub tem lugar para o que vier (modo escuro na 12.10, por exemplo) sem mexer na barra.

### Validação (12.8a)

- Headless: a engrenagem abre Configurações com `aria-current`; "Tetos por categoria ›" abre os Tetos com a engrenagem ainda ativa. O roteiro dos Tetos (12.7) foi ajustado para abrir pelo hub e segue com 47 verificações OK.
- Navegador (Gabriel): roteiro OK.

### Trade-offs aceitos

- Um toque a mais para chegar aos Tetos pela barra.

### Reabrir se:

- O uso real mostrar que os Tetos são abertos com frequência pela barra (considerar atalho no Dashboard além do convite).

---

## ADR-033 — PWA: Service Worker, manifest, ícones, aviso de versão e Configurações mínima

**Data:** 2026-11-25 (decisões e implementação, 12.8a) / 2026-12-01 (validação)
**Status:** Decidido

### Contexto

O app passa a ser PWA, testado no PC via localhost (12.8a). Os testes no celular dependem da 12.8b. Etapa só de frontend: o backend não mudou. As bibliotecas locais estão na ADR-026-v2, e a engrenagem que abre Configurações, na ADR-029-v2.

### Decisões

**A2 — Casca offline**
- `frontend/sw.js` (na raiz de `frontend/`, **escopo `/`**, conferido com o `servidor_frontend.py`) guarda os arquivos do app numa lista explícita `PRE_CACHE`: HTML, CSS, JS, `vendor/`, ícones, manifest e favicon. A instalação usa `cache.addAll` com `cache: 'reload'` (nunca do cache HTTP).
- **Nunca intercepta nem guarda chamadas à API:** pedidos de outra origem (a API em `127.0.0.1:5000`) e de qualquer coisa fora do `PRE_CACHE` não passam pelo `respondWith` e vão direto à rede. Navegação só é atendida para a raiz e o `index.html`.
- Sem rede, o app abre e cada tela mostra o estado de erro que já existe (faixa "Não foi possível conectar…" + "Tentar de novo").
- `activate` apaga os caches `financas-casca-*` antigos e faz `clients.claim()`: na primeira instalação, a página já fica com a casca sem recarregar.

**C2 — Cache primeiro, com aviso de versão nova**
- A versão nova **fica esperando** (sem `skipWaiting` automático) até o usuário tocar em **"Atualizar"** (mensagem `ATIVAR` → `skipWaiting` → `controllerchange` → recarrega) ou até o app ser fechado por completo e reaberto.
- O `js/pwa.js` registra o SW, procura versão nova ao abrir e quando o app volta a ficar visível, e pergunta a versão a cada worker por `MessageChannel`. O `sw.js` é a **única fonte** do número.
- **Aviso embaixo, acima da barra inferior**, empilhado com o aviso temporário ("Gasto salvo · Desfazer") no mesmo contêiner (um não cobre o outro): "Nova versão do app disponível · Atualizar · Depois · X".
- **"Depois" e X** fecham o aviso, e aparece um **ponto na engrenagem** (`aria-label` "Configurações, nova versão disponível"). O ponto some quando a versão nova entra, pelo botão ou ao reabrir o app fechado.
- **"Em andamento" ampliado:** o aviso não aparece (nem recarrega) enquanto a tela ativa for **Registrar** (gasto novo ou edição) ou **Importar** (inclusive a prévia), enquanto houver `lancamentoEmEdicao` ou `importacaoEmAndamento`, ou enquanto os **Tetos** tiverem alterações não salvas. O briefing citava os dois estados do store; o gasto **novo** pela metade não preenche `lancamentoEmEdicao`, por isso a tela ativa entra na regra.
- **Configurações mínima** (6ª `<section>`): "Tetos por categoria ›" (ADR-029-v2), "Versão do app `<versão>`", e "Nova versão disponível [Atualizar]" ou "Em dia". O "Atualizar" de lá funciona sempre (é escolha explícita); com uma categorização em andamento, avisa antes: "A lista da importação em andamento fecha; os itens continuam em Sem categoria" (o estado da importação só existe em memória, ADR-032).

**Carimbo de versão `AAAA.MM.DD-N` e a proteção contra esquecê-lo**
- `VERSAO_CACHE` no `sw.js` (ex.: `2026.11.25-1`): a data da mudança e um contador no dia, legível em Configurações. O nome do cache é `financas-casca-<versão>`.
- `tests/casca_versao.json` registra `{versao, hash}`, gerado por `scripts/carimbar_casca.py`. O hash é SHA-256 dos arquivos do `PRE_CACHE` (lidos do próprio `sw.js`), com os **arquivos de texto normalizados para LF**: o checkout no Windows usa CRLF e o do CI, LF.
- **Teste no CI** (`tests/unit/test_casca_pwa.py`): falha se os arquivos mudaram e a versão não, ou se a versão mudou e o registro não. **O script recusa carimbar** um hash novo com a versão antiga (rodá-lo não "apaga" a proteção) e recusa versão fora do formato.
- Testes do próprio comparador: falha quando deveria (texto e binário), passa depois de aumentar e carimbar, e o CRLF não muda o hash de texto.
- Outros testes: todo arquivo do `PRE_CACHE` existe (um 404 derruba a instalação em silêncio); tudo o que o `index.html` carrega está no `PRE_CACHE`; ícones do manifest existem com o tamanho declarado; as cores do manifest correspondem ao tema.
- Lembrete no `CLAUDE.md`: "mudou arquivo do frontend → aumentar a versão do cache".

**Manifest**
- `frontend/manifest.json` (o `.json` sai com o MIME certo no servidor de desenvolvimento): `name` e `short_name` "Finanças", `lang` `pt-BR`, `display` `standalone`, `start_url` e `scope` `./`.
- **Cores provisórias:** `theme_color` `#000000` (= `--cor-primaria`, barra do sistema preta) e `background_color` `#FFFFFF` (= `--cor-fundo`, abertura branca); o `<meta name="theme-color">` continua `#000000`. A correspondência está comentada no `variables.css` e no `index.html` e é conferida por um teste.
- Tags do iPhone: `apple-touch-icon`, `apple-mobile-web-app-title`, `apple-mobile-web-app-status-bar-style default`, `apple-mobile-web-app-capable` e `mobile-web-app-capable`.

**D4 — Ícone provisório "R$"**
- Monograma "R$" branco sobre preto, desenhado por `scripts/gerar_icones.py` **só com o Pillow** e a fonte embutida dele (Aileron Regular; o cifrão foi conferido antes de gerar).
- Gera `icone-192`, `icone-512`, `icone-512-maskable` (o "R$" inteiro dentro do **círculo seguro de 80%**), `apple-touch-icon-180` e `favicon.ico` (16, 32 e 48).
- **Traço misto:** regular nos grandes; **engrossado** nos pequenos do favicon (0,4 / 0,5 / 0,6 px em 16 / 32 / 48), escolhido numa prancha comparativa (em 16 px, de 0,6 para cima o "R$" vira borrão).
- `frontend/icons/LEIAME.md` documenta onde ficam, os tamanhos, a área segura e como trocar pelo desenho definitivo (substituir os PNGs com os mesmos nomes, ou ajustar e rodar o script; nos dois casos, aumentar o carimbo).

**E1 — Sem botão "Instalar"**
- O app não tem botão próprio de instalação; instala-se pelo menu do navegador.

**Ferramentas de validação fora do Git**
- Os roteiros automáticos usam Playwright `1.65.2` (com `greenlet 3.5.6`, Python 3.14.0) num venv do scratchpad, com o Edge já instalado (`channel="msedge"`, sem baixar navegador). Nem o Playwright nem os roteiros entram no repositório ou no `requirements-dev.txt`.

### Alternativas descartadas

- **A1 — só instalável (manifest, sem casca offline):** sem rede, aparece a página de erro do navegador em vez da casca do app.
- **C1 — cache primeiro, com número de versão e sem aviso:** a versão nova só entra na segunda abertura (com o app fechado por completo), e esquecer o carimbo deixa código velho rodando sem ninguém perceber.
- **C3 — rede primeiro para os arquivos do app, com prazo de ~3 s para cair no cache:** cada abertura espera a rede (lenta no celular), e o C2 dá controle sobre quando atualizar.
- **E2 — botão "Instalar" no app** (`beforeinstallprompt`): o evento não existe no iPhone e muda conforme o navegador; para um app pessoal, instalar pelo menu uma vez basta.
- **Ícones D2 (carteira do Tabler, genérica) e D3 (letra F em fundo claro):** escolhido o D4, com o "R$" provisório até o desenho do Gabriel.
- **O ponto apenas indicativo, e o toque nele reabrindo o aviso:** o ponto leva a Configurações, onde a versão e o "Atualizar" já estão com contexto; reabrir o aviso flutuante duplicaria o caminho.

### Alternativa avaliada: offline completo (A3 + A4)

Mostrar os últimos dados vistos (com o horário) quando não há rede (A3) e guardar gastos registrados sem rede para enviar depois (A4). **Adiado**, por três motivos:

1. **Duplicidade:** se o gasto chega ao servidor mas a resposta se perde, o reenvio grava duas vezes. Evitar isso exige uma **chave de idempotência no `POST /lancamentos`**, ou seja, mudança no backend.
2. **ADR-027 ("exibe, não recalcula"):** os gastos pendentes não podem ser somados aos tetos e ao hero no frontend; teriam de aparecer numa lista à parte, com outra lógica de tela.
3. **Só tem valor no celular**, que depende da 12.8b (acesso ao backend fora do `localhost`).

**Reabrir se** (12.8c ou v2):
- Projetar a chave de idempotência no backend.
- Guardar a fila de gastos no IndexedDB.
- Enviar ao abrir o app ou quando a conexão voltar (Background Sync não existe no iOS).
- Exibir dados antigos sempre com o horário em que foram obtidos.

### Justificativa

1. A casca abre na hora, com ou sem rede; os dados continuam vindo só do backend, sem risco de mostrar número velho como se fosse atual.
2. O usuário decide quando atualizar, e nada que está pela metade é perdido.
3. Esquecer o carimbo deixa quem já instalou com arquivos velhos, um erro silencioso; o teste o transforma em falha no CI.
4. Ícone provisório gerado por script: trocar pelo desenho definitivo é substituir arquivos.

### Validação (12.8a)

- **Headless (Playwright + Edge, 34 verificações, duas rodadas):** SW `activated` e página controlada já na 1ª carga; manifest e instalabilidade sem erros (`Page.getAppManifest` e `Page.getInstallabilityErrors`); nenhuma requisição à CDN; casca com `fromServiceWorker = true` e **nenhuma chamada à API servida pelo SW**; offline com a faixa de erro e "Tentar de novo" (e a volta online); versão nova: aviso, X com o ponto e o `aria-label`, Configurações com "Atualizar"; espera com gasto pela metade, Importar aberto, importação em andamento, edição e tetos alterados; "Atualizar" recarrega e deixa só o cache novo; **reabrir com tudo fechado também entra a versão nova**.
- **pytest:** 405 testes, cobertura do backend 98,97%; o teste do carimbo **falhou** quando um arquivo do pré-cache mudou sem versão nova, e também pegou uma versão fora do formato durante a validação manual.
- **Regressões:** 12.4 (51), 12.5 (51), 12.6b (45) e 12.7 (47).
- **Navegador (Gabriel):** manifest e ícones no DevTools, instalação pelo Chrome (abre como janela), offline e volta, versão nova completa, larguras 360/412 e o empilhamento dos avisos.
- Tudo no PC; o celular fica para a 12.8b.

### Cores provisórias até o modo escuro (12.10)

Barra do sistema preta e abertura branca são provisórias. Na 12.10 entra o **modo escuro**: segue o sistema, tem escolha manual em Configurações e uma variante toda preta; a cor da barra passa a acompanhar o modo. Nada de modo escuro foi implementado agora.

### Trade-offs aceitos

- Quem não toca em "Atualizar" fica na versão antiga até fechar o app por completo.
- Fechar ou recarregar o app perde a lista da importação em andamento (só memória, ADR-032); o "Atualizar" de Configurações avisa disso.
- 511 KB de fonte no pré-cache (ADR-026-v2) até o subsetting.
- O hash do carimbo não cobre o próprio `sw.js` (o navegador já detecta mudança nele byte a byte).
- Durante o desenvolvimento, o SW pode segurar arquivos antigos: o `CLAUDE.md` explica o "Update on reload" e o "Unregister".

### Reabrir se:

- A 12.8b mostrar problemas no celular (instalação no iPhone, barra, ícones recortados).
- O modo escuro (12.10) entrar: a cor da barra passa a acompanhar o modo.
- O offline completo (A3 + A4) entrar: ver a seção própria acima.
- O backend for hospedado (12.9): a casca e a API continuam em origens diferentes; conferir de novo que a API não passa pelo SW.

---

## Convenções deste arquivo

- Decisões reabertas viram ADR-NNN-v2 com link pra versão anterior.
- Status possíveis: Proposto, Decidido, Substituído por ADR-XXX, Obsoleto, Adiado.
- Toda decisão nova entra no final, com data e número incremental.

---

## ADR-034 — Acesso pelo iPhone: Tailscale Serve privado, endereço único, servidores automáticos e banco oficial em casa

**Data:** 2026-12-17 (decisões e implementação, 12.8b)
**Status:** Decidido

### Contexto

O app é PWA (ADR-033) e só era testado no PC, via `localhost`. Na 12.8b o iPhone passa a alcançar o app no PC de casa, sem expor nada à internet. O PC de casa guarda o **banco oficial**; o do trabalho fica só com o demo. Relacionadas: ADR-025 (CORS, que não mudou), ADR-033 (PWA e Service Worker) e ADR-026-v2 (bibliotecas locais do frontend). Nenhum valor, loja, endereço `.ts.net`, nome da rede ou nome do PC consta nesta ADR (o repositório é público).

### Decisões

**A — Acesso: Tailscale Serve, privado**
- PC e iPhone na mesma rede Tailscale, com MagicDNS e HTTPS (Let's Encrypt, renovação automática: a observar).
- Só o **Serve**. **Funnel é proibido**: deixaria o app público. O "Iniciar" confere que não há Funnel e desliga o Serve em qualquer falha.
- Backend e servidor do frontend ouvem **só em `127.0.0.1`**. Nunca `0.0.0.0`.
- Chave do PC **sem expiração** (senão o app cairia sozinho); a do iPhone expira normalmente. Se o PC for roubado ou trocado, **removê-lo no painel do Tailscale**. A conta do Tailscale deve ter **verificação em duas etapas**.

**B — Um endereço só, com `/` e `/api`**
- `/` → frontend (porta 5500) e `/api` → API (porta 5000). O Serve **remove o prefixo `/api`** antes de repassar: o backend e o CORS (ADR-025) não mudaram.
- O `api.js` escolhe a base pelo endereço em que a página foi aberta: no próprio PC (`localhost`/`127.0.0.1`), a API direto na porta 5000; em qualquer outro endereço, `/api` na mesma origem. O Service Worker não intercepta `/api` (fora do `PRE_CACHE`, ADR-033).
- Frontend servido pelo `servidor_frontend.py`, com a fila de conexões aumentada de 5 para 128: com a padrão, rajadas pelo Serve geravam **502**.

**C — Servidor de produção (waitress), sem debug**
- `backend/servir.py` roda a API com **waitress** (versão fixa, `requirements.txt`) em `127.0.0.1:5000`, num processo só. O `main.py` continua para desenvolvimento.
- Motivo: o debug do Flask expõe um console que **executa código**; com acesso pelo Tailscale, só servidor de produção. O recarregador do debug também criava um processo extra e atrapalhava o "Parar".
- **Nesta máquina, nunca rodar `python backend/main.py` com o Serve ativo.**

**D — Servidores automáticos e atalhos**
- Tarefa agendada no **logon** (30 s depois, sem administrador) que roda o `iniciar_financas.ps1`.
- Atalhos na área de trabalho: "Iniciar Finanças" e "Parar Finanças". O "Iniciar" sobe API e frontend sem janela, espera ambos responderem, espera o Tailscale conectar e SÓ ENTÃO cria as duas regras do Serve, conferindo-as. **Recusa** subir se uma porta estiver ocupada por outro programa (e desliga o Serve). O "Parar" desliga o Serve primeiro e encerra só os processos do app, pelo caminho completo do script.
- Os `.ps1` rodam com `-ExecutionPolicy Bypass` **só na chamada**: a política do sistema não muda. Só caminhos relativos; nada com nome de usuário no repositório.
- **Logs** em `logs/` (fora do Git), com rotação (1 MB e 3 cópias; 200 KB no iniciar/parar) e **sem valores nem descrições**: só horário, método, rota e código de resposta.

**E — Energia**
- Na tomada: suspender após **4 h** sem uso e **nunca hibernar**. Na bateria: suspensão em 4 h e hibernação em 3 h.
- **Tampa fechada suspende (decisão mantida): com a tampa fechada, o app fica fora do ar.** Com o PC suspenso, o app não responde (suspensão S3); ao acordar, o Tailscale e os servidores voltam sozinhos (verificado após suspensões e reinícios).

**F — Dados**
- O `financas.db` de casa é o **banco oficial**; na máquina do trabalho, só o demo. `http://localhost:5500` no PC de casa usa o banco real enquanto o app estiver ligado: parar antes de desenvolver.
- Faturas em `D:\financas-dados\faturas\` (fora do projeto), com a fatura de teste protegida em `_teste_nao_mexer\`, apontada pela variável de usuário `FATURA_PDF_PATH`.
- Testes e experimentos nunca gravam no banco real (banco temporário ou demo).

### Alternativas descartadas

- **A — Wi-Fi local, sem Tailscale:** sem HTTPS, o app não é instalável no iPhone.
- **C — Hospedagem na nuvem:** exige autenticação própria e leva os dados para fora de casa.
- **Dois endereços (porta 8443 para a API):** exigiria mudar o CORS do backend.
- **Headscale e WireGuard puro:** mais trabalho sem ganho para uso pessoal.
- **Serve entregando a pasta do frontend:** exige administrador e não manda `no-store`; ficou o `servidor_frontend.py`.
- **Tarefa no boot (sem logon):** exigiria senha ou privilégio; o logon basta, com o limite listado em "Trade-offs aceitos".

### Trade-offs aceitos

- O app só funciona com o **PC de casa ligado, acordado e com a tampa aberta**.
- Se o **Windows reiniciar sozinho, o app fica fora do ar até o usuário entrar** no PC (a tarefa roda no logon).
- **Dependência do Tailscale** (uma empresa) para o acesso.
- O **nome do PC fica no registro público de certificados** (Certificate Transparency), por isso o nome é neutro.
- **Chave do PC sem expiração:** se o PC for roubado, a remoção é manual, no painel do Tailscale.

### Reabrir se

- **Perto de 08/03/2027:** conferir se o certificado HTTPS renovou sozinho.
- **Hospedagem ou deploy (12.9):** autenticação, CORS (ADR-025) e esta ADR voltam à mesa.
- **Offline completo (A3 + A4):** ligar à seção "Alternativa avaliada" da ADR-033.
- **Troca de PC ou de sistema.**
- **O teste no Android (12.8b2)** mostrar diferenças.

### Impacto em outras etapas

- **13.1 (testes de frontend, máquina do trabalho):** hoje troca o endereço da API numa cópia temporária do frontend; precisa se adaptar à escolha da base no `api.js`.
- **Backup:** o banco oficial existe só nesta máquina; etapa curta de backup (automático, criptografado, Google Drive, com teste de restauração) logo após a 12.8b.

### Validação

- **pytest completo:** **430 passaram, 0 ignorados** (E2E com a fatura de teste rodando), cobertura **98,5%** (mínimo 80%).
- **Testes headless** (Playwright, fora do repositório): pelo endereço do Serve, o app usa `/api` e o Service Worker não intercepta; no `localhost`, usa a porta 5000; POST, PUT e DELETE no demo passam pelo Serve (201, 200 e 204). Rajada de 75 pedidos simultâneos: 23 falhas 502 com a fila padrão e **0 com a fila 128**.
- **Servidores e energia:** iniciar e parar testados; porta ocupada por outro programa recusada pelo "Iniciar" (e o "Parar" não a encerra); a tarefa do logon subiu os servidores depois de reinícios; os servidores sobreviveram a várias suspensões.
- **iPhone, com o demo:** primeira carga no 4G em 2,2 a 3,2 s; instalação na Tela de Início (ícone e nome), tela cheia, foco e teclado numérico no valor, máscara de valor, seletor compacto, modo avião (a casca abre e mostra o erro), PC suspenso e acordado, e aviso de versão nova: OK. Depois, com o banco real, o Dashboard abriu **só em leitura** (o banco real não foi alterado).

### Pendências (sem mudança de código nesta etapa)

1. **Teclado esconde botões** na tela de Registrar (dá para rolar com o teclado aberto).
2. **Detecção lenta de queda** com o app já aberto em segundo plano: o `fetch` não tem tempo limite. **Tratar na 12.10a.**
3. **Demora no primeiro registro, não reproduzida:** o Salvar não tem limite de tempo nem retorno de "salvando". **Tratar na 12.10a**, junto com o esqueleto de carregamento.
   As pendências 2 e 3 se resolvem com um **tempo máximo de espera no `api.js`** e o retorno de **"Salvando…"**.

### Justificativa

1. Só o Serve mantém o app privado, e um endereço único evita mexer no backend.
2. Servidor de produção sem debug é o mínimo para qualquer acesso fora do `localhost`.
3. Iniciar e parar com conferências e recusas deixa pouco espaço para publicar algo por engano.
4. Os limites (tampa, logon, suspensão, Tailscale) ficam escritos para que "o app não abre" tenha sempre uma explicação conhecida.

---

## ADR-035 — Backup do banco real: cópia automática, criptografada, no Drive e no PC, com teste de restauração

**Data:** 2026-12-17 (decisões, implementação e validação)
**Status:** Decidido

### Contexto

Desde a 12.8b (ADR-034) o banco oficial existe **só** no PC de casa. Perder o PC ou estragar o arquivo seria perder tudo. Objetivo: uma cópia automática, **criptografada**, guardada no Google Drive e no próprio PC, com **teste de restauração**. Relacionadas: ADR-034 (banco oficial em casa), ADR-033 (carimbo da casca), ADR-027 (o frontend exibe, não recalcula) e ADR-024 (testes e CI). Nenhum valor, loja, caminho pessoal, e-mail, endereço `.ts.net` ou nome do PC ou da rede consta nesta ADR (o repositório é público).

### Decisões

**A1 — Envio ao Drive pelo "Google Drive para computador" (modo Transmitir)**
- O script só **copia o zip** para uma pasta dentro de "Meu Drive"; quem sobe para a nuvem é o programa do Google. O caminho vem da variável de usuário `FINANCAS_BACKUP_DRIVE` (nunca do código). Se "Meu Drive" existe e a pasta de backups não, ela é criada.
- Se o Drive estiver indisponível (programa fechado, pasta ausente, disco cheio), a cópia **local é guardada** e a tela mostra o alerta **"Backup só local: Drive indisponível"**, com o motivo.
- O script não sabe quando o upload termina. A prova de que a cópia chegou à nuvem é o F2 (baixar pelo navegador).

**B1 — Zip com AES-256 (`pyzipper==0.4.0`)**
- Abre no 7-Zip. Dentro do zip há um único arquivo, `financas.db`.

**C1 — Senha no Gerenciador de Credenciais do Windows (`keyring==25.7.0`)**
- `scripts/configurar_senha_backup.py` pede a senha **duas vezes, sem eco** (`getpass`), exige de **20 a 128 caracteres**, pede confirmação para trocar uma senha existente e lembra de anotar no papel.
- A senha **nunca** passa por argumento, arquivo, variável de ambiente, log ou saída de teste. Quem a digita é o próprio usuário.
- A cópia no **papel** é o que abre os zips fora deste PC. Trocar a senha não muda as cópias antigas.

**D — Uma vez por dia, por tarefa agendada**
- Tarefa `Financas - backup diario`, **21:00**, só com o usuário logado (o cofre do Windows só abre assim), sem administrador, limite de 10 min, sem duplicar execuções. Se o PC estiver suspenso no horário, roda **assim que possível**. Roda `scripts/fazer_backup.py` direto, sem depender de janela aberta nem do "Iniciar Finanças".
- **Só gera cópia nova se o banco mudou** (comparando o SHA-256 da cópia consistente com o da última cópia guardada). Se não mudou, **reabre a última cópia com a senha do cofre e confere de novo**: isso prova, todo dia, que a cópia e a senha ainda funcionam. Se essa cópia não abrir, vira alerta (não se gera outra em silêncio).
- Código de saída da tarefa: 0 feito, 1 falhou, 2 só local, 3 já havia outro backup rodando.

**E1 — Retenção, no Drive e na pasta local**
- Ficam: a cópia mais recente de cada um dos **últimos 30 dias com cópia** + a mais recente de cada um dos **últimos 12 meses**. Várias cópias no mesmo dia (backups manuais): fica só a última.
- A limpeza roda **depois** de a cópia nova passar no teste F1, **nunca apaga a cópia mais recente**, só mexe em arquivos com o nome de cópia (`financas-AAAA-MM-DD-HHMMSS.zip`) e remove sobras `.parcial` com mais de 10 min.

**F1 — Teste automático a cada cópia**
- Destranca numa pasta temporária, roda `PRAGMA integrity_check`, compara a **contagem de linhas por tabela** com a do banco de origem (naquele instante) e apaga a pasta temporária. Se falhar, a cópia é descartada, o erro fica registrado e a cópia válida anterior segue intacta.

**F2 — Restauração manual, a cada 3 meses**
- O usuário baixa uma cópia **pelo navegador**, abre no 7-Zip com a senha do papel e confere. `docs/RESTAURAR.md` traz o passo a passo para iniciante.
- `scripts/restaurar_backup.py` **só extrai** para uma pasta separada, roda o `integrity_check` e mostra as contagens ao lado das do banco atual (aberto só para leitura). Pede a senha **digitada** (a do papel, não a do cofre). **Recusa** a pasta do banco real, qualquer pasta dentro ou acima dela e qualquer pasta com arquivos. A troca do banco real é um passo **manual** do `RESTAURAR.md` (guardando o banco antigo).
- **Próximo F2: até 17/03/2027**, aproveitando para conferir também a **renovação do certificado HTTPS** da ADR-034 (prevista para 08/03/2027). Ao fim de cada F2 se apaga o zip baixado e **todas** as pastas extraídas e se esvazia a Lixeira.

**G1 — Em Configurações: estado e botão**
- Linha **"Último backup: hoje, 09:12"** = última **verificação** que deu certo; com **"(sem mudanças)"** quando ela não gerou arquivo. Abaixo, **"Última cópia nova: …"**.
- Botão **"Fazer backup agora"**: **sempre gera cópia nova**. Mostra "Fazendo backup…", depois "Backup feito" ou a mensagem de erro. Funciona pelo iPhone (o PC faz o backup).
- A tela chama `POST /backup/executar` (responde 202, ou 409 se já houver um backup) e consulta `GET /backup/status` a cada ~1,5 s, **no máximo 60 s** ("O backup não respondeu; veja de novo em instantes").
- **Alerta** (cor de alerta do app) **só** se a última tentativa falhou, se foi "só local" ou se faz mais de 3 dias sem tentativa.
- O backend entrega o estado pronto (ADR-027). **O backend mudou nesta etapa** (duas rotas novas, que existem também quando o app roda pelo waitress da ADR-034). As rotas não devolvem caminhos nem dados.

**H1 — Cópia local**
- `D:\financas-dados\backups\` (fora do repositório), pela variável de usuário `FINANCAS_BACKUP_LOCAL`.

**Robustez (como a cópia é feita)**
- **API de backup do SQLite** (`Connection.backup`) com a origem aberta **só para leitura**: o app pode estar gravando e a cópia traz só o que já foi confirmado. O arquivo `.db` nunca é copiado "no braço".
- **Escrita segura:** o zip é gravado como `.parcial` e só ganha o nome final depois de pronto e conferido, no PC e no Drive (que nunca sobe um arquivo pela metade com nome válido). A cópia no Drive é conferida pelo hash. O arquivo de status é gravado em temporário e trocado (`os.replace`), com nova tentativa se estiver em uso.
- **Trava** (arquivo exclusivo) contra dois backups ao mesmo tempo. Fica abandonada, e é removida com registro no log, se tiver **mais de 10 min** ou se o **processo dono não existir mais** (no Windows, por API do sistema: `os.kill(pid, 0)` encerraria o processo).
- Mensagens de erro claras (Drive ausente, senha não configurada, disco cheio, pasta não definida). Estado e log em `logs/` (fora do Git), com rotação, **sem valores nem descrições de lançamentos**.

### Alternativas consideradas

- **A2 — rclone:** mais um programa e mais uma credencial do Google no PC, só para um arquivo pequeno por dia. **Reabrir se** o Drive para computador der problema ou se houver outro destino (outra nuvem).
- **A3 — Script Python com a API do Google (projeto no Google Cloud + OAuth):** exige criar projeto, configurar consentimento e guardar tokens que expiram ou são revogados. **Reabrir se** for preciso enviar de uma máquina sem o Drive para computador, ou confirmar o término do upload.
- **B2 — `.7z`:** esconde os nomes e usa derivação de chave mais forte, mas exige biblioteca ou programa próprio e é menos simples de abrir em emergência. **Reabrir se** esconder os nomes ou ter chave mais forte passar a importar, ou se o `pyzipper` for abandonado.
- **B3 — Criptografia própria em Python:** risco de erro de segurança e formato que só o app abre (sem 7-Zip na emergência). **Reabrir se** nenhum formato padrão atender.
- **C2 — Digitar a senha a cada backup:** mais seguro, mas impede o backup automático e o botão no iPhone. É a **evolução** se um dia for preciso mais segurança (ex.: o PC deixar de ser só seu).
- **Modo ESPELHAR no Drive** (o Drive mantém tudo também em disco): usaria espaço do PC (a unidade C: tem pouco livre) sem necessidade. Ficou o modo Transmitir. **Reabrir se** houver uma máquina com mais espaço.
- **Também descartadas:**
  - **D2** (backup só ao clicar em "Parar Finanças"): depende de lembrar.
  - **E2** (só 30 cópias): não volta mais de um mês. **E3** (guardar todas): milhares de arquivos.
  - **G2** (aviso só no log): a falha seria descoberta tarde demais.
  - **H2** (só no Drive): restauração mais lenta e sem proteção se o Drive falhar.

### Trade-offs aceitos

- **Limite do zip AES:** o **nome do arquivo** (`financas.db`) e o **tamanho** aparecem **sem a senha**. A chave do zip é derivada com PBKDF2-HMAC-SHA1 e poucas iterações, bem mais fraca que a do `.7z`: quem obtiver o zip pode tentar adivinhar a senha offline. **A defesa é a senha longa** (mínimo de 20 caracteres, imposto pelo script).
- **A senha no cofre do Windows** pode ser lida por quem estiver logado no PC com o seu usuário. A proteção é a conta do Windows, não o backup.
- **A tarefa só roda com o usuário logado e o PC acordado:** se o PC passar o dia suspenso ou desligado, o backup espera. Perda possível: até um dia de lançamentos (o botão resolve na hora). Com a tampa fechada ou o PC suspenso, o botão também não responde (ADR-034).
- **Dependência do Google:** do programa "Drive para computador" estar aberto e da conta. O upload é assíncrono e sem confirmação; só o F2 prova que a cópia chegou.
- **Senha perdida = cópias perdidas.** O papel é o ponto único de falha (e a senha antiga continua necessária para cópias antigas).
- **A retenção conta cópias, não dias corridos:** se o banco muda pouco, os "30 dias" duram mais. Cópias mais velhas que 12 meses são apagadas também do Drive (a lixeira do Drive as guarda por 30 dias).
- **Dados em claro depois de abrir uma cópia:** o zip baixado e o banco extraído têm tudo sem proteção; por isso o F2 manda apagá-los e esvaziar a Lixeira.
- O alerta usa a cor de alerta do app (hoje amarela; fica laranja na 12.10a).

### Reabrir se

- Troca de PC, de sistema ou de conta do Windows.
- O "Drive para computador" mudar de modo, sair do ar ou o espaço do Google acabar.
- O alerta de falha aparecer repetidas vezes, ou o **F2 de alguma rodada falhar** (senha do papel não abre, contagens diferentes, passo faltando no `RESTAURAR.md`).
- **Até 17/03/2027:** o próximo F2, junto da conferência de que o **certificado HTTPS** (ADR-034, renovação prevista para 08/03/2027) renovou sozinho.
- Passar a existir mais de um usuário ou máquina (ver C2) ou o PC deixar de ser só do Gabriel.
- Hospedagem ou deploy (12.9): o banco deixa de ser local e o backup muda de forma (ADR-034).
- Precisar esconder os nomes dos arquivos ou de uma chave mais forte (B2).

### Validação

- **pytest completo:** **536 passaram, 0 ignorados** (E2E com a fatura de teste rodando), cobertura **98,5%**; `backend/app/backup.py` com 98% (só o ramo de verificação de processo para Linux, que o CI exercita).
- **Cobertura dos testes:** zip que abre com a senha e não abre com outra; conteúdo não aparece em claro; banco de origem inalterado e cópia consistente com outra conexão escrevendo; teste F1 reprovando banco corrompido, contagem diferente e senha errada (a cópia válida anterior é preservada); sem mudanças, mudança, manual e várias no mesmo dia; retenção (30 + 12 meses, mais recente protegida, `.parcial`, nomes estranhos); trava (processo vivo e morto, mais de 10 min, corrida); status atômico; Drive ausente, não definido e disco cheio (local e Drive); `.parcial` nunca com nome válido; senha ausente, cofre quebrado e erro inesperado; **a senha nunca aparece em log, status nem saída**; rotas (202, 409, erros) e **o mesmo por um servidor waitress de verdade**; scripts de senha, backup e restauração (que recusa a pasta do banco real e pastas com arquivos).
- **Isolamento:** em **todos** os testes o cofre é falso, `logs/` é temporária e as variáveis `FINANCAS_BACKUP_*` somem. Nenhum teste toca o banco real, o Drive real ou o cofre real. O CI (Linux) não tem cofre.
- **Navegador (Chrome headless, banco demo, Drive e cofre falsos):** backup normal, só local (alerta), senha ausente (erro), recuperação, reabrir a tela e limite de 60 s. Console sem erros do app.
- **Primeiro backup real (2026-12-17):** zip de 8799 bytes, igual no PC e no Drive; SHA-256 do banco **idêntico antes e depois**; nenhuma sobra temporária; log sem dados.
- **F2 (2026-12-17, feito pelo Gabriel):** cópia **baixada do Drive pelo navegador**; o 7-Zip abriu com a **senha do papel**; `restaurar_backup.py`: `integrity_check` ok e contagens **iguais** nos dois lados (aprendizados 22, categorias_macro 8, lancamentos 244, subcategorias 15, tetos 0). Zip baixado, banco extraído e pastas apagados, e a Lixeira esvaziada.
- **Tarefa agendada** criada e conferida (estado "Pronta", próximo disparo 21:00). O primeiro disparo noturno é conferido depois, fora do commit.
- **Próximo F2:** até **17/03/2027** (junto da renovação do certificado da ADR-034, prevista para 08/03/2027).

### Justificativa

1. O banco oficial não pode depender de um único arquivo num único PC; a cópia local protege de erro, e a do Drive, de perder o PC.
2. Um backup que nunca foi aberto não é backup: o F1 confere cada cópia e o F2 prova o caminho completo, com a senha do papel.
3. O Drive para computador evita credenciais e programas extras; a limitação (upload sem confirmação) é coberta pelo F2.
4. Os limites (zip AES, senha, tarefa só com logon, dependência do Google) ficam escritos para que cada alerta ou falha tenha uma explicação conhecida.

---

## ADR-036 — Testes de tela automatizados: Playwright com o backend demo, no PC e no CI (Chromium + WebKit)

**Data:** 2026-12-18 (implementação, integração com a 12.8b e a ADR-035, e validação)
**Status:** Decidido

### Contexto

Até a 12.8a, cada tela era validada por roteiros headless soltos no scratchpad (12.4 com 51 verificações, 12.5 com 51, 12.6b com 45, 12.7 com 47, 12.8a com 34), que se perdiam com uma limpeza e não rodavam no CI. A pendência "frontend sem testes automatizados" (RETOMADA) vira esta etapa. Durante ela, a main recebeu a 12.8b (ADR-034: o `api.js` escolhe a base pelo endereço) e o backup (ADR-035: cartão em Configurações e rotas `/backup/*`), e os testes foram ajustados aos dois. Relacionadas: ADR-024 (pytest e CI), ADR-025 (CORS), ADR-027 (estados de tela), ADR-033 (Service Worker), ADR-034 e ADR-035.

### Decisões

**A — Playwright + pytest-playwright, dentro do pytest**
- `playwright==1.65.2` e `pytest-playwright==0.10.0` no `requirements-dev.txt`. Os testes ficam em `tests/telas/` com o marcador `telas`.
- `python -m pytest` roda só o backend (`-m "not telas"` no `addopts`); as telas rodam com `python -m pytest -m telas`.
- **No PC:** o Edge instalado (`channel="msedge"`), sem baixar navegador. **No CI:** Chromium e WebKit, baixados pelo Playwright.

**B — Backend DEMO de verdade, nunca dados reais**
- A cada teste, um `scripts/demo_dashboard.py` novo, com banco temporário (`--banco`) e "hoje" fixo (`--hoje 2026-11-19`). O navegador usa o mesmo relógio (`clock.set_fixed_time`) e o fuso de Brasília, porque o CI roda em UTC.
- O frontend servido é uma **cópia** em pasta temporária (`servidor_frontend.py --pasta`), na porta 8000 ou 5500 (as únicas no CORS, ADR-025). Nela, o endereço da API é trocado e o `sw.js` pode ser alterado para simular uma versão nova, sem tocar no repositório.
- **Desde a 12.8b (ADR-034):** a troca vale para o ramo "no próprio PC" do `api.js`. Por isso a página é **sempre aberta em 127.0.0.1**, e o `abrir_app` confere isso (em outro endereço o app iria para `/api`). O ramo `/api` é coberto por `tests/unit/test_api_base.py`.
- A fatura da tela Importar é fictícia (`dados_ficticios.py`). O teste com a fatura real só roda com `FATURA_PDF_PATH` (pulado no CI).

**C — Backup SEMPRE isolado no demo, também no uso manual**
- **Motivo:** os testes de tela sobem o demo como **outro processo**, onde o `monkeypatch` das fixtures automáticas do `tests/conftest.py` (cofre falso, `logs/` temporária, sem `FINANCAS_BACKUP_*`) não chega. Sem isolamento, abrir Configurações leria o `logs/backup-status.json` real, e "Fazer backup agora" usaria o cofre real do Windows, as variáveis reais (o Drive) e gravaria em `logs/`.
- O próprio `demo_dashboard.py` passa a usar um **cofre falso na memória**, com `SENHA_DEMO`, uma senha pública que só protege dados fictícios. `logs/`, a pasta local e o "Meu Drive" ficam numa pasta temporária, e as variáveis `FINANCAS_BACKUP_*` da máquina são **substituídas**. Com `--hoje`, o relógio do backup fica no meio-dia de Brasília desse dia.
- **Trava:** o demo não sobe se a pasta do backup não estiver dentro da pasta temporária do sistema, se estiver dentro do repositório, ou se qualquer caminho que as rotas vão usar (`Configuracao.do_ambiente()`) sair dela. Coberta por `tests/unit/test_demo_backup_isolado.py`, que também prova que as variáveis "da máquina" são trocadas e que o zip só sai nas pastas temporárias.
- Opções para os testes: `--pasta-backup`, `--backup-sem-drive` e `--backup-sem-senha`.

**D — O que é coberto (49 testes, 291 verificações)**
- Os roteiros da 12.4, 12.5, 12.6b, 12.7 e 12.8a foram migrados: Registrar 7, Histórico 7, Importar 7, Tetos 6 e PWA 6. O Dashboard ganhou 7 testes novos (a 12.3 só tinha capturas). Configurações tem 9: aviso de versão, ponto e **6 do cartão de Backup**.
- **Cartão de Backup:** nunca feito; "Fazer backup agora" até "Backup feito", com as duas linhas e o zip igual na pasta local e no "Drive", que abre com a senha do cofre falso; Drive indisponível (só local, com alerta); falha sem senha; atrasado (status de 5 dias antes); nenhum caminho ou nome de arquivo na tela. Cada teste confere também que o `logs/` real do repositório não mudou.

**E — CI com dois trabalhos**
- `testes` (pytest + cobertura, ADR-024) e `telas` (`playwright install --with-deps chromium webkit` + `pytest -m telas --browser chromium --browser webkit`). **A main só avança com os dois verdes.**
- **Tempo, no run verde:** o trabalho `telas` levou **2 min 43 s** (33 s para instalar os navegadores, **1 min 58 s** de testes); o `testes`, 26 s. Como rodam em paralelo, o CI passou de ~30 s para **~3 min** por push.

**F — Falhas do CI legíveis sem login**
- Só no GitHub Actions (`GITHUB_ACTIONS`), o conftest das telas transforma cada teste que falha numa anotação `::error`, com o nome do teste e as linhas `E` do erro. O log completo do CI exige login e o `gh` não está no notebook do trabalho; as anotações são públicas pela API. Fora do CI, nada muda.
- Detalhe: a anotação começa com uma quebra de linha, porque o `-q` imprime os pontos de progresso sem quebrar a linha e o GitHub só reconhece o comando no início dela.

**G — Esperar o estado, não o quadro (ajudante `chega_a`)**
- Trocar de tela e preencher ou limpar o formulário não acontecem no mesmo quadro (ADR-028 G). Dois testes conferiam logo depois da troca e falhavam às vezes no Chromium do CI e sempre no WebKit: Histórico, ao abrir a edição de um manual, e Registrar, ao reabrir o formulário limpo. Agora eles esperam o estado (até 5 s) e depois conferem exatamente o mesmo.

### Alternativas consideradas

- **Manter os roteiros soltos no scratchpad:** sem CI e perdidos a cada limpeza. Descartado.
- **Simular a API no navegador (`page.route` para tudo):** mais rápido, mas não testa o backend de verdade nem o contrato. Fica restrito a simular erros, atrasos e falhas parciais.
- **Backup do demo isolado só nos testes (por variável de ambiente):** deixaria o demo manual livre para tocar o cofre e o Drive reais. Descartado: o isolamento vale sempre.
- **Simular as rotas `/backup/*` com `page.route`:** não testaria o backup de verdade (zip, senha, Drive indisponível). Descartado.
- **WebKit de Windows no PC:** tem falhas próprias (ver trade-offs). Fica opcional; vale o de Linux, do CI.
- **Paralelizar (`pytest-xdist`):** os testes usam portas fixas do CORS (8000/5500) e um demo por teste. Hoje 2 min não justificam. **Reabrir se** ficar lento.

### Trade-offs aceitos

- **As 5 telas que não testam o Service Worker rodam com ele BLOQUEADO** (Dashboard, Histórico, Importar, Registrar e Tetos, com `SEM_SERVICE_WORKER` no `apoio.py`). No WebKit, todo pedido da página entra no evento `fetch` do SW, mesmo os da API, que o `sw.js` deixa seguir sem `respondWith`. E o `page.route` do Playwright não enxerga pedidos que passam por um SW, então os testes que simulam erro ou atraso da API esperavam até o tempo acabar. O SW segue testado **ligado** em `test_pwa.py` e `test_configuracoes.py`. Nessas 5 telas, a convivência entre o SW e a tela não é coberta.
- **O WebKit do Playwright não é o Safari real.** Exemplo: o `<input type="date">` não existe nele e vira texto (o teste do foco confere pelo atributo, não por `.type`). Teclado, instalação do PWA, área segura e gestos não são cobertos: **o teste no iPhone continua necessário**.
- **O WebKit de Windows não é usado:** nele, 13 testes falhavam por causas próprias desse build (as mesmas do SW e das corridas, mais instabilidade). Vale o WebKit de Linux, do CI.
- **2 testes são pulados no WebKit, de propósito** (`so_chromium`):
  - `test_pwa.py::test_manifest_valido_e_instalavel`: os erros do manifest e a instalabilidade vêm do protocolo de depuração do Chromium (`Page.getAppManifest`), que o WebKit não tem.
  - `test_pwa.py::test_casca_vem_do_sw_e_a_api_nunca`: `Response.from_service_worker` só é confiável no Chromium.
  - No CI, também é pulado em cada navegador o teste da fatura real (sem `FATURA_PDF_PATH`).
- **O CI ficou ~3 min por push** (era ~30 s).
- **A troca do endereço da API é textual:** se o `api.js` mudar a forma de escrever `'http://127.0.0.1:5000'`, o conftest para com uma mensagem clara, e a troca precisa ser ajustada.

### Reabrir se

- **Subir a versão do Playwright** (ou do pytest-playwright): rodar as telas no CI antes e rever os dois pulos do WebKit e o bloqueio do SW, que podem deixar de ser necessários.
- **O `sw.js` passar a interceptar a API** (ex.: offline completo da 12.8c, fila no IndexedDB): o bloqueio do SW nas 5 telas esconderia justamente o novo comportamento. Elas precisam rodar com ele ligado, ou ganhar testes próprios com o SW ativo.
- **Os testes de tela ficarem lentos demais** (passar de ~5 min no CI): avaliar paralelizar, separar por navegador ou reaproveitar o demo entre testes.
- O `api.js` mudar de novo a escolha da base (12.9, deploy).
- A anotação `::error` deixar de bastar para ler as falhas (ex.: limite de 10 anotações por passo, com muitas falhas de uma vez).

### Validação

- **No PC (Python 3.14, Edge):** `pytest -m telas` com **49 aprovados**. `pytest` do backend com **544 aprovados** e cobertura de **98,47%** (8 testes novos da trava do demo).
- **WebKit de Windows** (usado só para diagnóstico): 47 aprovados e 2 pulados, depois das correções.
- **CI (commit da branch de trabalho):** `testes` e `telas` verdes, com Chromium 49 e WebKit 47 (mais os pulos previstos).
- **Isolamento:** a pasta `logs/` do repositório não existe antes nem depois das rodadas; nada novo no cofre do Windows.
- **Navegador (Gabriel, demo + frontend):** cartão "Nenhum backup feito ainda" → "Fazendo backup…" → "Backup feito", com as duas linhas e sem nenhum caminho na tela; `Test-Path .\logs` = False; `cmdkey /list` sem nada de financas.

### Justificativa

1. Testes que rodam a cada push trocam a validação manual de cada etapa por uma rede de proteção permanente. Os roteiros da 12.x deixam de se perder.
2. O demo de verdade testa o contrato com o backend, e os dados fictícios e o backup isolado garantem que nenhum teste toca o banco, o cofre ou o Drive reais.
3. O WebKit do CI é o mais perto do Safari do iPhone que roda automaticamente. Os limites (SW bloqueado em 5 telas, campo de data, iPhone real) ficam escritos para que cada falha futura tenha explicação conhecida.

---

## ADR-037 — Polimento (12.10a): alerta laranja, teto zero, linha herdada, esqueleto, prazos de rede e "Salvando…" (barra acima do teclado testada e rejeitada)

**Data:** 2026-12-22 (decisões de visual de 01/12 e do iPhone de 18/12; implementação, teste no iPhone e validação)
**Status:** Decidido

### Contexto

Fechamento visual do app antes do modo escuro (12.10b) e as pendências do teste no iPhone (ADR-034): o teclado escondia os botões do Registrar (ver K2 abaixo: tentamos resolver e **rejeitamos**), o app já aberto demorava a perceber que o PC caiu (o `fetch` não tinha prazo) e o primeiro registro ficou parado sem retorno. Relacionadas: ADR-022 (estados do teto), ADR-027 (estados de tela), ADR-028 (Registrar), ADR-033 (casca e carimbo), ADR-034 (iPhone), ADR-035 (backup) e ADR-036 (testes de tela).

### Decisões

**1 — Alerta em laranja, na mesma família (barra, texto e fundo)**
- Valores no `variables.css`: fundo `#FFF1E0` e texto/barra `#A8420A` (antes eram amarelos). Vale para todo lugar que usa a cor de alerta: a barra "quase no teto", a faixa de alterações não salvas dos Tetos, o total da fatura que não confere e a faixa do cartão de Backup.
- **Contraste WCAG (AA) conferido:** texto sobre o fundo **5,48:1** (mínimo 4,5), barra sobre branco **6,09:1** e sobre o trilho cinza **4,83:1** (mínimo 3 para elementos gráficos). Um teste de unidade lê as cores do CSS e falha se algum par cair abaixo disso.
- "Estourado" continua vermelho. Laranja e vermelho têm brilho parecido; por isso nunca dependem só da cor (cada um traz texto próprio).

**2 — Teto zero**
- Sem gasto: **"Sem gastos permitidos"**, sem barra e sem porcentagem. Nunca "0% do teto".
- Com gasto: **"R$ X · teto zero"** em laranja, sem barra e sem a linha "acima do teto".
- **Isto troca o vermelho de hoje** (antes, teto zero com gasto era "estourado": barra cheia vermelha e "+R$ X acima do teto"). **Motivo (decisão do Gabriel): tratar como aviso, não como estouro.** Quem põe teto zero quer "não gastar nada", e um gasto ali pede atenção, mas não é o mesmo que passar de um limite numérico.
- Todos os tetos em zero: o Dashboard continua tratando como "sem tetos" (convite "Defina tetos"), porque o total dos tetos é zero. Mantido de propósito (caso raro); reabrir se alguém usar tetos todos zero de verdade.

**3 — Linha herdada (Tetos)**
- Tracejado forte (2 px, `#525252`), fundo cinza (`#F5F5F5`) e etiqueta **"herdado"**. O valor do campo usa `#525252` (o cinza secundário ficaria abaixo de 4,5:1 sobre o fundo cinza).

**4 — Esqueleto de carregamento**
- Só depois de **~300 ms** de espera e só na primeira carga (Dashboard, Histórico, Tetos, lista da importação e categorias do Registrar). Pulsa em ~1,5 s e fica **parado** com `prefers-reduced-motion`. O texto "Carregando…" continua, invisível, para leitor de tela.
- A primeira carga no 4G levou 2,2 a 3,2 s no teste do iPhone, então o esqueleto aparece na prática.

**5 — `requirements.txt` de UTF-16 para UTF-8**
- UTF-8 sem BOM, CRLF, versões `==` e marcadores de plataforma mantidos. Um teste cobra o formato.

**T2 — Prazo em TODA chamada do `api.js`**
- Leituras **10 s**, gravações **15 s**, importação do PDF **60 s**. Valores em um bloco único (`PRAZOS_MS`, topo do `api.js`) para ajustar com o uso; um teste trava os valores iniciais. O acompanhamento do backup mantém o limite de 60 s (cada consulta de status é uma leitura de 10 s).
- Implementado com `AbortController`; o prazo cobre o pedido e a leitura do corpo da resposta.

**M2 — Gravação que estoura o prazo**
- Mensagem: **"Não deu para confirmar se salvou."** + onde conferir. O formulário continua preenchido.
  - Gasto (Registrar, Histórico, importação): "Confira no Histórico antes de tentar de novo." + botão **Ver Histórico** (abre o mês do gasto; dentro do próprio Histórico, o botão recarrega a lista).
  - Tetos: "Recarregue os tetos antes de tentar de novo." + **Recarregar** (a fila de gravação para na primeira dúvida: continuar só repetiria a espera de 15 s).
  - Criar subcategoria: "Recarregue as categorias…" + **Recarregar**. Backup: "Recarregue o estado do backup…" + **Recarregar**.
- Leitura que estoura: estado de erro que já existe ("Tentar de novo"), com "O PC não respondeu a tempo".

**Recarga ao voltar do segundo plano**
- Depois de **5 s** oculto, ao voltar o app recarrega o Dashboard, o Histórico e os Tetos (Tetos **sem perder o que foi digitado**); o Registrar e a Importação não recarregam. O prazo de 10 s mostra o erro se o PC estiver suspenso.
- O contexto da 12.3 dizia que o Dashboard "recarrega ao ficar visível": isso sempre significou **a tela voltar a ser a ativa** (troca de tela e de mês), nunca o app voltar do segundo plano. O comportamento novo é acréscimo, não conserto de algo perdido.

**S2 — Botão que grava**
- Bloqueia **na hora** (sem toque duplo); o texto só vira "Salvando…" se a espera passar de ~300 ms (mesma regra do esqueleto).

**R2 — Gravações cobertas (todas)**
- Registrar (novo e edição, incluindo categorizar importado e nota), criar subcategoria (Registrar e importação), Histórico (aceitar sugestão e apagar), "Desfazer" do aviso, salvar Tetos, importação (importar, categorizar um item, aceitar todas) e o botão "Fazer backup agora" (só o pedido que dispara; o "Fazendo backup…" segue como estava). A prévia da fatura leva o prazo de 60 s, mas não grava: estourar nela não deixa dúvida.

**K2 — Barra de Salvar acima do teclado: implementada, testada no iPhone e REJEITADA**
- Foi implementada como planejado: no Registrar, com o teclado aberto, uma barra fixa com o resumo da escolha e o Salvar acima do teclado, medindo o `visualViewport`. Nos testes automáticos (com um `visualViewport` falso) tudo passava.
- No iPhone real (teste com o demo, 22/12) a barra subiu com o teclado, mas com um efeito de **"travar/pular"** que não agradou. **Causa:** o iOS só atualiza o `visualViewport` **ao fim da animação do teclado**; antes disso a barra fica na posição antiga e depois salta para a nova. Não há como acompanhar o teclado quadro a quadro com essa API.
- **Decisão do Gabriel: remover a K2** e voltar ao modelo anterior (Salvar no fim do formulário, sem barra). O código, o CSS, o arquivo `teclado-virtual.js` (e sua entrada no `PRE_CACHE`) e os testes da barra foram retirados.
- **A pendência "o teclado esconde o Salvar" fica ACEITA:** com o teclado aberto dá para rolar a tela até o botão (como já era).
- **Enter no PC não mudou** e agora tem teste que o trava: salva quando o formulário está completo e não faz nada quando falta algo (o botão está desativado).

**Carimbo da casca:** `VERSAO_CACHE` 2026.12.22-1; o arquivo novo `js/util/espera.js` entra no `PRE_CACHE`.

### Alternativas consideradas

- **Prazo único para tudo:** a importação do PDF levaria 60 s também nas leituras, e o PC suspenso demoraria um minuto para ser percebido. Por tipo, o erro sai em 10 s.
- **Repetir a gravação sozinho depois do prazo:** criaria gasto duplicado se a primeira chegou ao PC. Descartado até existir a chave de idempotência (12.8c).
- **Esqueleto imediato:** piscaria em toda carga rápida. Por isso a regra dos 300 ms.
- **K1 — rolar sozinho até o Salvar ao focar um campo:** não foi tentada; é a alternativa mais simples se a pendência do teclado voltar a incomodar (o risco é a tela "pular" ao focar, o mesmo tipo de efeito que rejeitou a K2).
- **K3 — Salvar perto do campo de valor** (por exemplo, o botão logo abaixo do valor, antes das categorias): não foi tentada; muda a ordem do formulário (valor → categoria → data), e a meta é salvar em menos de 10 s.
- **Recarregar sempre ao voltar do segundo plano (sem mínimo):** trocas rápidas de app disparariam consultas à toa; os 5 s evitam isso.

### Trade-offs aceitos

- **O M2 não evita a duplicata.** Depois do prazo o gasto pode ter sido salvo; a tela só avisa e leva a conferir. A solução definitiva é a chave de idempotência da **12.8c**.
- **Prazos iniciais (10/15/60 s) a ajustar pelo uso.** No 4G fraco, 10 s pode dar alarme falso; no outro extremo, 15 s é a espera máxima de quem grava com o PC caído.
- **Depois de "Ver Histórico", o formulário do Registrar abre limpo** ao voltar (não restauramos o rascunho: restaurar poderia levar a salvar duas vezes o gasto que, afinal, tinha sido salvo).
- **Laranja e vermelho próximos para quem tem daltonismo:** mitigado com textos diferentes, não eliminado.
- **A recarga ao voltar do segundo plano faz uma consulta a mais** (ao reabrir o app); não interrompe o que está sendo digitado, mas mostra o erro de rede mesmo que o usuário só queira olhar a tela.
- **O teclado do celular continua podendo esconder o botão Salvar** (pendência aceita; dá para rolar). Ver a K2 rejeitada e as alternativas K1 e K3.
- **Pendência conhecida:** intermitências nos testes de tela, quase todas no WebKit, sem causa identificada; passam isoladas; corrigidas só as leituras cedo demais no Desfazer e no estado do SW.
- O cache do app (casca) muda: quem já tem o app recebe o aviso de versão nova.

### Reabrir se

- **12.8c (chave de idempotência):** aí o M2 passa a repetir com segurança em vez de pedir conferência.
- **Reclamações de alarme falso no 4G** (prazos curtos demais): subir 10/15 s.
- **Reclamações de que o teclado atrapalha o Salvar:** tentar a **K1** (rolar sozinho até o Salvar ao focar) ou a **K3** (Salvar perto do campo de valor). Reabrir a barra fixa (K2) só se o iOS passar a atualizar o `visualViewport` durante a animação do teclado.
- **Se a mesma intermitência aparecer 2 vezes no CI, investigar a causa (não aumentar prazos nem repetir até passar).**
- Alguém usar teto zero em todas as categorias (hoje cai no convite "Defina tetos").
- 12.10b (modo escuro): o laranja e os cinzas precisam de novos pares de contraste.

### Validação

- **pytest (backend e unidades):** **555 passaram, 0 ignorados**, cobertura **98,5%** (os testes de tela são outra execução).
- **Testes de tela (Chromium e WebKit, como no CI):** última rodada completa: **136 passaram, 2 ignorados de propósito** (só no Chromium), **0 falhas**. As rodadas anteriores desta etapa tiveram, a cada vez, 1 ou 2 intermitências **diferentes** (todas no WebKit ou na preparação do demo, passando isoladas); as causas encontradas foram leituras do DOM cedo demais, corrigidas para esperar (`Desfazer` do Registrar e estado do Service Worker). Novos em `tests/telas/test_polimento.py`: prazo estourado numa gravação (M2, formulário preenchido, Ver Histórico) e numa leitura (erro e Tentar de novo), nos Tetos (fila para), no apagar do Histórico, em criar subcategoria e no backup; "Salvando…" só depois de ~300 ms (e nunca com API rápida); esqueleto só depois de ~300 ms, nunca com carga rápida, parado com movimento reduzido; teto zero com e sem gasto; linha herdada; cores de alerta; Enter no PC; recarga ao voltar do segundo plano (Dashboard, Histórico, Tetos preservando o digitado, Registrar sem recarregar, troca rápida ignorada, PC suspenso com erro dentro do prazo).
- **Contraste e prazos:** testes de unidade sobre o CSS e sobre o texto do `api.js`; `requirements.txt` em UTF-8 (teste de formato, `pip install --dry-run` e `pip check`).
- **Banco real:** hash do `financas.db` idêntico antes e depois; testes e demo só com bancos temporários.
- **iPhone (22/12, com o demo, pelo Tailscale):** aviso de versão nova e atualização OK; cores laranja, teto zero e "Sem gastos permitidos" OK; linhas herdadas OK; salvar OK; **PC suspenso:** gravação → mensagem de dúvida ("Não deu para confirmar se salvou…") com o formulário preenchido e botão Ver Histórico OK; **voltar do segundo plano** com o PC suspenso → erro com "Tentar de novo" dentro do prazo OK. **Barra K2 (passos 4 e 5): subiu com o teclado, mas com efeito de travar/pular; rejeitada e removida.**

### Justificativa

1. Sem prazo, o app não distingue "PC caído" de "rede lenta": um prazo por tipo dá erro rápido nas leituras e, nas gravações, uma frase honesta ("não deu para confirmar") em vez de afirmar sucesso ou falha.
2. Esperar 300 ms antes de qualquer sinal de espera evita piscadas e respostas rápidas parecerem instáveis; bloquear o botão na hora evita o toque duplo.
3. A barra fixa acima do teclado foi tentada e rejeitada com o aparelho na mão; a pendência do teclado fica aceita e as alternativas ficam registradas, em vez de manter um efeito que incomoda.
4. Cores, contraste e formato do `requirements.txt` ficam travados por testes, para que uma troca futura (modo escuro) seja uma decisão consciente.

## ADR-038 — Modo escuro (12.10b): Automático / Claro / Escuro, "preto total", escolha por aparelho e paleta com contraste conferido

**Data:** 2026-12-24 (decisões de 25/11 e 23/12; implementação, teste no PC e no iPhone e validação)
**Status:** Decidido

### Contexto

Último item visual antes do uso diário: o app só tinha o modo claro. Requisitos do Gabriel (25/11): padrão **Automático** (segue o aparelho), escolha manual em Configurações, variante **"preto total"** em todas as telas e barra de status acompanhando o modo. Relacionadas: ADR-033 (casca e carimbo), ADR-034 (iPhone), ADR-036 (testes de tela) e ADR-037 (cores de alerta e contraste, que previu "o laranja e os cinzas precisam de novos pares de contraste").

### Decisões

**A2 — Configurações → "Aparência"**
- Seletor de 3 opções: **Automático | Claro | Escuro**, mais a chave **"Escuro em preto total"**. A chave define **qual** escuro vale sempre que o app estiver escuro (inclusive no Automático). Texto de apoio: "Automático segue o iPhone ou o Windows."
- A mudança vale **na hora**, sem recarregar. No Automático, se o aparelho trocar de modo com o app aberto, o app troca junto.

**C1 — Preto total**
- Fundo e cartões ficam no **mesmo `#000000`**; os cartões se separam só por **bordas finas** (`#333333`).

**D1 — Avisos no escuro**
- Fundo escuro tingido + texto claro (laranja e vermelho; também verde para "folgado"). **Sem fundos pastel claros.** No preto total o fundo do aviso é preto e **a borda carrega a cor**.

**E1 — Escolha guardada por aparelho**
- `localStorage` (`financas.aparencia` = auto/claro/escuro e `financas.escuroPretoTotal`), sempre com `try/catch`: se a leitura ou a escrita falhar, vale o Automático. **Nada vai ao backend nem ao banco.**

**Como funciona (implementação)**
- **`js/tema.js`**, síncrono no `<head>`, **antes do CSS**: decide o modo e grava `data-tema="claro|escuro"` e `data-preto="true"` no `<html>` antes de qualquer pintura, evitando o "clarão do tema errado" dentro do app. Expõe `window.tema` (obter, definirModo, definirPreto, aplicar) e escuta `matchMedia('(prefers-color-scheme: dark)')`.
- **CSS:** variáveis em 3 blocos (`:root` claro, `html[data-tema="escuro"]`, `html[data-tema="escuro"][data-preto="true"]`), **sem `@media` de tema** (só uma fonte de verdade). `color-scheme` por modo (barras de rolagem e campos nativos acompanham).
- **`theme-color`:** duas tags com `media` (claro/escuro) para o Automático; na escolha manual o JS remove o `media` e fixa a cor. A barra é `#000000` nos três modos (decisão do Gabriel: manter a barra preta no claro).
- **Manifest:** `theme_color` `#000000` e `background_color` `#FFFFFF` (valores do modo claro; o manifest é estático e não pode seguir a escolha do aparelho).
- **Novos papéis de cor:** `--cor-cartao`, `--cor-barra`, `--cor-borda-campo`, `--cor-herdado-*`, `--cor-etiqueta-texto` e `--cor-estado-*-borda`. Os estados de alerta usam `box-shadow: inset` como borda, que no claro é transparente e no preto total leva a cor.
- **Carimbo:** `VERSAO_CACHE` 2026.12.23-1; `js/tema.js` entra no `PRE_CACHE`.

**Paleta final** (primárias novas no `variables.css`)
- Escuro: fundo `#121212`, cartão `#1A1A1A`, borda `#2C2C2C`, texto `#EDEDED`, secundário `#A3A3A3`, borda de campo `#737373`.
- Alerta (laranja): texto/barra `#FDBA74`, fundo `#2A1A0C`. Estourado (vermelho): `#FCA5A5` / `#2A1212`. Folgado (verde): `#86EFAC` / `#0F2A18`. Herdado: fundo `#262626`, valor/etiqueta `#D4D4D4`, tracejado `#A3A3A3`.
- Preto total: fundo e cartão `#000000`, borda `#333333`, fundo dos avisos `#000000` (borda na cor do aviso), herdado `#1A1A1A`.
- Botão principal e ícone ativo: `#EDEDED` (texto do botão sobre ele: `#121212` no escuro, `#000000` no preto).
- **Cores que mudaram em relação à paleta de partida aprovada, e o motivo de cada uma:**
  1. **Barra de alerta e de estourado = a mesma cor do texto** (`#FDBA74` e `#FCA5A5`), sem os `#FB923C` e `#F87171` à parte. Motivo: um conjunto de variáveis só por estado; os contrastes da barra ficaram altos (7,4 a 8,3 contra o trilho).
  2. **Cartão só `#1A1A1A`** (sem o `#1E1E1E`). Motivo: um único tom de cartão; texto/cartão 14,9:1.
  3. **Borda de campo nova, `#737373`** (`--cor-borda-campo`), em campos, pílulas, categorias e linha do valor. Motivo: a borda de cartão `#2C2C2C` não chega a 3:1 e o campo some; a nova dá 3,95 (fundo) e 3,67 (cartão) no escuro e 4,43 no preto (mínimo 3:1 para elementos gráficos). Aprovada no plano.
  4. **Pares escuros novos de "folgado" (`#86EFAC` / `#0F2A18`) e "herdado" (fundo `#262626`, valor `#D4D4D4`, tracejado `#A3A3A3`; no preto, fundo `#1A1A1A`)**, que não estavam na paleta. Motivo: sem eles a barra verde e a linha herdada dos Tetos continuariam com as cores do modo claro.
  5. **Preto total: fundo dos avisos `#000000` com a borda na cor do aviso.** Motivo: a regra C1/D1 (sem blocos de cor sobre o preto); a borda mantém o contraste de 11,1 a 15,0.

**Tabela de contraste (WCAG; mínimo 4,5 para texto e 3 para elementos gráficos).** Gerada por `python tests/unit/test_contraste_cores.py`, que lê o CSS; os mesmos pares são travados pelo teste de unidade (69 casos).

| Par | Modo | Contraste | Mínimo |
|---|---|---|---|
| texto / fundo (#000000 / #FFFFFF) | claro | 21.00 | 4.5 |
| texto / fundo (#EDEDED / #121212) | escuro | 16.00 | 4.5 |
| texto / fundo (#EDEDED / #000000) | preto | 17.94 | 4.5 |
| texto / cartão (#000000 / #FFFFFF) | claro | 21.00 | 4.5 |
| texto / cartão (#EDEDED / #1A1A1A) | escuro | 14.87 | 4.5 |
| texto / cartão (#EDEDED / #000000) | preto | 17.94 | 4.5 |
| secundário / fundo (#737373 / #FFFFFF) | claro | 4.74 | 4.5 |
| secundário / fundo (#A3A3A3 / #121212) | escuro | 7.43 | 4.5 |
| secundário / fundo (#A3A3A3 / #000000) | preto | 8.33 | 4.5 |
| secundário / cartão (#737373 / #FFFFFF) | claro | 4.74 | 4.5 |
| secundário / cartão (#A3A3A3 / #1A1A1A) | escuro | 6.90 | 4.5 |
| secundário / cartão (#A3A3A3 / #000000) | preto | 8.33 | 4.5 |
| secundário / barra inferior (#737373 / #FFFFFF) | claro | 4.74 | 4.5 |
| secundário / barra inferior (#A3A3A3 / #000000) | escuro | 8.33 | 4.5 |
| secundário / barra inferior (#A3A3A3 / #000000) | preto | 8.33 | 4.5 |
| ícone ativo / barra inferior (#000000 / #FFFFFF) | claro | 21.00 | 4.5 |
| ícone ativo / barra inferior (#EDEDED / #000000) | escuro | 17.94 | 4.5 |
| ícone ativo / barra inferior (#EDEDED / #000000) | preto | 17.94 | 4.5 |
| texto do botão / botão (#FFFFFF / #000000) | claro | 21.00 | 4.5 |
| texto do botão / botão (#121212 / #EDEDED) | escuro | 16.00 | 4.5 |
| texto do botão / botão (#000000 / #EDEDED) | preto | 17.94 | 4.5 |
| alerta: texto / fundo (#A8420A / #FFF1E0) | claro | 5.48 | 4.5 |
| alerta: texto / fundo (#FDBA74 / #2A1A0C) | escuro | 9.95 | 4.5 |
| alerta: texto / fundo (#FDBA74 / #000000) | preto | 12.45 | 4.5 |
| estourado: texto / fundo (#B42318 / #FDECEC) | claro | 5.76 | 4.5 |
| estourado: texto / fundo (#FCA5A5 / #2A1212) | escuro | 9.27 | 4.5 |
| estourado: texto / fundo (#FCA5A5 / #000000) | preto | 11.06 | 4.5 |
| folgado: texto / fundo (#1E7B3B / #EAF7EE) | claro | 4.82 | 4.5 |
| folgado: texto / fundo (#86EFAC / #0F2A18) | escuro | 10.96 | 4.5 |
| folgado: texto / fundo (#86EFAC / #000000) | preto | 14.96 | 4.5 |
| alerta: barra / trilho (#A8420A / #E5E5E5) | claro | 4.83 | 3 |
| alerta: barra / trilho (#FDBA74 / #2C2C2C) | escuro | 8.28 | 3 |
| alerta: barra / trilho (#FDBA74 / #333333) | preto | 7.49 | 3 |
| estourado: barra / trilho (#B42318 / #E5E5E5) | claro | 5.22 | 3 |
| estourado: barra / trilho (#FCA5A5 / #2C2C2C) | escuro | 7.36 | 3 |
| estourado: barra / trilho (#FCA5A5 / #333333) | preto | 6.66 | 3 |
| folgado: barra / trilho (#1E7B3B / #E5E5E5) | claro | 4.22 | 3 |
| folgado: barra / trilho (#86EFAC / #2C2C2C) | escuro | 9.95 | 3 |
| folgado: barra / trilho (#86EFAC / #333333) | preto | 9.00 | 3 |
| barra normal / trilho (#000000 / #E5E5E5) | claro | 16.67 | 3 |
| barra normal / trilho (#EDEDED / #2C2C2C) | escuro | 11.93 | 3 |
| barra normal / trilho (#EDEDED / #333333) | preto | 10.79 | 3 |
| alerta: barra / fundo (#A8420A / #FFFFFF) | claro | 6.09 | 3 |
| alerta: barra / fundo (#FDBA74 / #121212) | escuro | 11.11 | 3 |
| alerta: barra / fundo (#FDBA74 / #000000) | preto | 12.45 | 3 |
| estourado: barra / fundo (#B42318 / #FFFFFF) | claro | 6.57 | 3 |
| estourado: barra / fundo (#FCA5A5 / #121212) | escuro | 9.87 | 3 |
| estourado: barra / fundo (#FCA5A5 / #000000) | preto | 11.06 | 3 |
| herdado: valor / fundo (#525252 / #F5F5F5) | claro | 7.17 | 4.5 |
| herdado: valor / fundo (#D4D4D4 / #262626) | escuro | 10.21 | 4.5 |
| herdado: valor / fundo (#D4D4D4 / #1A1A1A) | preto | 11.74 | 4.5 |
| herdado: etiqueta / fundo (#404040 / #F5F5F5) | claro | 9.51 | 4.5 |
| herdado: etiqueta / fundo (#D4D4D4 / #262626) | escuro | 10.21 | 4.5 |
| herdado: etiqueta / fundo (#D4D4D4 / #1A1A1A) | preto | 11.74 | 4.5 |
| herdado: tracejado / fundo (#525252 / #F5F5F5) | claro | 7.17 | 3 |
| herdado: tracejado / fundo (#A3A3A3 / #262626) | escuro | 6.00 | 3 |
| herdado: tracejado / fundo (#A3A3A3 / #1A1A1A) | preto | 6.90 | 3 |
| borda do campo / fundo (#737373 / #121212) | escuro | 3.95 | 3 |
| borda do campo / fundo (#737373 / #000000) | preto | 4.43 | 3 |
| borda do campo / cartão (#737373 / #1A1A1A) | escuro | 3.67 | 3 |
| borda do campo / cartão (#737373 / #000000) | preto | 4.43 | 3 |
| alerta: borda / fundo (preto total) (#FDBA74 / #000000) | preto | 12.45 | 3 |
| estourado: borda / fundo (preto total) (#FCA5A5 / #000000) | preto | 11.06 | 3 |
| folgado: borda / fundo (preto total) (#86EFAC / #000000) | preto | 14.96 | 3 |

**Testes**
- **Testes de tela existentes (13.1 e 12.10a) fixados no modo claro:** `color_scheme: "light"` no `conftest.py` e `localStorage` limpo, para não dependerem do modo do navegador ou do Windows. **Só o `test_tema.py` troca de modo.**
- **`tests/telas/test_tema.py` (11 testes por navegador):** padrão Automático em claro; Automático segue o sistema (ao abrir e com o app aberto); `theme-color`; seletor vale na hora e sobrevive ao recarregar; Claro manual ignora o sistema escuro; chave do preto total (na hora, no Automático, persistência, desligar); **tema já no `<html>` antes do CSS** (observador de DOM; manual e automático); `localStorage` que falha; passada por Configurações, Dashboard, Registrar, Histórico e Tetos em escuro e preto, conferindo cores computadas.
- **Unidade:** contraste ampliado aos 3 modos; manifest e duas tags `theme-color`; `tema.js` antes do CSS e sem `defer`.

### Alternativas consideradas

- **A1 — 4 opções no seletor** (Automático, Claro, Escuro, Preto total): mistura "qual modo" com "qual escuro" e esconderia o preto total para quem usa o Automático. Com a chave separada, o preto total vale também no Automático.
- **A3 — sem cinza escuro, só preto total:** simples, mas cansa a vista em telas LCD e exagera o brilho dos textos; o cinza `#121212` é o padrão da maioria dos apps.
- **C2 — cartões quase pretos sobre fundo preto** (por exemplo `#0A0A0A`): diferença imperceptível em muitas telas; a borda fina é mais clara que a diferença de tom.
- **D2 — manter fundos claros nos avisos:** "bloco de luz" no meio da tela escura, ofuscante à noite e contrário ao propósito do modo.
- **E2 — guardar a escolha no servidor:** acompanharia o usuário entre aparelhos, mas exige coluna/tabela no banco, uma chamada à rede antes de pintar a primeira tela (atrasa a abertura ou piscaria o tema errado) e a escolha de aparência não afeta os dados.
- **Barras de alerta mais saturadas** (`#FB923C`, `#F87171`): descartadas para manter uma única cor por estado; reabrir se parecerem apagadas.

### Trade-offs aceitos

- **A escolha não acompanha entre aparelhos (E1):** cada aparelho (iPhone, cada navegador do PC) guarda a sua. Limpar os dados do site volta ao Automático.
- **Clarão branco ao abrir o app do zero com o modo escuro (medido no iPhone, 24/12):** aparece tanto na escolha manual quanto no Automático. **Causa provável:** o iOS usa o `background_color` do manifest (`#FFFFFF`) na abertura, antes de qualquer código do app rodar; é coerente com o teste no iPhone, **mas não foi verificado com a cor trocada**. **Decisão do Gabriel: aceitar (opção a)** e registrar. Dentro do app não há clarão (o tema é aplicado antes do CSS).
- **Barra de cor = cor do texto de alerta** (sem tom à parte): menos variáveis, barras um pouco mais claras que o ideal para quem prefere cores saturadas.
- **Manifest em claro:** quem usa o app no modo escuro vê o `background_color` claro só na abertura (o item do clarão acima).
- **Pendência conhecida (herdada da ADR-037):** intermitências nos testes de tela, quase todas no WebKit, sem causa identificada; passam isoladas. Nesta etapa a única intermitência encontrada era erro **meu** no `test_tema.py` (passei uma função para `chega_a`, que espera uma expressão), corrigido e avisado no `CLAUDE.md`.
- **Nova intermitência medida (atualiza a pendência da ADR-037):** `test_manifest_valido_e_instalavel[chromium]` (`tests/telas/test_pwa.py`), que abre um **perfil persistente do Edge**; a espera de ativação do Service Worker (`_abrir_controlado`, linha 22) estoura os 30 s. Medido em 24/12: **2 falhas em 15 execuções isoladas na `main` fe67a9f** (sem nenhuma mudança desta etapa) e **2 na branch** (1 na rodada completa de telas e 1 em 10 execuções do arquivo); passa isolado. **Causa não identificada**; não é do modo escuro. Por isso não foi alterado prazo nem feito retry.

### Reabrir se

- **Ícone definitivo (decisão D4 da 12.8a):** quando o Gabriel criar o ícone definitivo, **desenhar também uma tela de abertura própria** (com a logo ou uma mensagem) que **substitua o clarão por uma abertura intencional**. Etapa visual ainda a estruturar.
- **O clarão incomodar antes disso**, alternativas já levantadas: **(b)** imagens de abertura escuras (`apple-touch-startup-image`): frágeis por exigirem um arquivo por tamanho de iPhone, e provavelmente só seguiriam o sistema, não a escolha manual; **(c)** abertura escura para todos (`background_color` escuro no manifest): troca o problema por um **clarão inverso** para quem usa o claro.
- **Barra de status deixar de seguir a escolha manual** em uma versão futura do iOS (hoje validada; ver Validação).
- **`test_manifest_valido_e_instalavel[chromium]` falhar no CI:** investigar a causa (perfil persistente do Edge e ativação do Service Worker); não aumentar o prazo de 30 s nem repetir até passar.
- **Se a mesma intermitência aparecer 2 vezes no CI, investigar a causa (não aumentar prazos nem repetir até passar).**
- Barras de alerta parecerem apagadas no escuro (adotar tons mais saturados e conferir o contraste).
- Novas cores no app: precisam de variável nos 3 blocos e de par de contraste no teste (regra no `CLAUDE.md`).

### Validação

- **pytest (backend e unidades):** **620 passaram, 80 desmarcados** (testes de tela são outra execução), cobertura **98,48%**. Eram 555 na ADR-037: os **65 novos** são só dos dois arquivos de unidade (118 testes coletados contra 53 antes): o teste de contraste parametrizado nos 3 modos e os testes de casca/manifest e de `tema.js` antes do CSS.
- **Testes de tela (Chromium e WebKit, como no CI):** **158 passaram, 2 ignorados de propósito, 0 falhas** na primeira rodada completa.
- **Banco real:** hash do `financas.db` idêntico antes e depois; testes e demo só com bancos temporários.
- **iPhone (com o demo, pelo Tailscale, 24/12):** aviso de versão nova e atualização OK; Aparência com Automático, chave desligada e texto de apoio OK; escuro manual e preto total legíveis em todas as telas, cartões só com borda e avisos com borda colorida; Automático troca junto com o iPhone sem recarregar.
- **Barra de status (risco 1): validada no iPhone.** No app instalado ela **acompanha a escolha manual nos dois sentidos**: iPhone claro + app Escuro → relógio e bateria brancos e legíveis; iPhone escuro + app Claro → também correto. Nada a mudar.
- **Clarão branco ao abrir do zero (risco 2): confirmado** no escuro (manual e Automático) e **aceito** (ver Trade-offs).
- **PC (Windows claro/escuro):** Automático acompanha o Windows com o app aberto; Claro e Escuro manuais prevalecem; preto total persiste depois de fechar e reabrir o navegador.

### Justificativa

1. Separar "qual modo" (3 opções) de "qual escuro" (chave) cobre o Automático e o preto total sem multiplicar opções.
2. Aplicar o tema num script síncrono antes do CSS elimina o clarão do tema errado dentro do app, e um único conjunto de variáveis em 3 blocos mantém uma só fonte de verdade.
3. Guardar a escolha por aparelho (E1) não toca no backend nem no banco e é imediato; a perda entre aparelhos é pequena frente ao custo do servidor (E2).
4. Os 3 modos têm todos os pares de cor conferidos pelo teste de contraste, e a barra de status foi validada no aparelho real; o que o iOS não permite (clarão de abertura) ficou registrado com um caminho de evolução (tela de abertura própria).
