// Tela Configurações (ADR-029-v2, ADR-033 e ADR-035): hub da engrenagem.
// Tetos por categoria, backup do banco, versão do app e "Atualizar".
// O estado do backup vem pronto da API (GET /backup/status): a tela só exibe (ADR-027).
const ESPERA_BACKUP_MS = 1500; // intervalo entre uma consulta e outra enquanto o backup roda
const LIMITE_BACKUP_MS = 60000; // desiste de acompanhar depois disto

document.addEventListener('alpine:init', () => {
  Alpine.data('configuracoes', () => ({
    backup: null, // último GET /backup/status
    fazendoBackup: false,
    resultadoBackup: '',
    resultadoBackupErro: false,
    falhaLeituraBackup: false,

    init() {
      // Consulta ao abrir a tela (e não na carga do app, que abre no Dashboard)
      this.$watch(() => this.$store.app.telaAtiva, (tela) => {
        if (tela === 'configuracoes') this.carregarBackup();
      });
    },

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

    // ---------- Backup ----------
    // "Último backup" é a última VERIFICAÇÃO que deu certo; "Última cópia nova" é a última
    // vez que o banco tinha mudado e um arquivo novo foi gerado.
    get linhaBackup() {
      if (!this.backup) return '';
      if (!this.backup.ultima_verificacao) return 'Nenhum backup feito ainda';
      const sufixo = this.backup.sem_mudancas ? ' (sem mudanças)' : '';
      return `Último backup: ${formatar.quando(this.backup.ultima_verificacao)}${sufixo}`;
    },
    get linhaCopia() {
      if (!this.backup?.ultima_copia) return '';
      return `Última cópia nova: ${formatar.quando(this.backup.ultima_copia)}`;
    },

    async carregarBackup() {
      try {
        this.backup = await api.backupStatus();
        this.falhaLeituraBackup = false;
      } catch {
        this.falhaLeituraBackup = true;
        return;
      }
      // Tela aberta com um backup rodando (tarefa agendada ou outro aparelho): só acompanha
      if (this.backup.estado === 'em_andamento' && !this.fazendoBackup) {
        this.fazendoBackup = true;
        this.resultadoBackup = '';
        try {
          await this.acompanharBackup();
        } catch (erro) {
          this.mostrarResultadoBackup(api.mensagemDeErro(erro), true);
        } finally {
          this.fazendoBackup = false;
        }
      }
    },

    async fazerBackup() {
      if (this.fazendoBackup) return;
      this.fazendoBackup = true;
      this.resultadoBackup = '';
      try {
        try {
          await api.executarBackup();
        } catch (erro) {
          // 409: já há um backup rodando; basta acompanhar o que está em andamento
          if (erro.status !== 409) throw erro;
        }
        await this.acompanharBackup();
      } catch (erro) {
        this.mostrarResultadoBackup(erro.dados?.erro ?? api.mensagemDeErro(erro), true);
      } finally {
        this.fazendoBackup = false;
      }
    },

    // Consulta o status a cada ~1,5 s até o backup terminar; desiste em ~60 s
    async acompanharBackup() {
      const inicio = Date.now();
      while (Date.now() - inicio < LIMITE_BACKUP_MS) {
        await new Promise((resolver) => setTimeout(resolver, ESPERA_BACKUP_MS));
        this.backup = await api.backupStatus();
        if (this.backup.estado !== 'em_andamento') {
          const falhou = ['falhou', 'so_local'].includes(this.backup.situacao);
          this.mostrarResultadoBackup(falhou ? this.backup.mensagem : 'Backup feito', falhou);
          return;
        }
      }
      this.mostrarResultadoBackup('O backup não respondeu; veja de novo em instantes.', true);
    },

    mostrarResultadoBackup(texto, erro) {
      this.resultadoBackup = texto;
      this.resultadoBackupErro = erro;
    },
  }));
});
