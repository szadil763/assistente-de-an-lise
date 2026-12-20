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

## O que ainda não faz parte desta etapa
A escrita dos rascunhos por IA na nuvem (API) é a etapa 2. Por enquanto o servidor transcreve,
anonimiza e organiza; a geração de rascunhos só funciona se houver um Ollama no próprio servidor.
