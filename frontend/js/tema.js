// Tema claro/escuro (12.10b, ADR-038).
//
// Carregado de forma SÍNCRONA no <head>, antes do CSS: o atributo no <html> já existe
// quando a tela é desenhada (sem piscar o tema errado). O CSS não tem @media de tema;
// o Automático (prefers-color-scheme) também é resolvido aqui.
//
//   <html data-tema="claro|escuro" [data-preto="true"]>
//
// A escolha fica só neste aparelho (localStorage, E1). Se o localStorage falhar
// (modo privado, bloqueado), vale o Automático e a escolha dura até fechar o app.
(function () {
  'use strict';

  var CHAVE_MODO = 'financas.aparencia';       // auto | claro | escuro
  var CHAVE_PRETO = 'financas.escuroPretoTotal'; // '1' quando ligado
  var MODOS = ['auto', 'claro', 'escuro'];

  // Cor da barra do sistema (meta theme-color) por modo efetivo. Hoje a barra é preta
  // nos três (decisão de 25/11); a tabela existe para trocar um modo sem mexer no resto.
  var COR_DA_BARRA = { claro: '#000000', escuro: '#000000', preto: '#000000' };

  var raiz = document.documentElement;
  var consulta = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

  function ler(chave) {
    try { return window.localStorage.getItem(chave); } catch (erro) { return null; }
  }
  function gravar(chave, valor) {
    try { window.localStorage.setItem(chave, valor); return true; } catch (erro) { return false; }
  }

  var estado = {
    modo: MODOS.indexOf(ler(CHAVE_MODO)) >= 0 ? ler(CHAVE_MODO) : 'auto',
    preto: ler(CHAVE_PRETO) === '1',
  };

  function escuroAgora() {
    return estado.modo === 'escuro' || (estado.modo === 'auto' && Boolean(consulta && consulta.matches));
  }

  function atualizarCorDaBarra(efetivo) {
    var metas = document.querySelectorAll('meta[name="theme-color"]');
    for (var i = 0; i < metas.length; i++) {
      var meta = metas[i];
      if (meta.getAttribute('data-media') === null) {
        meta.setAttribute('data-media', meta.getAttribute('media') || '');
      }
      if (estado.modo === 'auto') {
        // Automático: cada tag volta ao seu "media" (claro/escuro do sistema)
        var original = meta.getAttribute('data-media');
        if (original) meta.setAttribute('media', original); else meta.removeAttribute('media');
        meta.setAttribute('content', COR_DA_BARRA[meta.getAttribute('data-modo') === 'escuro' ? (estado.preto ? 'preto' : 'escuro') : 'claro']);
      } else {
        // Escolha manual: as duas tags valem sempre e levam a cor do modo escolhido
        meta.removeAttribute('media');
        meta.setAttribute('content', COR_DA_BARRA[efetivo]);
      }
    }
  }

  function aplicar() {
    var escuro = escuroAgora();
    var efetivo = escuro ? (estado.preto ? 'preto' : 'escuro') : 'claro';
    raiz.setAttribute('data-tema', escuro ? 'escuro' : 'claro');
    if (escuro && estado.preto) raiz.setAttribute('data-preto', 'true');
    else raiz.removeAttribute('data-preto');
    if (document.head) atualizarCorDaBarra(efetivo);
    return efetivo;
  }

  // Automático: acompanha a troca do sistema com o app aberto
  if (consulta) {
    var aoMudar = function () { if (estado.modo === 'auto') aplicar(); };
    if (consulta.addEventListener) consulta.addEventListener('change', aoMudar);
    else if (consulta.addListener) consulta.addListener(aoMudar);
  }

  window.tema = {
    MODOS: MODOS,
    // Cópia da escolha atual (a tela de Configurações lê daqui)
    obter: function () { return { modo: estado.modo, preto: estado.preto }; },
    definirModo: function (modo) {
      if (MODOS.indexOf(modo) < 0) return;
      estado.modo = modo;
      gravar(CHAVE_MODO, modo);
      aplicar();
    },
    definirPreto: function (ligado) {
      estado.preto = Boolean(ligado);
      gravar(CHAVE_PRETO, estado.preto ? '1' : '0');
      aplicar();
    },
    aplicar: aplicar,
  };

  aplicar();
  // As tags theme-color vêm DEPOIS deste script: ajusta de novo quando o <head> estiver pronto
  document.addEventListener('DOMContentLoaded', aplicar);
})();
