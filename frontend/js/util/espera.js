// Espera longa (12.10a, ADR-037): esqueleto de carregamento e "Salvando…" só
// aparecem se a espera passar de ~300 ms. Antes disso a tela não pisca nada.
// Script comum: expõe window.espera.
(function () {
  const ATRASO_MS = 300;

  // Dentro do init() de um componente Alpine: `lento` (nome da propriedade) vira true
  // quando `ocupado` (função que devolve o estado real) ficar true por mais de ATRASO_MS,
  // e volta a false assim que `ocupado` acabar. O estado real (botão bloqueado,
  // aria-busy) continua valendo na hora; só o texto/visual espera.
  function acompanhar(componente, ocupado, lento) {
    let relogio = null;
    componente[lento] = false;
    componente.$watch(ocupado, (valor) => {
      clearTimeout(relogio);
      if (valor) {
        relogio = setTimeout(() => { componente[lento] = true; }, window.espera.ATRASO_MS);
      } else {
        componente[lento] = false;
      }
    });
    // Já ocupado quando o acompanhamento começou (ex.: carga iniciada no init)
    if (ocupado()) {
      relogio = setTimeout(() => { componente[lento] = true; }, window.espera.ATRASO_MS);
    }
  }

  window.espera = { ATRASO_MS, acompanhar };
})();
