// Formatação pt-BR compartilhada pelas telas (ADR-027), com Intl nativo.
// Script comum: expõe window.formatar (mesmo padrão do api.js).
(function () {
  const MOEDA = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
  const NOME_DO_MES = new Intl.DateTimeFormat('pt-BR', { month: 'long' });

  window.formatar = {
    // 1240.5 -> "R$ 1.240,50" (o Intl usa espaço inquebrável depois do R$)
    dinheiro: (valor) => MOEDA.format(valor ?? 0),

    // Inteiro arredondado PARA BAIXO: 99,6% não aparece como "100%"
    // enquanto o teto ainda não foi atingido
    percentual: (valor) => `${Math.floor(valor ?? 0)}%`,

    // "2026-11-03" -> "03/11" fatiando o texto. new Date("2026-11-03") seria
    // interpretado como UTC e, no fuso de Brasília, viraria 02/11.
    dataCurta: (dataIso) => {
      const [, mes, dia] = dataIso.split('-');
      return `${dia}/${mes}`;
    },

    // Date -> "2026-11-03" no fuso LOCAL. toISOString() converteria para UTC
    // e, depois das 21h em Brasília, devolveria o dia seguinte.
    dataIso: (data) => [
      data.getFullYear(),
      String(data.getMonth() + 1).padStart(2, '0'),
      String(data.getDate()).padStart(2, '0'),
    ].join('-'),

    // "2026-12-17T09:12:00-03:00" -> "hoje, 09:12" | "ontem, 21:03" | "15/12, 21:03" (fuso local)
    quando: (iso, agora = new Date()) => {
      const data = new Date(iso);
      const hora = data.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
      const ontem = new Date(agora.getFullYear(), agora.getMonth(), agora.getDate() - 1);
      const dia = window.formatar.dataIso(data);
      if (dia === window.formatar.dataIso(agora)) return `hoje, ${hora}`;
      if (dia === window.formatar.dataIso(ontem)) return `ontem, ${hora}`;
      return `${window.formatar.dataCurta(dia)}, ${hora}`;
    },

    // (11, 2026) -> "Novembro 2026". new Date(ano, mes - 1, 1) usa o fuso local.
    mes: (mes, ano) => {
      const nome = NOME_DO_MES.format(new Date(ano, mes - 1, 1));
      return `${nome.charAt(0).toUpperCase()}${nome.slice(1)} ${ano}`;
    },
  };
})();
