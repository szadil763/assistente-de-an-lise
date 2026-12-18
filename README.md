# Assistente de Sessão

[![Testes](https://github.com/szadil763/assistente-de-an-lise/actions/workflows/testes.yml/badge.svg)](https://github.com/szadil763/assistente-de-an-lise/actions/workflows/testes.yml)

Áudio da sessão → transcrição → anonimização → rascunho de **prontuário** e de **relato para supervisão** → arquivo Word.

> **Tudo roda no seu computador.** Nenhum áudio, texto ou rascunho vai para a internet. Por isso o app é instalado em cada computador e não fica hospedado num site: hospedar online significaria enviar conversas de sessão para um servidor. A única conexão externa é o download único dos programas e modelos na instalação.

## ⬇️ Baixar e instalar (Windows)

**[Clique aqui para baixar o app (.zip)](https://github.com/szadil763/assistente-de-an-lise/archive/refs/heads/main.zip)**

1. Abra o `.zip` baixado e **extraia a pasta** (por exemplo, em `Documentos`). Não rode de dentro do zip.
2. Dê dois cliques em **`instalar.bat`** e siga as perguntas. Ele:
   - instala o Python e o Ollama, se faltarem (usa o `winget` do Windows);
   - instala o app e baixa o modelo de linguagem, se você aceitar;
   - cria o atalho **Assistente de Sessão** na área de trabalho.
3. Para usar, abra o atalho. O app abre no navegador, em `http://localhost:8501`.

Requisitos: Windows 10/11, cerca de 10 GB livres e, de preferência, placa NVIDIA (sem ela funciona, só que a transcrição é mais lenta).

Para **atualizar**, baixe o zip de novo e extraia por cima da pasta antiga.

## 🐧 Baixar e instalar (Linux)

Use o mesmo [zip](https://github.com/szadil763/assistente-de-an-lise/archive/refs/heads/main.zip) (ou `git clone https://github.com/szadil763/assistente-de-an-lise`). No terminal, dentro da pasta extraída:

```bash
bash instalar.sh
```

O instalador cria o ambiente do app, instala as dependências, oferece instalar o Ollama e baixar o modelo de linguagem, e cria um atalho no menu de aplicativos. Para abrir o app:

```bash
bash iniciar.sh
```

Se aparecer erro ao criar o ambiente, no Debian/Ubuntu instale antes `sudo apt install python3 python3-venv python3-pip`. Requer Python 3.10 ou mais novo.

## Uso

1. Preencha os dados da sessão (use um **código**, não o nome).
2. Envie o áudio e clique em **Transcrever**. Confira e corrija o texto.
3. Informe os nomes a ocultar e clique em **Aplicar anonimização**. Leia o resultado.
4. Escreva suas notas (elas têm prioridade sobre a transcrição).
5. **Gerar rascunhos**, ajuste o texto e baixe o Word.

### Áudio do celular

Passe o arquivo para o computador **por cabo** (ou com o Syncthing, que sincroniza direto entre aparelhos). Evite WhatsApp, e-mail e nuvens. Depois de conferir, apague o áudio do celular e do computador: o app apaga a cópia temporária que usa, mas **não** o arquivo original.

Para uma transcrição boa, o microfone importa mais que o computador: um microfone de lapela ou de mesa, perto dos dois, melhora muito o resultado.

## Os modelos de relatório

Ficam na pasta `modelos/` e são arquivos de texto. Para adaptar ao seu formato, edite `prontuario.md` e `supervisao.md` (o texto entre colchetes é instrução para o modelo). `_instrucoes_gerais.md` guarda as regras fixas: não inventar, não diagnosticar, marcar o que não consta, citar com tempo.

## Limites desta versão

- A transcrição **não separa quem fala**. O rascunho sinaliza `[trecho incerto]` quando não dá para saber.
- A anonimização automática não pega apelidos, diminutivos e referências indiretas. Sempre leia antes de gerar.
- Ainda não há sugestões a partir das obras (etapa 2), memória por paciente (etapa 3) nem laudo (etapa 4).
- O rascunho é apoio de redação. Quem revisa, assina e responde pelo documento é o analista.
- Este repositório é público: **nunca** envie áudios, transcrições ou relatórios de pacientes para ele. O `.gitignore` bloqueia os formatos mais comuns, mas o cuidado é seu.

## Instalação manual e testes (para quem mexe no código)

```
python3 -m venv .venv                  # no Windows: py -3 -m venv .venv
. .venv/bin/activate                   # no Windows: .venv\Scripts\activate
pip install -r requirements.txt        # e requirements-gpu.txt, se tiver placa NVIDIA
streamlit run app.py
```

```
pip install pytest
python -m pytest
```
