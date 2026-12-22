// Cliente da API Flask (ADR-026): fetch nativo, URL e tratamento de erro num lugar só.
//
// Script comum (não módulo ES): sem build, é o jeito de `api` ficar global —
// inclusive no console do navegador (await api.categorias()).
(function () {
  // A base sai do endereço em que a página foi aberta (12.8b):
  // - no próprio PC (localhost/127.0.0.1): a API direto na porta 5000;
  // - em qualquer outro endereço (Tailscale Serve): "/api", na mesma origem.
  const NO_PROPRIO_PC = ['localhost', '127.0.0.1'].includes(window.location.hostname);
  const BASE_URL = NO_PROPRIO_PC ? 'http://127.0.0.1:5000' : '/api';

  // Prazos (12.10a, ADR-037): quanto tempo cada tipo de chamada espera antes de
  // desistir. É o ÚNICO lugar para ajustar com o uso (valores em milissegundos).
  // Sem prazo, o app esperaria o limite do iOS para perceber que o PC caiu.
  const PRAZOS_MS = {
    leitura: 10000,    // consultas (GET)
    gravacao: 15000,   // criar, alterar, apagar
    importacao: 60000, // enviar e ler o PDF da fatura
  };

  // Onde o usuário confere se uma gravação sem resposta chegou a acontecer
  const ONDE_CONFERIR = {
    lancamento: 'Confira no Histórico antes de tentar de novo.',
    tetos: 'Recarregue os tetos antes de tentar de novo.',
    subcategoria: 'Recarregue as categorias antes de tentar de novo.',
    backup: 'Recarregue o estado do backup antes de tentar de novo.',
  };

  // Prazo esgotado. `incerto` = era uma GRAVAÇÃO: o PC pode ter salvado e a resposta
  // não voltou (ADR-037). Numa leitura não há dúvida: nada mudou.
  class ErroDePrazo extends Error {
    constructor(incerto) {
      super(incerto ? 'Não deu para confirmar se salvou.' : 'O PC não respondeu a tempo.');
      this.name = 'ErroDePrazo';
      this.prazoEsgotado = true;
      this.incerto = incerto;
    }
  }

  // tipo: 'leitura' | 'gravacao' | 'importacao'; grava: a chamada altera dados?
  async function requisitar(metodo, caminho, corpo, { tipo, grava }) {
    const opcoes = { method: metodo, headers: {} };
    if (corpo instanceof FormData) {
      // Upload: o navegador monta o Content-Type com o boundary do multipart
      opcoes.body = corpo;
    } else if (corpo !== undefined) {
      opcoes.headers['Content-Type'] = 'application/json';
      opcoes.body = JSON.stringify(corpo);
    }

    // O prazo cobre o pedido E a leitura do corpo da resposta. Lido a cada chamada
    // (e não uma vez só), para os testes poderem reduzi-lo.
    const controle = new AbortController();
    opcoes.signal = controle.signal;
    let estourou = false;
    const relogio = setTimeout(() => {
      estourou = true;
      controle.abort();
    }, api.PRAZOS_MS[tipo]);

    try {
      const resposta = await fetch(BASE_URL + caminho, opcoes);
      if (resposta.status === 204) {
        return null; // DELETE bem-sucedido: sem corpo
      }
      const dados = await resposta.json().catch(() => null);
      if (estourou) throw new DOMException('prazo', 'AbortError'); // corpo cortado no meio
      if (!resposta.ok) {
        // O backend devolve {"erro": "..."}; a mensagem real vai junto do status
        const erro = new Error(`${resposta.status}: ${dados?.erro ?? resposta.statusText}`);
        erro.status = resposta.status;
        erro.dados = dados;
        throw erro;
      }
      return dados;
    } catch (erro) {
      if (estourou) throw new ErroDePrazo(grava);
      throw erro;
    } finally {
      clearTimeout(relogio);
    }
  }

  const get = (caminho) => requisitar('GET', caminho, undefined, { tipo: 'leitura', grava: false });
  const post = (caminho, dados) => requisitar('POST', caminho, dados, { tipo: 'gravacao', grava: true });
  const put = (caminho, dados) => requisitar('PUT', caminho, dados, { tipo: 'gravacao', grava: true });
  // "delete" é palavra reservada
  const del = (caminho) => requisitar('DELETE', caminho, undefined, { tipo: 'gravacao', grava: true });

  // Query string sem os parâmetros vazios (null, undefined, '')
  function consulta(parametros) {
    const busca = new URLSearchParams();
    for (const [chave, valor] of Object.entries(parametros)) {
      if (valor !== null && valor !== undefined && valor !== '') {
        busca.append(chave, String(valor));
      }
    }
    return busca.toString();
  }

  const api = {
    // Os testes reduzem estes prazos (api.PRAZOS_MS.gravacao = 800) para não esperar 15 s
    PRAZOS_MS,

    // Texto para mostrar na tela: fetch lança TypeError quando não alcança
    // o servidor (backend desligado, CORS); os demais trazem "status: erro".
    // `onde` só importa para gravação sem resposta (prazo esgotado): diz onde conferir.
    mensagemDeErro: (erro, onde = 'lancamento') => {
      if (erro.prazoEsgotado) {
        return erro.incerto ? `${erro.message} ${ONDE_CONFERIR[onde]}` : erro.message;
      }
      return erro instanceof TypeError
        ? 'Não foi possível conectar à API. Tente de novo.'
        : erro.message;
    },
    // Gravação que estourou o prazo: pode ter sido salva (a tela oferece conferir)
    erroIncerto: (erro) => Boolean(erro?.incerto),
    // "Não salvou: <motivo>" para falhas comuns; a frase de prazo já é completa e fica sem prefixo
    mensagemDaFalha: (erro, prefixo, onde = 'lancamento') => (erro.prazoEsgotado
      ? api.mensagemDeErro(erro, onde)
      : `${prefixo}: ${api.mensagemDeErro(erro, onde)}`),

    // Dashboard (ADRs 021-023)
    dashboard: (mes, ano) => get(`/dashboard?${consulta({ mes, ano })}`),

    // Categorias (ADRs 011-012)
    categorias: () => get('/categorias/macro'),
    criarSubcategoria: (nome, categoriaMacroId) =>
      post('/subcategorias', { nome, categoria_macro_id: categoriaMacroId }),
    renomearSubcategoria: (id, nome) => put(`/subcategorias/${id}`, { nome }),
    apagarSubcategoria: (id) => del(`/subcategorias/${id}`),

    // Tetos (ADRs 013-014)
    tetos: (mes, ano) => get(`/tetos?${consulta({ mes, ano })}`),
    definirTeto: (categoriaMacroId, mes, ano, valor) =>
      put('/tetos', { categoria_macro_id: categoriaMacroId, mes, ano, valor }),
    apagarTeto: (categoriaMacroId, mes, ano) =>
      del(`/tetos?${consulta({ categoria_macro_id: categoriaMacroId, mes, ano })}`),

    // Lançamentos (ADRs 015-020)
    // filtros: { categoria_macro_id, origem: 'manual' | 'fatura', sem_categoria: true }
    lancamentos: (mes, ano, filtros = {}) =>
      get(`/lancamentos?${consulta({
        mes,
        ano,
        categoria_macro_id: filtros.categoria_macro_id,
        origem: filtros.origem,
        sem_categoria: filtros.sem_categoria ? 'true' : null,
      })}`),
    criarLancamento: (dados) => post('/lancamentos', dados),
    atualizarLancamento: (id, dados) => put(`/lancamentos/${id}`, dados),
    apagarLancamento: (id) => del(`/lancamentos/${id}`),
    // subcategoriaId null = descategorizar (ADR-019)
    categorizar: (id, subcategoriaId) =>
      post(`/lancamentos/${id}/categorizar`, { subcategoria_id: subcategoriaId }),

    // Backup do banco (ADR-035): o botão dispara (202) e a tela acompanha pelo status
    backupStatus: () => get('/backup/status'),
    executarBackup: () => post('/backup/executar'),

    // Importação da fatura (ADRs 009, 010 e 031): multipart; mes/ano opcionais
    // (prioridade sobre o PDF); simular=true é a prévia, que não grava nada
    importarFatura: (arquivo, { mes, ano, simular = false } = {}) => {
      const formulario = new FormData();
      formulario.append('arquivo', arquivo);
      if (mes && ano) {
        formulario.append('mes', String(mes));
        formulario.append('ano', String(ano));
      }
      formulario.append('simular', simular ? 'true' : 'false');
      // A prévia não grava: prazo estourado nela não deixa dúvida (nada mudou)
      return requisitar('POST', '/fatura/importar', formulario, { tipo: 'importacao', grava: !simular });
    },
  };
  window.api = api;
})();
