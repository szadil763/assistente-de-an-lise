# Colocar o Assistente de Sessão num servidor

Depois disso, a analista só abre um link no navegador (PC ou celular) e entra com a senha.
Não há instalador nem atualização no computador dela.

## O que você precisa
- Uma conta num provedor de servidores (VPS). Qualquer um serve; escolha **Ubuntu 24.04**, com
  **4 GB de memória ou mais** e **2 CPUs ou mais** (aprox. US$ 10 a 25 por mês). Confira o preço atual.
- Opcional: um domínio. Sem domínio, use o endereço `IP.sslip.io` (exemplo abaixo).

## Passo a passo
1. Crie o servidor e anote o **IP** dele. Entre nele por SSH (o provedor mostra como).
2. Instale o Docker (uma vez):
   ```bash
   curl -fsSL https://get.docker.com | sh
   ```
3. Baixe o app:
   ```bash
   git clone https://github.com/szadil763/assistente-de-an-lise.git
   cd assistente-de-an-lise
   cp .env.exemplo .env
   nano .env
   ```
   Preencha `DOMINIO` e `ASSISTENTE_SENHA`. Sem domínio: se o IP for `203.0.113.10`, use `203-0-113-10.sslip.io`.
4. Ligue:
   ```bash
   docker compose up -d --build
   ```
   A primeira vez demora alguns minutos (baixa o modelo de transcrição).
5. Abra `https://SEU-DOMINIO` no navegador e entre com a senha.

As portas 80 e 443 precisam estar liberadas no firewall do provedor.

## Dia a dia
- **Atualizar o app** (quem faz é você, no servidor):
  ```bash
  cd assistente-de-an-lise && git pull && docker compose up -d --build
  ```
- **Trocar a senha:**
  ```bash
  docker compose exec app python -m core.servidor trocar-senha
  ```
- **Ver se está funcionando:** `docker compose ps` e `docker compose logs -f app`.
- **Backup:** os dados ficam no volume `dados` (pacientes, obras). Faça cópia dele com regularidade.

## Privacidade
- O acesso é só por HTTPS e com senha; o app não fica exposto sem o Caddy na frente.
- O **áudio é apagado** assim que a transcrição termina. O texto transcrito some sozinho após
  `RETENCAO_DIAS` (7 por padrão).
- Atualize o termo de consentimento do paciente para dizer que há processamento em servidor.
- Nunca coloque o arquivo `.env` no GitHub (ele já está no `.gitignore`).

## A IA que escreve os rascunhos (API do Claude)
1. Crie uma conta em console.anthropic.com e uma **chave de API** (use a mesma conta para seus outros projetos).
   Defina um limite de gastos mensal na conta, para não ter surpresa.
2. No servidor, abra o `.env` e preencha `ANTHROPIC_API_KEY=` com a chave. Depois: `docker compose up -d`.
3. Pronto: a aba 6 passa a gerar os documentos. O modelo padrão é o `claude-sonnet-5-5`; para trocar,
   preencha `ASSISTENTE_MODELO_NUVEM` no `.env`.

Regras de segurança (conferidas no código, com testes):
- Só o texto **anonimizado** vai para a API. O botão "Gerar rascunhos" fica desligado até a anonimização ser aplicada.
- As **notas** e a finalidade do laudo também passam pela anonimização antes de sair.
- Antes de cada envio o app confere o texto inteiro: se ainda houver qualquer nome informado, CPF, telefone
  ou e-mail, **nada é enviado** e a analista vê o aviso.
- A chave fica só no servidor (arquivo `.env`, que não vai para o GitHub). Se ela vazar, revogue no console e crie outra.
- Confira nas condições da API a retenção e o uso dos dados, e registre isso no termo de consentimento.

## O que ainda não está nesta versão
A busca de trechos nas obras (aba 5) ainda não funciona no servidor: ela precisa de um modelo de busca próprio,
que fica para uma próxima etapa. O resto (transcrever, anonimizar, rascunhos, memória, laudo) funciona.
