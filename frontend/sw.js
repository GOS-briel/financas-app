// Service Worker da casca do app (ADR-033).
//
// - Guarda SÓ os arquivos do app (PRE_CACHE): cache primeiro, rede se faltar.
// - NUNCA intercepta a API (no PC, outra origem: 127.0.0.1:5000; fora dele, /api
//   na mesma origem, que não está no PRE_CACHE) nem nada fora do PRE_CACHE:
//   essas requisições não passam pelo respondWith e vão direto à rede.
//   Sem rede, cada tela mostra o estado de erro que já existe ("Tentar de novo").
// - Versão nova fica ESPERANDO (sem skipWaiting automático) até o usuário tocar
//   em "Atualizar" (mensagem ATIVAR) ou fechar o app por completo.
//
// >>> MUDOU ALGUM ARQUIVO DO PRE_CACHE? Aumente VERSAO_CACHE e rode
// >>> python scripts/carimbar_casca.py. O teste do carimbo no CI cobra isso.

// Carimbo: AAAA.MM.DD-N (data da mudança e um contador no dia). É o número que
// aparece em Configurações; este arquivo é a única fonte dele.
const VERSAO_CACHE = '2026.12.23-1';

const PREFIXO_CACHE = 'financas-casca-';
const NOME_CACHE = PREFIXO_CACHE + VERSAO_CACHE;

// Caminhos relativos ao escopo (a pasta frontend/). Um por linha, entre aspas
// simples: o scripts/carimbar_casca.py e os testes leem esta lista daqui.
// Um arquivo que não existe derruba a instalação inteira (cache.addAll), e o
// pytest confere que todos existem.
const PRE_CACHE = [
  './',
  'manifest.json',
  'favicon.ico',
  'css/reset.css',
  'css/variables.css',
  'css/style.css',
  'js/tema.js',
  'js/api.js',
  'js/util/formatadores.js',
  'js/util/mascara.js',
  'js/util/espera.js',
  'js/util/seletor-categoria.js',
  'js/telas/dashboard.js',
  'js/telas/registrar.js',
  'js/telas/tetos.js',
  'js/telas/historico.js',
  'js/telas/importar.js',
  'js/telas/configuracoes.js',
  'js/app.js',
  'js/pwa.js',
  'vendor/alpinejs-3.17.5/cdn.min.js',
  'vendor/tabler-icons-3.51.0/tabler-icons.min.css',
  'vendor/tabler-icons-3.51.0/fonts/tabler-icons.woff2',
  'icons/icone-192.png',
  'icons/icone-512.png',
  'icons/icone-512-maskable.png',
  'icons/apple-touch-icon-180.png',
];

const URL_INDICE = new URL('./', self.registration.scope).href;
const URL_INDEX_HTML = new URL('index.html', self.registration.scope).href;
const URLS_PRE_CACHE = new Set(PRE_CACHE.map((caminho) => new URL(caminho, self.registration.scope).href));

self.addEventListener('install', (evento) => {
  // cache: 'reload' busca sempre do servidor, nunca do cache HTTP do navegador
  evento.waitUntil(
    caches.open(NOME_CACHE).then((cache) =>
      cache.addAll(PRE_CACHE.map((caminho) => new Request(caminho, { cache: 'reload' })))),
  );
  // Sem self.skipWaiting(): a versão nova espera o "Atualizar" (ADR-033 C2)
});

self.addEventListener('activate', (evento) => {
  evento.waitUntil((async () => {
    // Apaga só as casas antigas deste app (o prefixo protege outros caches)
    const nomes = await caches.keys();
    await Promise.all(nomes
      .filter((nome) => nome.startsWith(PREFIXO_CACHE) && nome !== NOME_CACHE)
      .map((nome) => caches.delete(nome)));
    // Assume a página já aberta: na 1ª instalação, ela passa a ter casca offline
    // sem precisar recarregar; numa atualização, dispara o controllerchange
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (evento) => {
  const pedido = evento.request;
  if (pedido.method !== 'GET') return;
  const url = new URL(pedido.url);
  // API e qualquer outra origem: não intercepta (vai direto à rede)
  if (url.origin !== self.location.origin) return;

  const chave = url.origin + url.pathname; // ignora ?query
  if (pedido.mode === 'navigate') {
    // Só a casca: a raiz e o index.html (guardado como a raiz). Outras páginas
    // da mesma origem seguem normais.
    if (chave === URL_INDICE || chave === URL_INDEX_HTML) {
      evento.respondWith(doCacheOuDaRede(URL_INDICE));
    }
    return;
  }
  if (URLS_PRE_CACHE.has(chave)) evento.respondWith(doCacheOuDaRede(chave));
});

async function doCacheOuDaRede(chave) {
  const guardado = await caches.match(chave, { cacheName: NOME_CACHE });
  return guardado ?? fetch(chave);
}

self.addEventListener('message', (evento) => {
  const tipo = evento.data?.tipo;
  if (tipo === 'VERSAO') {
    // A página pergunta a versão (deste worker, ativo ou em espera)
    evento.ports[0]?.postMessage({ versao: VERSAO_CACHE });
  } else if (tipo === 'ATIVAR') {
    // "Atualizar": a versão em espera assume já
    self.skipWaiting();
  }
});
