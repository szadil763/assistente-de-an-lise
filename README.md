# Assistente de Sessão

[![Testes](https://github.com/szadil763/assistente-de-an-lise/actions/workflows/testes.yml/badge.svg)](https://github.com/szadil763/assistente-de-an-lise/actions/workflows/testes.yml)

Áudio da sessão → transcrição → anonimização → rascunho de **prontuário** e de **relato para supervisão** → arquivo Word.

> **Tudo roda no seu computador.** Nenhum áudio, texto ou rascunho vai para a internet. Por isso o app é instalado em cada computador e não fica hospedado num site: hospedar online significaria enviar conversas de sessão para um servidor. A única conexão externa são os downloads da instalação e dos modelos.

## ⬇️ Baixar e instalar

| Seu computador | Baixe | Como instalar |
|---|---|---|
| **Windows 10 / 11** | **[AssistenteDeSessao-Setup.exe](https://github.com/szadil763/assistente-de-an-lise/releases/latest/download/AssistenteDeSessao-Setup.exe)** | Dê dois cliques e vá em **Avançar** |
| **Linux (Ubuntu, Debian, Mint)** | **[AssistenteDeSessao-Linux.deb](https://github.com/szadil763/assistente-de-an-lise/releases/latest/download/AssistenteDeSessao-Linux.deb)** | Dê dois cliques e clique em **Instalar** |

Todas as versões ficam na [página de downloads](https://github.com/szadil763/assistente-de-an-lise/releases).

### Windows

1. Baixe e abra o `AssistenteDeSessao-Setup.exe`.
2. **Aviso do Windows:** como o programa é novo e não tem assinatura paga, o Windows pode mostrar *"O Windows protegeu seu computador"*. Clique em **Mais informações** e depois em **Executar assim mesmo**.
3. Siga o instalador. Deixe marcado *Instalar o Ollama* (é ele que escreve os rascunhos) e, se aparecer, *Usar a placa de vídeo NVIDIA*.
4. Ao terminar, abra **Assistente de Sessão** pelo atalho. Não pede senha de administrador.

### Linux

1. Baixe o `.deb` e dê dois cliques (abre a loja de aplicativos), ou, no terminal:
   ```bash
   sudo apt install ./AssistenteDeSessao-Linux.deb
   ```
2. Pronto: o pacote já traz o Python e as bibliotecas, então **não precisa de internet para instalar** nem de nenhum outro programa. Procure **Assistente de Sessão** no menu de aplicativos.
3. O Ollama é instalado à parte: no primeiro uso o app mostra o comando exato para copiar e colar no Terminal.

Serve para Ubuntu 20.04 ou mais novo, Debian 10 ou mais novo e derivados, em computadores de 64 bits comuns (amd64). Em computadores ARM, ou em outras distribuições (Fedora, Arch…), use a instalação manual descrita no fim desta página (`bash instalar.sh`).

Se a instalação falhar, rode o comando acima no terminal e envie a mensagem de erro completa.

### No primeiro uso (nos dois sistemas)

- O app mostra um botão **Baixar o modelo de linguagem** (cerca de 5 GB, uma vez só), com barra de progresso.
- Na primeira transcrição ele baixa o modelo de voz (uma vez só).
- Depois disso funciona sem internet.

Para **atualizar**, baixe e instale a versão nova por cima. Para **desinstalar**: Configurações do Windows > Aplicativos, ou `sudo apt remove assistente-de-sessao` no Linux.

## 🌐 Modo servidor (sem instalar nada no computador)

O app também roda num servidor e é usado pelo navegador, com senha e HTTPS. A transcrição acontece
no servidor, em segundo plano, e o áudio é apagado ao terminar. Passo a passo em
[docs/SERVIDOR.md](docs/SERVIDOR.md).

## 🚀 Primeira abertura (instalação automática do resto)

Depois de instalar o app, a primeira tela mostra **Preparar tudo**. Um clique e o app confere o computador (memória e placa de vídeo), escolhe modelos de tamanho adequado e baixa o que falta: o Ollama (no Windows, sozinho), o modelo de escrita, o de transcrição e o de busca nas obras, com uma barra de progresso. É só uma vez e precisa de internet (de 20 a 40 minutos). Se a internet cair, é só clicar de novo: o que já foi baixado não se perde. No Linux, o Ollama ainda é instalado por um comando que o app mostra na tela.

## Uso

1. Preencha os dados da sessão (use um **código**, não o nome).
2. Envie o áudio e clique em **Transcrever**. Confira e corrija o texto.
3. Informe os nomes a ocultar e clique em **Aplicar anonimização**. Leia o resultado.
4. Escreva suas notas (elas têm prioridade sobre a transcrição).
5. *(Opcional)* **Sugestões a partir das suas obras:** veja abaixo.
6. **Gerar rascunhos**, ajuste o texto e baixe o Word.

### Sugestões a partir das suas obras

1. Abra **Biblioteca de obras**, envie seus livros e artigos (PDF com texto, EPUB, Word ou texto) e informe título, autor e a **lente** (escola ou autor de referência, como Winnicott ou Lacan). A lente serve para escolher, em cada sessão, quais autores considerar. Na primeira vez o app baixa o modelo de busca (cerca de 1,2 GB).
2. Em cada sessão, clique em **Buscar sugestões nas obras**. O app procura trechos das suas obras que dialogam com o que foi dito e mostra cada um com uma **hipótese de leitura** e uma **pergunta para pensar**.
3. Marque as que quer levar para o relato de supervisão. Só elas aparecem na seção *Referências teóricas*.

Como o app evita citação inventada:
- A citação (autor, obra, página e trecho) é **copiada do seu livro**, nunca escrita pela IA.
- A IA só escreve a nota e a pergunta, e pode descartar a sugestão quando a relação é fraca.
- O relato de supervisão é proibido de citar qualquer coisa que você não tenha aceitado.
- A página mostrada é a do arquivo PDF e pode diferir da numeração impressa no livro.
- PDFs digitalizados (só imagem) não funcionam: é preciso um PDF com texto selecionável.

Os livros ficam só no seu computador, na pasta de dados do usuário (Windows: `%APPDATA%\AssistenteDeSessao`; Linux: `~/.local/share/assistente-de-sessao`). Atualizar ou desinstalar o app **não apaga** a biblioteca. Use apenas obras que você possui legitimamente.

### Áudio do celular

Passe o arquivo para o computador **por cabo** (ou com o Syncthing, que sincroniza direto entre aparelhos). Evite WhatsApp, e-mail e nuvens. Depois de conferir, apague o áudio do celular e do computador: o app apaga a cópia temporária que usa, mas **não** o arquivo original.

Para uma transcrição boa, o microfone importa mais que o computador: um microfone de lapela ou de mesa, perto dos dois, melhora muito o resultado.

## 📱 Usar pelo celular ou outro aparelho

O app continua rodando **no computador do analista** (áudios e textos nunca saem de lá). O celular só abre uma "janela" para ele. Dois jeitos:

### Recomendado: Tailscale (funciona em qualquer lugar, com HTTPS)
1. Instale o [Tailscale](https://tailscale.com/download) no computador **e** no celular e entre com a **mesma conta** nos dois.
2. No painel do Tailscale (login.tailscale.com), em *DNS*, ative **MagicDNS** e **HTTPS Certificates**.
3. Abra o Assistente de Sessão no computador. Na barra lateral, abra **📱 Acesso pelo celular** e clique em **Ativar o acesso pelo celular**.
4. O app mostra o **link** (algo como `https://nome-do-pc.xxxx.ts.net`) e um **QR code**. Abra no celular. Só os aparelhos da sua conta Tailscale conseguem entrar.

O computador precisa estar ligado e com o app aberto.

**Ícone no celular:** com o link aberto no celular, use *Instalar app / Adicionar à tela inicial* (Android, Chrome) ou *Compartilhar > Adicionar à Tela de Início* (iPhone, Safari). O app passa a abrir em tela cheia, como um aplicativo. Ele continua rodando no computador do analista.

**Gravar a sessão pelo celular:** o painel *📱 Acesso pelo celular* mostra também o endereço da página de gravação (o mesmo link com `/?modo=gravar`). Com o app instalado como ícone, segure o ícone e escolha *Gravar sessão*. O áudio vai para o computador (pasta `gravacoes`, dentro da pasta de dados) e aparece na seção 2 como *Gravações recebidas do celular*, para transcrever e, por padrão, apagar em seguida. Deixe o celular carregando e com a tela ligada: se a tela travar, o navegador pode interromper a gravação. Exige HTTPS (Tailscale).

### Alternativa: Wi-Fi de casa ou do consultório
Abra pelo atalho **"Assistente de Sessão (acesso pelo celular no Wi-Fi)"** (Windows) ou pelo menu *Abrir com acesso pelo celular* / `assistente-de-sessao --rede` (Linux). Na primeira vez será pedida uma **senha** (mínimo 8 caracteres). O terminal mostra o link e o QR code. A conexão **não é criptografada**: use só em rede de confiança.

### Cuidados
- Gravar pelo microfone do celular exige HTTPS (use o Tailscale). Com a tela bloqueada o navegador pode parar a gravação; para sessões inteiras, prefira o gravador do celular e envie o arquivo.
- Não existe um link público fixo: o endereço pertence ao computador do analista. Um link público exigiria um servidor na internet, o que muda o modelo de privacidade.

## 🧠 Memória por paciente (etapa 3)

Digite o código do paciente (nunca o nome). Depois de anonimizar, na seção **7** clique em *Propor resumo da sessão*, revise e **Salvar na memória**. Só esse resumo curto fica guardado (nunca áudio nem transcrição), neste computador. Nas próximas sessões do mesmo código, o histórico aparece na seção 1 e entra como contexto nos rascunhos, sempre identificado como "sessão anterior". Também dá para gerar o documento **Evolução do acompanhamento** (linha do tempo, temas que se repetem, pendências). Você pode apagar uma sessão ou o histórico inteiro a qualquer momento.

## 📄 Laudo (etapa 4)

Na seção **Documentos** marque *Laudo* e diga para que serve e para quem. O modelo segue a estrutura usual (identificação, demanda, procedimento, análise, conclusão, referências, local/data e assinatura) e usa a memória das sessões anteriores. É um **modelo genérico**: quando houver o laudo que o analista usa, o arquivo `modelos/laudo.md` é trocado. A conclusão vem marcada com *[revisar pelo analista]*, sem diagnóstico fechado.

## 🔄 Atualização automática

Ao abrir, o app consulta a página pública de releases do GitHub e, se houver versão nova, baixa **só o código** (um zip de poucos MB), confere a assinatura SHA-256 que o GitHub informa e passa a usá-lo na hora. Não precisa reinstalar nem baixar o instalador de novo. Se a versão nova não abrir, o app volta sozinho para a anterior. Enquanto o app fica aberto, ele também checa de tempos em tempos e avisa quando uma atualização foi baixada (vale na próxima abertura).

- **Só quando mudam as bibliotecas** (novo programa, nova dependência) é preciso baixar o instalador completo; o app mostra um aviso com o botão de download.
- Nenhum dado do analista ou de pacientes é enviado; é uma consulta pública ao GitHub.
- Dá para desligar em *⚙️ Ajustes > Atualizar o app automaticamente*.
- A atualização é código publicado por este repositório. Quem controla a conta do GitHub controla as atualizações: proteja-a com verificação em duas etapas.
- Quem já tinha uma versão anterior à 0.10.0 precisa instalar a 0.10.0 uma vez, à mão. Dali em diante é tudo automático.

### 🔄 Botão "Atualizar"

No topo do app há o botão **🔄 Atualizar** (fica destacado quando existe versão nova). Um clique:
1. baixa e confere a versão nova do app;
2. instala sozinho as bibliotecas que a versão nova precisar (se a instalação falhar, o app continua na versão atual);
3. atualiza os modelos de IA em uso (só baixa o que mudou);
4. oferece **Reiniciar o app agora** — o app reabre em poucos segundos já na versão nova.

Seus pacientes, obras e gravações não são mexidos. Só uma mudança no próprio instalador (raro) pede reinstalar.

## 🔎 PDFs digitalizados (OCR automático)

Se uma obra for um PDF só de imagens (escaneado), o app faz o reconhecimento do texto sozinho, em português, no próprio computador (pode levar alguns minutos por obra). A obra aparece marcada como *lida por OCR*: o reconhecimento pode ter erros pontuais, então **confira as citações** antes de usar. No Windows o OCR já vem no instalador; no Linux o `.deb` recomenda o `tesseract-ocr` e o `tesseract-ocr-por` (se faltar: `sudo apt install tesseract-ocr tesseract-ocr-por`).

## 🧪 Paciente piloto (para testar)

Na aba **1 · Sessão**, abra *Paciente piloto* e clique em **Preencher com o paciente piloto**. O app carrega uma pessoa e uma história **inventadas** (código `PILOTO-01`): 3 sessões anteriores já na memória e a 4ª sessão completa, com transcrição, nomes para anonimizar, anotações e finalidade do laudo. Dá para percorrer todas as abas: anonimizar, buscar ideias na obra de exemplo, gerar prontuário, supervisão, evolução e laudo, e salvar o resumo na memória. Depois, *Remover o piloto* apaga tudo isso.

## Os modelos de relatório

Ficam na pasta `modelos/` dentro da pasta do app e são arquivos de texto (no Windows: `%LOCALAPPDATA%\Programs\AssistenteDeSessao\app\modelos`). Para adaptar ao seu formato, edite `prontuario.md` e `supervisao.md` (o texto entre colchetes é instrução para o modelo). `_instrucoes_gerais.md` guarda as regras fixas: não inventar, não diagnosticar, marcar o que não consta, citar com tempo.

## Limites desta versão

- A transcrição **não separa quem fala**. O rascunho sinaliza `[trecho incerto]` quando não dá para saber.
- A anonimização automática não pega apelidos, diminutivos e referências indiretas. Sempre leia antes de gerar.
- As sugestões das obras são ponto de partida para pensar, não interpretação do caso. Quanto melhor o texto do PDF, melhor a busca.
- Ainda não há memória por paciente (etapa 3) nem laudo (etapa 4).
- O rascunho é apoio de redação. Quem revisa, assina e responde pelo documento é o analista.
- Este repositório é público: **nunca** envie áudios, transcrições ou relatórios de pacientes para ele. O `.gitignore` bloqueia os formatos mais comuns, mas o cuidado é seu.

## Para quem mexe no código

Os instaladores são montados pelo GitHub Actions (`.github/workflows/windows.yml`): a cada versão ele compila o `.exe` e o `.deb`, **instala, abre o app e desinstala** num Windows e num Ubuntu de verdade, e só então publica. Para lançar uma versão: `git tag v0.2.0 && git push origin v0.2.0`.

Instalação manual (outras distribuições Linux, macOS, desenvolvimento):

```bash
bash instalar.sh                        # Linux; no Windows, use instalar.bat
bash iniciar.sh
```

ou

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt         # e requirements-gpu.txt, se tiver placa NVIDIA
streamlit run app.py
```

Testes:

```bash
pip install pytest && python -m pytest
```
