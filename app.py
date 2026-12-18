"""Assistente de Sessão — etapa 1.

Áudio -> transcrição local -> anonimização -> rascunho (prontuário / supervisão) -> Word.
Tudo roda neste computador. Nada é enviado para a internet.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

import streamlit as st

from core import anonymize, draft, llm
from core.docs import markdown_para_docx
from core.transcribe import formatar_tempo, tem_gpu, transcrever, trechos_para_texto

st.set_page_config(page_title="Assistente de Sessão", page_icon="🗂️", layout="wide")

TIPOS_AUDIO = ["mp3", "m4a", "wav", "ogg", "opus", "aac", "flac", "wma", "mp4", "webm", "amr"]
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@st.cache_resource
def _gpu_disponivel() -> bool:
    return tem_gpu()


def _nome_arquivo(prefixo: str, codigo: str, data: str) -> str:
    seguro = re.sub(r"[^\w\-]+", "_", f"{prefixo}_{codigo}_{data}".strip("_"))
    return f"{seguro}.docx"


# ───────────────────────────── Barra lateral ─────────────────────────────
with st.sidebar:
    st.header("Configurações")
    gpu = _gpu_disponivel()
    st.caption("Placa NVIDIA detectada ✅" if gpu else "Sem placa NVIDIA detectada: usando processador (mais lento).")

    modelo_whisper = st.selectbox(
        "Modelo de transcrição",
        ["large-v3", "medium", "small", "base"],
        index=0 if gpu else 2,
        help="large-v3 é o mais preciso; no processador, prefira small ou medium.",
    )
    dispositivo = st.selectbox("Dispositivo", ["auto", "cuda", "cpu"], index=0)
    vocabulario = st.text_area(
        "Termos para ajudar a transcrição (opcional)",
        placeholder="Ex.: transferência, associação livre, ato falho, nomes próprios recorrentes",
        height=80,
    )

    st.divider()
    url_ollama = st.text_input("Endereço do Ollama", llm.URL_PADRAO)
    modelos_disponiveis: list[str] = []
    ollama_fora = False
    try:
        modelos_disponiveis = llm.listar_modelos(url_ollama)
    except llm.ErroPrivacidade as e:
        st.error(str(e))
    except llm.ErroModelo:
        ollama_fora = True

    if ollama_fora:
        st.error("O Ollama (que escreve os rascunhos) não está aberto ou não está instalado.")
        if sys.platform.startswith("linux"):
            st.caption("Abra o Terminal, cole o comando abaixo e digite a senha quando pedir:")
            st.code("curl -fsSL https://ollama.com/install.sh | sh", language="bash")
            st.caption("Depois clique em **Verificar de novo**.")
        else:
            st.link_button("Baixar o Ollama", "https://ollama.com/download")
            st.caption(
                "Depois de instalar, abra o Ollama (ícone na barra do Windows) e clique em "
                "**Verificar de novo**."
            )
        st.button("Verificar de novo")
    elif not modelos_disponiveis:
        st.info(
            f"Falta baixar o modelo de linguagem ({llm.MODELO_RECOMENDADO}, cerca de 5 GB). "
            "É só uma vez; precisa de internet."
        )
        if st.button("Baixar o modelo de linguagem", type="primary"):
            barra = st.progress(0.0, text="Iniciando o download…")
            try:
                for status, feito, total in llm.baixar_modelo_stream(
                    llm.MODELO_RECOMENDADO, url_ollama
                ):
                    if total:
                        barra.progress(
                            min(feito / total, 1.0),
                            text=f"{status}… {feito / 1e9:.1f} de {total / 1e9:.1f} GB",
                        )
                    else:
                        barra.progress(0.0, text=status or "Baixando…")
                st.rerun()
            except llm.ErroModelo as e:
                st.error(str(e))

    if modelos_disponiveis:
        modelo_llm = st.selectbox("Modelo de linguagem", modelos_disponiveis)
    else:
        modelo_llm = st.text_input("Modelo de linguagem", llm.MODELO_RECOMENDADO)
    num_ctx = st.selectbox(
        "Memória de contexto",
        [8192, 16384, 32768],
        index=1,
        help="Sessões longas precisam de mais. Usa mais memória da placa de vídeo.",
    )
    termo = st.selectbox("Como chamar quem é atendido", ["paciente", "analisando"])
    incluir_aviso = st.checkbox("Incluir aviso de rascunho no Word", value=True)

# ───────────────────────────── Cabeçalho ─────────────────────────────
st.title("🗂️ Assistente de Sessão")
st.info(
    "**Tudo roda neste computador.** O áudio, a transcrição e os rascunhos não são enviados para a internet. "
    "Os rascunhos são apoio de redação: **você revisa e assina**. "
    "Depois de conferir, apague o áudio original do celular e do computador.",
    icon="🔒",
)

# ───────────────────────────── 1. Dados da sessão ─────────────────────────────
st.header("1. Dados da sessão")
c1, c2, c3, c4 = st.columns(4)
codigo = c1.text_input("Código do " + termo, placeholder="Ex.: P-014 (não use o nome)")
sessao_num = c2.text_input("Sessão nº")
data_sessao = c3.date_input("Data", value=date.today(), format="DD/MM/YYYY")
duracao = c4.text_input("Duração", key="duracao", placeholder="preenche após transcrever")

# ───────────────────────────── 2. Áudio ─────────────────────────────
st.header("2. Áudio e transcrição")
arquivo = st.file_uploader("Arquivo de áudio da sessão", type=TIPOS_AUDIO)
if st.button("Transcrever", type="primary", disabled=arquivo is None):
    sufixo = Path(arquivo.name).suffix or ".audio"
    with tempfile.NamedTemporaryFile(delete=False, suffix=sufixo) as f:
        f.write(arquivo.getbuffer())
        caminho = f.name
    try:
        barra = st.progress(0.0, text="Carregando o modelo (na primeira vez, baixa da internet)…")
        trechos = transcrever(
            caminho,
            tamanho_modelo=modelo_whisper,
            dispositivo=dispositivo,
            vocabulario=vocabulario,
            progresso=lambda p: barra.progress(p, text=f"Transcrevendo… {int(p * 100)}%"),
        )
        st.session_state["transcricao"] = trechos_para_texto(trechos)
        st.session_state["duracao"] = formatar_tempo(trechos[-1].fim) if trechos else ""
        st.session_state.pop("transcricao_anon", None)
        st.session_state.pop("relatorio_anon", None)
        barra.empty()
        st.success("Transcrição pronta. Confira e corrija abaixo.")
    except Exception as e:  # noqa: BLE001 - mostramos o erro ao usuário
        st.error(f"Não consegui transcrever: {e}")
    finally:
        try:
            os.remove(caminho)  # a cópia temporária é apagada sempre
        except OSError:
            pass

st.text_area(
    "Transcrição (editável; os tempos entre colchetes servem para citar trechos)",
    key="transcricao",
    height=300,
    placeholder="A transcrição aparece aqui. Você também pode colar um texto.",
)

# ───────────────────────────── 3. Anonimização ─────────────────────────────
st.header("3. Anonimização")
a1, a2 = st.columns(2)
nomes_paciente = a1.text_area(
    f"Nome e apelidos do {termo} (um por linha)",
    height=110,
    help=f"Viram [{termo.upper()}].",
)
outros_nomes = a2.text_area(
    "Outras pessoas, lugares e instituições (um por linha)",
    height=110,
    placeholder="Carlos = marido\nColégio São José = escola\nAna",
    help="Use 'Nome = rótulo' para um rótulo legível. Sem rótulo, vira [NOME A], [NOME B]…",
)
if st.button("Aplicar anonimização"):
    resultado = anonymize.anonimizar(
        st.session_state.get("transcricao", ""),
        nomes_paciente=anonymize.linhas(nomes_paciente),
        outros_nomes=anonymize.linhas(outros_nomes),
        termo_paciente=termo,
    )
    st.session_state["transcricao_anon"] = resultado.texto
    st.session_state["relatorio_anon"] = resultado.contagem

if st.session_state.get("relatorio_anon") is not None:
    contagem = st.session_state["relatorio_anon"]
    if contagem:
        st.caption("Substituições: " + " · ".join(f"{k}: {v}" for k, v in sorted(contagem.items())))
    else:
        st.caption("Nenhuma substituição feita.")
    st.warning(
        "A anonimização automática não pega tudo (apelidos, diminutivos, referências indiretas). "
        "Leia o texto abaixo antes de gerar os rascunhos.",
        icon="⚠️",
    )
    st.text_area("Transcrição anonimizada (editável)", key="transcricao_anon", height=260)

# ───────────────────────────── 4. Notas ─────────────────────────────
st.header("4. Suas notas sobre a sessão")
notas = st.text_area(
    "Impressões, associações, o que chamou sua atenção (têm prioridade sobre a transcrição)",
    height=140,
)

# ───────────────────────────── 5. Rascunhos ─────────────────────────────
st.header("5. Rascunhos")
escolhidos = st.multiselect(
    "Documentos a gerar",
    options=list(draft.DOCUMENTOS),
    default=list(draft.DOCUMENTOS),
    format_func=draft.DOCUMENTOS.get,
)
fonte = st.session_state.get("transcricao_anon") or st.session_state.get("transcricao", "")
if fonte and not st.session_state.get("transcricao_anon"):
    st.caption("⚠️ Usando a transcrição SEM anonimização (o modelo roda localmente, mas o rascunho pode conter nomes).")

if st.button("Gerar rascunhos", type="primary", disabled=not (fonte.strip() and escolhidos)):
    meta = draft.Meta(
        codigo=codigo,
        sessao=sessao_num,
        data=data_sessao.strftime("%d/%m/%Y"),
        duracao=st.session_state.get("duracao", ""),
        termo=termo,
    )
    for tipo in escolhidos:
        try:
            with st.status(f"{draft.DOCUMENTOS[tipo]}…", expanded=True) as status:
                caixa = st.empty()
                with caixa.container():
                    texto = st.write_stream(
                        draft.gerar_stream(
                            tipo, fonte, notas, meta, modelo_llm,
                            url=url_ollama, num_ctx=num_ctx,
                            avisar=lambda m: status.update(label=m),
                        )
                    )
                caixa.empty()
                status.update(label=f"{draft.DOCUMENTOS[tipo]} pronto", state="complete", expanded=False)
            st.session_state[f"rascunho_{tipo}"] = texto
        except (llm.ErroModelo, llm.ErroPrivacidade) as e:
            st.error(str(e))
            break

for tipo, rotulo in draft.DOCUMENTOS.items():
    chave = f"rascunho_{tipo}"
    if chave in st.session_state:
        st.subheader(rotulo)
        st.text_area(
            f"{rotulo} (editável; Markdown simples)", key=chave, height=420
        )
        st.download_button(
            f"Baixar {rotulo.lower()} (Word)",
            data=markdown_para_docx(st.session_state[chave], incluir_aviso),
            file_name=_nome_arquivo(tipo, codigo, data_sessao.strftime("%Y-%m-%d")),
            mime=DOCX_MIME,
            key=f"baixar_{tipo}",
        )
