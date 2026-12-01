// Registro do Service Worker e aviso de versão nova (ADR-033 C2).
//
// O estado fica no store (app.pwa); quem decide QUANDO o aviso aparece é o
// store (mostrarAvisoVersao: espera registro/importação em andamento).
// Expõe window.pwa.ativarVersaoNova(), usado pelo aviso e por Configurações.
(function () {
  let registro = null;
  let recarregarAoTrocar = false; // só recarrega se o usuário pediu "Atualizar"

  // Pergunta a versão a um worker (ativo ou em espera); null se não responder
  function perguntarVersao(worker) {
    return new Promise((resolver) => {
      if (!worker) {
        resolver(null);
        return;
      }
      const canal = new MessageChannel();
      const limite = setTimeout(() => resolver(null), 3000);
      canal.port1.onmessage = (evento) => {
        clearTimeout(limite);
        resolver(evento.data?.versao ?? null);
      };
      worker.postMessage({ tipo: 'VERSAO' }, [canal.port2]);
    });
  }

  document.addEventListener('alpine:init', () => {
    const store = Alpine.store('app');
    if (!('serviceWorker' in navigator)) return; // sem suporte: o app funciona igual, só sem casca offline

    async function marcarVersaoNova(worker) {
      // Só é "nova" se já existe uma versão controlando a página (não na 1ª instalação)
      if (!navigator.serviceWorker.controller) return;
      store.pwa.versaoNova = (await perguntarVersao(worker)) ?? 'nova';
    }

    function vigiar(worker) {
      if (!worker) return;
      worker.addEventListener('statechange', () => {
        if (worker.state === 'installed') marcarVersaoNova(worker);
      });
    }

    navigator.serviceWorker.addEventListener('controllerchange', async () => {
      if (recarregarAoTrocar) {
        window.location.reload();
        return;
      }
      // 1ª instalação (clients.claim): agora há versão para mostrar
      store.pwa.versao = await perguntarVersao(navigator.serviceWorker.controller);
    });

    navigator.serviceWorker.register('sw.js').then(async (reg) => {
      registro = reg;
      store.pwa.suportado = true;
      store.pwa.versao = await perguntarVersao(navigator.serviceWorker.controller);
      if (reg.waiting) marcarVersaoNova(reg.waiting);
      vigiar(reg.installing);
      reg.addEventListener('updatefound', () => vigiar(reg.installing));
      // Procura versão nova também quando o app volta a ficar visível
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') reg.update().catch(() => {});
      });
    }).catch((erro) => {
      console.error('[financas] Service Worker não registrou', erro);
    });
  });

  window.pwa = {
    // "Atualizar": a versão em espera assume; o controllerchange recarrega a página
    ativarVersaoNova() {
      if (!registro?.waiting) {
        window.location.reload();
        return;
      }
      recarregarAoTrocar = true;
      registro.waiting.postMessage({ tipo: 'ATIVAR' });
    },
  };
})();
