# CLAUDE.md — Finanças App

Instruções para o Claude Code neste repositório. Leia antes de qualquer tarefa.

## Idioma

Responda sempre em **português**. Comentários de código, mensagens de commit, ADRs e documentação também em português.

## O projeto em uma frase

App de controle financeiro pessoal (PWA): registrar um gasto em menos de 10 segundos e responder em 5 segundos "estou estourando algum teto?". Backend Flask + SQLite; frontend HTML/CSS/JS com Alpine.js, sem build.

## Estrutura

```
backend/
  main.py               rotas Flask, validação, CORS (ADR-025); roda em debug (desenvolvimento)
  servir.py             API do uso diário: waitress em 127.0.0.1:5000, sem debug
  app/registro.py       log dos servidores: só horário, método, rota e código, com rotação
  app/backup.py         backup do banco: cópia SQLite, zip AES-256, teste F1, retenção, trava, status (ADR-035)
  app/fatura/leitor.py  parser da fatura Bradesco (pdfplumber)
  app/db/               SQL puro, um arquivo por recurso (ADR-004)
frontend/
  index.html            SPA: cada tela é uma <section> (6: dashboard, registrar, tetos,
                        configuracoes, historico, importar — ADRs 026-v2 e 029-v2)
  sw.js                 Service Worker da casca offline: VERSAO_CACHE + PRE_CACHE (ADR-033)
  manifest.json         manifest do PWA (ADR-033)
  favicon.ico           16/32/48 px
  icons/                ícones do PWA (provisórios) + LEIAME.md: tamanhos e área segura
  vendor/               Alpine e Tabler locais + LEIAME.md: origem e hashes (ADR-026-v2)
  css/                  reset, variables (3 camadas), style
  js/api.js             window.api — todas as rotas do backend
  js/app.js             Alpine.store('app') — estado compartilhado
  js/pwa.js             registro do Service Worker e aviso de versão nova
  js/telas/             Alpine.data por tela
  js/util/              formatadores (window.formatar), máscara de centavos (window.mascaraCentavos),
                        seletor de categoria (window.seletorCategoria + mesclarComponente),
                        espera longa de 300 ms (window.espera)
scripts/demo_dashboard.py   API com banco fictício para testes visuais
scripts/servidor_frontend.py  serve frontend/ sem cache (desenvolvimento)
scripts/carimbar_casca.py   registra versão + hash da casca em tests/casca_versao.json
scripts/gerar_icones.py     gera os ícones provisórios (só Pillow)
scripts/iniciar_financas.ps1  sobe os servidores e liga o Tailscale Serve (uso diário)
scripts/parar_financas.ps1    desliga o Serve e encerra só os processos do app
scripts/fazer_backup.py       backup do banco (a tarefa agendada roda este; --forcar = como o botão)
scripts/configurar_senha_backup.py  guarda a senha do backup no cofre do Windows (você roda; pede 2x, sem eco)
scripts/restaurar_backup.py   abre uma cópia numa pasta separada e confere (nunca escreve no banco real)
docs/RESTAURAR.md       passo a passo, para iniciante, de restauração e do teste a cada 3 meses
tests/                  unit / integration / e2e (pytest, ADR-024)
tests/telas/            testes de tela com Playwright e o demo (ADR-036); rodam só com -m telas
.github/workflows/tests.yml  CI a cada push: "testes" (pytest + cobertura, ADR-024) e "telas"
                        (Chromium + WebKit, ADR-036); a main só avança com os dois verdes
pyproject.toml          configuração do pytest e da cobertura
requirements.txt        dependências de produção (UTF-16, ver armadilhas)
requirements-dev.txt    + ferramentas de teste
DECISOES.md             todas as ADRs
BACKLOG.md              features adiadas de propósito
```

## Como rodar

```powershell
# Em cada terminal, a partir da raiz do projeto
.\venv\Scripts\Activate.ps1

# Backend (porta 5000)
python backend/main.py

# Frontend (porta 5500), em outro terminal. Sem cache: nunca serve um .js antigo
python scripts/servidor_frontend.py

# Backend de DEMONSTRAÇÃO, com dados fictícios (no lugar do backend normal)
# Pare o backend normal antes: aberto em localhost, o frontend chama a porta 5000 (api.js).
# O --porta N só serve para validação headless com uma cópia do frontend apontando para N.
# O backup do demo é SEMPRE isolado (cofre falso, pastas temporárias): nunca o real (ADR-036).
python scripts/demo_dashboard.py

# Testes (dependências de teste uma vez: pip install -r requirements-dev.txt)
python -m pytest -q          # backend (não roda os de tela)
python -m pytest -m telas    # testes de tela: no PC usam o Edge instalado, portas 8000 ou 5500 livres
```

