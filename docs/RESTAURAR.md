# Restaurar o banco a partir de um backup

Passo a passo para quem não é de tecnologia. Serve para duas situações:

1. **Teste de restauração**, a cada 3 meses: provar que as cópias abrem e que a senha do papel funciona.
2. **Emergência**: o banco estragou ou o PC se perdeu e é preciso voltar a um backup.

> O backup só vale se a restauração funcionar. Faça o teste (parte 1) mesmo quando tudo estiver bem.

## O que você precisa

- A **senha do backup, anotada no papel**. Sem ela, as cópias não abrem (nem o Google, nem ninguém consegue abrir).
- O programa gratuito **7-Zip**, para abrir o zip trancado.
- Acesso ao Google Drive (pelo navegador) ou à pasta de backups do PC.

### Instalar o 7-Zip (uma vez)

1. Abra o navegador e procure por **7-Zip**. Entre no site oficial, **7-zip.org**.
2. Baixe o instalador "64-bit Windows x64" (arquivo `.exe`).
3. Abra o arquivo baixado e clique em **Install**.

## Onde ficam as cópias

- **No Google Drive:** em "Meu Drive", dentro da pasta de backups (por padrão, `financas-backups`).
- **No PC:** na pasta de backups configurada na variável `FINANCAS_BACKUP_LOCAL`.

Cada cópia é um arquivo `financas-AAAA-MM-DD-HHMMSS.zip`. A data e a hora estão no nome. Ficam as últimas 30 cópias diárias e uma por mês durante 12 meses.

## Parte 1: teste de restauração (a cada 3 meses)

1. **Baixe uma cópia pelo navegador, não pela pasta do PC.** Entre em drive.google.com, abra a pasta de backups, clique com o botão direito numa cópia (de preferência uma que tenha pelo menos uma semana) e escolha **Fazer download**. Assim você prova que o arquivo chegou de verdade ao Google.
2. Abra a pasta **Downloads**, clique com o botão direito no `.zip` e escolha **7-Zip → Extrair para "nome-da-pasta\"** (o nome da pasta é o do próprio zip). **Não use "Extrair aqui"**: o banco ficaria solto na pasta Downloads.
3. O 7-Zip pede a **senha**. Digite a **senha do papel** (não a do computador). Se abrir, o arquivo `financas.db` aparece **dentro da pasta nova**.
4. **Confira o conteúdo.** Na pasta do projeto, abra o PowerShell (Shift + botão direito numa área vazia da pasta → "Abrir janela do PowerShell aqui") e rode, trocando o caminho pelo do `.zip` baixado:

   ```powershell
   .\venv\Scripts\python.exe scripts\restaurar_backup.py "C:\caminho\do\arquivo.zip"
   ```

   Ele pede a senha (digite a do papel; nada aparece na tela enquanto você digita). Depois mostra:
   - `Integridade (PRAGMA integrity_check): ok`, que é o banco dizendo que está inteiro;
   - uma tabela com a quantidade de registros da cópia ao lado da do banco atual. É normal a cópia ter **menos** lançamentos se foi feita há dias. O que importa é que os números sejam parecidos e não sejam zero.

   Esse comando **só lê**: extrai para uma pasta nova ao lado do `.zip` e **não toca** no banco do app.
5. Se deu `ok` e os números fazem sentido, o teste passou. **No fim, limpe tudo:** apague o `.zip` baixado, **todas** as pastas extraídas (a do 7-Zip **e** a `restaurado-...` que o script criou) e **esvazie a Lixeira**. Esses arquivos contêm seus dados sem proteção: não deixe nenhum espalhado.
6. **Marque a data do próximo teste** (daqui a 3 meses).

**Se não abrir** ("senha errada ou cópia corrompida"): tente outra cópia mais recente. Se nenhuma abrir, **não espere**: peça ajuda (a senha do papel pode estar errada ou diferente da do cofre).

## Parte 2: emergência, trocar o banco do app por uma cópia

Só faça isto se o banco atual estiver estragado ou perdido. **Guarde sempre o banco atual antes de trocar.**

1. Faça a **Parte 1** (passos 1 a 4) para ter o `financas.db` restaurado numa pasta e confirmar que ele está bom.
2. Dê dois cliques em **Parar Finanças** na área de trabalho.
3. Abra a pasta do projeto e entre em `backend\app\db`.
4. **Renomeie** o `financas.db` que está lá para `financas-ANTES-AAAA-MM-DD.db` (não apague).
5. **Copie** o `financas.db` restaurado para dentro de `backend\app\db`.
6. Dê dois cliques em **Iniciar Finanças** e espere o "PRONTO".
7. Abra o app no celular e confira o Dashboard e os últimos lançamentos.
8. Se algo estiver errado: **Parar Finanças**, apague o `financas.db` restaurado, volte o nome do `financas-ANTES-...db` para `financas.db` e **Iniciar Finanças** de novo.

Os gastos feitos **depois** da data da cópia não estão nela e precisam ser lançados de novo (os de fatura voltam importando a fatura outra vez).

## Se o PC se perdeu

1. Em outro computador, instale o 7-Zip (acima) e baixe a cópia mais recente do Google Drive.
2. Abra com a senha do papel e confira o `financas.db`.
3. Para voltar a usar o app, será preciso reinstalar o projeto no computador novo (veja o `README.md` e o `CLAUDE.md`), copiar o `financas.db` para `backend\app\db` e configurar de novo a senha do backup (`scripts\configurar_senha_backup.py`).

## Cuidados

- **Nunca** guarde a senha do backup no mesmo lugar das cópias (nem no Google Drive).
- Depois de qualquer teste ou restauração, **apague o zip baixado e as pastas extraídas e esvazie a Lixeira**.
- O nome do arquivo dentro do zip (`financas.db`) e o tamanho aparecem mesmo sem a senha. O conteúdo não.
- Trocar a senha do backup **não muda** as cópias antigas: elas continuam pedindo a senha de quando foram feitas. Guarde as senhas antigas no papel enquanto houver cópias dessa época.
