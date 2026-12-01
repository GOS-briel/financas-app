// Tela Configurações (ADR-029-v2 e ADR-033): hub da engrenagem.
// Tetos por categoria, versão do app e "Atualizar". Só exibe o estado do store.
document.addEventListener('alpine:init', () => {
  Alpine.data('configuracoes', () => ({
    get versao() {
      const pwa = this.$store.app.pwa;
      if (pwa.versao) return pwa.versao;
      return pwa.suportado ? '…' : 'indisponível neste navegador';
    },
    get temVersaoNova() {
      return Boolean(this.$store.app.pwa.versaoNova);
    },
    // Recarregar fecha a lista da importação (ela só existe em memória, ADR-032)
    get avisoImportacao() {
      return this.$store.app.importacaoEmAndamento !== null;
    },
    abrirTetos() {
      this.$store.app.mostrarTela('tetos');
    },
    atualizar() {
      this.$store.app.atualizarApp();
    },
  }));
});