Os testes E2E com a fatura real só rodam se a variável de ambiente `FATURA_PDF_PATH` estiver definida; sem ela, são pulados (é assim no CI).

## Uso diário (máquina de casa)

- Os servidores sobem no logon (Agendador de Tarefas) e pelos atalhos **Iniciar Finanças** e **Parar Finanças**. Pela linha de comando:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\iniciar_financas.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\parar_financas.ps1
```

- O **banco oficial** (`financas.db`) existe só na máquina de casa; nas outras, só o demo.
- Com o app ligado, `localhost:5500` usa o banco real. Para desenvolver ou testar, **pare o app antes** e suba o demo.
- Logs em `logs/` (fora do Git).

### Backup do banco (ADR-035)

- Tarefa agendada diária (só com o usuário logado, pelo cofre do Windows) roda `scripts\fazer_backup.py`; o botão "Fazer backup agora" (Configurações) chama `POST /backup/executar`. O backup **não depende** do "Iniciar Finanças" nem de janela aberta; só o botão precisa do app no ar.
- Os caminhos vêm das variáveis de **usuário** `FINANCAS_BACKUP_LOCAL` e `FINANCAS_BACKUP_DRIVE` (nunca no código). Depois de mudá-las, **Parar e Iniciar** o app (o servidor só lê o ambiente ao subir).
- A senha mora só no Gerenciador de Credenciais (`keyring`); quem a grava é o `scripts\configurar_senha_backup.py`, rodado pelo próprio usuário. **Nunca** em argumento, arquivo, variável, log ou saída de teste. A cópia da senha no papel é o que abre os zips fora deste PC.
- Estado em `logs/backup-status.json`, trava em `logs/backup.lock`, log em `logs/backup.log` (fora do Git, sem valores nem descrições).
- **Rodar `fazer_backup.py` ou o botão é rodar contra o banco real** (só leitura, pela API de backup do SQLite): pergunte antes.

## Como cada etapa funciona

O trabalho é dividido em etapas numeradas (ex.: 12.4). Cada etapa tem duas fases:

1. **Decisões**: tomadas fora daqui, numa conversa de planejamento. Chegam no briefing já decididas.
2. **Execução**: aqui, nesta ordem:
   1. Sincronizar com o GitHub (`git pull --ff-only`).
   2. **Ler o código e os dados reais antes de planejar** (nomes de campos, ADRs citadas, estado do banco em modo só leitura). Os nomes do briefing podem estar aproximados; os do código valem.
   3. **Mostrar o plano e esperar aprovação.** Não criar nem editar arquivos antes do OK.
   4. Implementar.
   5. Validar o que der por linha de comando (e no navegador headless, se disponível). Entregar um **roteiro curto de teste no navegador** para o Gabriel validar o resto.
   6. Com o OK do navegador, escrever o **rascunho da ADR** e mostrar para revisão.
   7. Com o OK da ADR, adicionar ao `DECISOES.md`.
   8. **Um commit único** numa branch temporária `etapa-X-Y-nome`, push, esperar o **CI verde**.
   9. Fast-forward da `main`, push, **conferir que o SHA local e o remoto são iguais**, apagar a branch local e remota.
   10. Reportar o SHA final.

Se, no meio do caminho, aparecer algo que mude uma decisão do briefing, **pare e pergunte**. Desvios bem justificados são bem-vindos, mas sempre declarados.

## Regras fixas

- **Etapa de frontend não mexe no backend.** Se precisar, pare e avise antes.
- **Nunca gravar no banco real (`financas.db`) para testar.** Use banco temporário (como nos testes) ou `scripts/demo_dashboard.py`. Antes de qualquer ação que grave dados reais, pergunte.
- **O repositório é público.** Nunca commitar PDFs de fatura, bancos `.db`, dados pessoais, caminhos com nome de usuário ou e-mails.
- **Versões fixas.** Dependências Python com `==`; bibliotecas do frontend copiadas em `frontend/vendor/` com versão exata no nome da pasta e origem/hash no `vendor/LEIAME.md` (ADR-026-v2).
- **Mudou arquivo do frontend → aumentar a versão do cache.** Se o arquivo está no `PRE_CACHE` do `frontend/sw.js` (HTML, CSS, JS, vendor, ícones, manifest), aumente `VERSAO_CACHE` (formato `AAAA.MM.DD-N`) e rode `python scripts/carimbar_casca.py`. Sem isso, quem já abriu o app continua com os arquivos velhos, e o teste `tests/unit/test_casca_pwa.py` falha no CI. Arquivo novo carregado pelo `index.html` também entra no `PRE_CACHE` (outro teste cobra).
- **Cobertura mínima de 80%** no backend (`fail_under`); a suíte inteira deve passar antes do commit.
- **ADRs são a fonte do "porquê".** Respeite as decisões registradas. Para mudar uma, crie `ADR-NNN-v2` com link para a anterior.
- **Testes mais abrangentes que o briefing** quando fizer sentido; decisões pequenas viram comentário no código, não ADR.
- **Desligue os servidores que você subir** antes de entregar o roteiro de teste.
- **Na máquina de casa, nunca rodar `python backend/main.py` com o Tailscale Serve ativo** (`tailscale serve status`): o modo debug, com o console que executa código, ficaria acessível pela rede Tailscale.

## Armadilhas conhecidas

- **Mensagem de commit em arquivo:** depois de gravar o arquivo da mensagem, **CONFERIR o conteúdo** antes do `git commit -F` (na 12.8a o commit leu a mensagem antiga).
- **`.ps1` com acentos:** o PowerShell 5.1 só lê direito com BOM (um teste cobra).
- **Windows + Flask:** o Flask sobe numa porta já ocupada sem acusar erro, e as requisições vão para o outro processo. Confira a porta antes (o `demo_dashboard.py` já faz isso).
- **PowerShell:** `if ($?)` depois de um pipe olha o resultado do pipe, não do comando. E `$LASTEXITCODE` depois de `| Select-Object -First N` vem `-1` mesmo com o comando bem-sucedido (o pipe é cortado). Em scripts de git, **valide o estado final** (ex.: comparar `git rev-parse main` com `origin/main`).
- **Cache do navegador com `python -m http.server`:** ele não manda `Cache-Control`, e o Chrome reaproveita `.js` antigos (na 12.5, `index.html` novo + `historico.js` velho = tela em branco). Use `scripts/servidor_frontend.py`, que responde com `no-store`. Se vir `X is not defined` do Alpine no console logo depois de uma mudança, suspeite de cache primeiro.
- **Service Worker no desenvolvimento:** com a casca no cache, o navegador pode continuar mostrando a versão antiga mesmo com o `no-store` do servidor. Durante o desenvolvimento, no DevTools → **Application → Service workers**, marque **"Update on reload"** (a cada F5 a versão nova assume) ou use **"Unregister"** para remover o Service Worker; **Application → Storage → "Clear site data"** limpa também os caches. A API (outra origem) nunca passa pelo Service Worker.
- **Mensagem de commit no PowerShell 5.1:** passar a mensagem com várias linhas direto (here-string em `git commit -F -`) falhou na 12.4. Grave a mensagem num arquivo **UTF-8 sem BOM** e use `git commit -F arquivo`. Atenção: `Out-File -Encoding utf8` e `Set-Content -Encoding utf8` do 5.1 gravam **com** BOM; use `[IO.File]::WriteAllText(caminho, texto, [Text.UTF8Encoding]::new($false))` ou crie o arquivo pelo editor.
- **Edge/Chrome headless no Windows:** não abre janela com menos de ~500 px de largura (larguras de celular ficam para o teste manual) e cada captura precisa do próprio perfil (`--user-data-dir`), senão o perfil fica travado pela execução anterior.
- **Testes do backup nunca tocam o mundo real:** o `conftest.py` troca, em TODOS os testes (autouse), o `keyring` por um cofre falso, `logs/` por uma pasta temporária e apaga `FINANCAS_BACKUP_*`. Não desfaça isso. O CI (Linux) não tem cofre.
- **`os.kill(pid, 0)` no Windows ENCERRA o processo.** Para saber se um processo existe use `backup.processo_existe` (API do Windows).
- **`requirements.txt` com marcadores de plataforma** (`pywin32-ctypes` só `win32`; `SecretStorage` e `jeepney` só `linux`): o CI é Linux e o PC é Windows. Fixe tudo com `==`.
- **`requirements.txt` é UTF-8 sem BOM, com CRLF** (desde a 12.10a, ADR-037; antes era UTF-16). Um teste cobra o formato e as versões fixas. Edite com um editor comum.
- **Prazos do `api.js` (ADR-037):** todas as chamadas têm prazo (`PRAZOS_MS`: leitura 10 s, gravação 15 s, importação 60 s), num bloco único no topo do arquivo; um teste trava os valores. Gravação que estoura vira `erro.incerto` (o PC pode ter salvado): a tela diz onde conferir (`api.mensagemDeErro(erro, onde)`) e oferece um botão. Nos testes de tela, reduza com `api.PRAZOS_MS.gravacao = 600` e retenha a requisição com a classe `Retida` de `test_polimento.py`.
- **"Salvando…" e esqueleto só depois de 300 ms:** use `espera.acompanhar(this, () => this.carregando, 'carregandoLento')` no `init()` da tela. O botão bloqueia na hora; só o texto espera.
- **Barra de Salvar acima do teclado (K2) foi REJEITADA** (ADR-037): o iOS só atualiza o `visualViewport` ao fim da animação do teclado e a barra pulava. O Salvar fica no fim do formulário; o teclado pode escondê-lo (dá para rolar). Alternativas guardadas na ADR: K1 (rolar sozinho até o Salvar ao focar) e K3 (Salvar perto do campo de valor).
- **Voltar do segundo plano:** o store sobe `retorno` depois de `segundosOcultoParaRecarregar` (5 s) oculto; Dashboard, Histórico e Tetos recarregam (Tetos preserva o digitado), o Registrar não.
- **Datas ISO no JavaScript:** `new Date("2026-11-03")` é UTC e mostra o dia anterior no fuso de Brasília. Use `formatar.dataCurta` ou monte com `new Date(ano, mes - 1, dia)`.
- **Alpine via CDN se inicializa sozinho.** Não chamar `Alpine.start()`; registrar store e telas no evento `alpine:init`, com o script do Alpine por último (ADR-026).
- **Competência da fatura = mês do VENCIMENTO** (ADR-009), não da compra. A fatura que vence em 10/10 tem compras de setembro e conta em outubro.
- **`gh` não está instalado no notebook do trabalho** (sem administrador; na máquina de casa ele será instalado). Para acompanhar o CI, use a API pública do GitHub (o repositório é público): estado dos trabalhos em `actions/runs?head_sha=<sha>` e, nas falhas, as **anotações** do trabalho (`check-runs/<id>/annotations`). O log completo exige login: se as anotações não bastarem, peça ao Gabriel para copiar o trecho do navegador. Sem login, a API aceita **60 consultas por hora**: consulte a cada poucos minutos, não a cada 30 s. Os testes de tela já transformam cada falha numa anotação `::error` no GitHub Actions (ADR-036).

## Convenções do frontend (ADRs 026 e 027)

- O frontend **exibe, não recalcula**: valores e ordenação vêm prontos do backend.
- Cores só pelas variáveis das camadas **tema** e **categorias** do `variables.css` (nunca as primitivas direto).
- **Modo escuro (ADR-038):** `js/tema.js` (síncrono no `<head>`, antes do CSS) põe `data-tema="claro|escuro"` e `data-preto="true"` no `<html>`; o CSS só redefine as variáveis da camada tema, em três blocos (`:root`, escuro, preto total), sem `@media` de tema (o Automático também é resolvido no `tema.js`). A escolha mora no `localStorage` de cada aparelho (`financas.aparencia`, `financas.escuroPretoTotal`), nunca no servidor. Cor nova: criar a variável nos três blocos e o par de contraste em `tests/unit/test_contraste_cores.py` (`python tests/unit/test_contraste_cores.py` imprime a tabela). Os testes de tela rodam sempre no claro (`color_scheme: light` no conftest); só `test_tema.py` troca de modo. Em `chega_a` passe uma **expressão**, não uma função (`!!(função)` é sempre verdadeiro).
- Formatação sempre por `window.formatar` (dinheiro, percentual arredondado para baixo, datas, mês).
- Chamadas à API sempre por `window.api`.
- Estados de tela distintos: primeira carga, atualização, erro (com "Tentar de novo") e vazio.
- Acessibilidade: `<button>` reais, `aria-label` em botões só com ícone, `aria-current` na tela ativa.

## Documentos

- `DECISOES.md`: ADRs (contexto, decisões, justificativa, trade-offs, "Reabrir se").
- `README.md`: visão geral, endpoints, CORS.
- `RETOMADA.md`: estado atual e pendências. **Fica fora do Git e é local de cada máquina**: atualize ao fim de cada etapa.
