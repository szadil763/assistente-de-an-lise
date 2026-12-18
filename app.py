"""Assistente de Sessão — etapa 1.

Áudio -> transcrição local -> anonimização -> rascunho (prontuário / supervisão) -> Word.
Tudo roda neste computador. Nada é enviado para a internet.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import streamlit as st

from core import pacientes, acesso, anonymize, biblioteca, draft, llm, sugestoes
from core.docs import markdown_para_docx
from core.transcribe import formatar_tempo, tem_gpu, transcrever, trechos_para_texto

st.set_page_config(page_title="Assistente de Sessão", page_icon="🗂️", layout="wide")

@st.cache_resource
def _limite_tentativas() -> acesso.LimiteTentativas:
    return acesso.LimiteTentativas()


def _exigir_senha() -> None:
    """No modo rede, nada aparece antes da senha."""
    if not acesso.exige_senha() or st.session_state.get("autenticado"):
        return
    st.title("🔒 Assistente de Sessão")
    if not acesso.senha_definida():
        st.error("Nenhuma senha foi criada. Feche o programa e abra de novo pelo atalho de acesso pelo celular.")
        st.stop()
    limite = _limite_tentativas()
    espera = limite.bloqueado(time.time())
    if espera:
        st.warning(f"Muitas tentativas erradas. Aguarde {int(espera) + 1} segundos.")
        st.stop()
    with st.form("entrar"):
        senha = st.text_input("Senha", type="password")
        entrou = st.form_submit_button("Entrar", type="primary")
    if entrou:
        if acesso.verificar_senha(senha):
            limite.acertou()
            st.session_state["autenticado"] = True
            st.rerun()
        limite.errou(time.time())
        st.error("Senha incorreta.")
    st.stop()


_exigir_senha()

TIPOS_AUDIO = ["mp3", "m4a", "wav", "ogg", "opus", "aac", "flac", "wma", "mp4", "webm", "amr"]
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@st.cache_resource
def _gpu_disponivel() -> bool:
    return tem_gpu()


def _nome_arquivo(prefixo: str, codigo: str, data: str) -> str:
    seguro = re.sub(r"[^\w\-]+", "_", f"{prefixo}_{codigo}_{data}".strip("_"))
    return f"{seguro}.docx"


def _baixar_modelo(modelo: str, url: str) -> None:
    """Baixa um modelo pelo Ollama mostrando o progresso; recarrega a página ao terminar."""
    barra = st.progress(0.0, text="Iniciando o download…")
    try:
        for status, feito, total in llm.baixar_modelo_stream(modelo, url):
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


@st.cache_data(ttl=5)
def _estado_tailscale(porta: int) -> acesso.EstadoTailscale:
    return acesso.estado_tailscale(porta)


def _painel_acesso() -> None:
    porta = acesso.porta_atual()
    if acesso.modo_rede():
        ip = acesso.ip_rede_local()
        st.markdown("**Pelo Wi-Fi (modo rede ligado)**")
        if ip:
            url_rede = f"http://{ip}:{porta}"
            st.code(url_rede, language=None)
            st.image(acesso.qr_svg(url_rede), width=170)
        st.warning("Conexão sem criptografia: use só no Wi-Fi de casa ou do consultório.", icon="⚠️")
        st.divider()

    st.markdown("**De qualquer lugar (Tailscale, recomendado)**")
    est = _estado_tailscale(porta)
    if est.situacao == "sem_cli":
        st.caption(
            "Instale o Tailscale **neste computador e no celular** e entre com a mesma conta. "
            "É uma rede privada e criptografada só dos seus aparelhos."
        )
        st.link_button("Baixar o Tailscale", "https://tailscale.com/download")
    elif est.situacao == "desconectado":
        st.caption("O Tailscale está instalado, mas desconectado. Abra-o e entre na sua conta.")
    elif est.situacao == "pronto":
        st.caption("O Tailscale está conectado. Falta ligar o acesso ao app.")
        if st.button("Ativar o acesso pelo celular", type="primary"):
            ok, msg = acesso.ativar_tailscale_serve(porta)
            if ok:
                _estado_tailscale.clear()
                st.rerun()
            st.error(msg or "Não consegui ativar.")
            st.caption("Se a mensagem pedir para habilitar o HTTPS, ative em login.tailscale.com > DNS > HTTPS Certificates.")
    elif est.situacao == "ativo":
        st.code(est.url, language=None)
        st.image(acesso.qr_svg(est.url), width=170)
        st.caption("Abra no celular com o Tailscale ligado. Só os seus aparelhos conseguem entrar.")
    else:
        st.error(est.detalhe or "Não consegui consultar o Tailscale.")
    if st.button("Atualizar", key="atualizar_acesso"):
        _estado_tailscale.clear()
        st.rerun()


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

    modelos_chat = [m for m in modelos_disponiveis if not llm.eh_modelo_de_busca(m)]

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
    elif not modelos_chat:
        st.info(
            f"Falta baixar o modelo de linguagem ({llm.MODELO_RECOMENDADO}, cerca de 5 GB). "
            "É só uma vez; precisa de internet."
        )
        if st.button("Baixar o modelo de linguagem", type="primary"):
            _baixar_modelo(llm.MODELO_RECOMENDADO, url_ollama)

    if modelos_chat:
        padrao = next((i for i, m in enumerate(modelos_chat) if llm.tem_modelo(llm.MODELO_RECOMENDADO, [m])), 0)
        modelo_llm = st.selectbox("Modelo de linguagem", modelos_chat, index=padrao)
    else:
        modelo_llm = st.text_input("Modelo de linguagem", llm.MODELO_RECOMENDADO)
    modelo_busca = st.text_input(
        "Modelo de busca nas obras",
        llm.MODELO_BUSCA,
        help="Usado só para encontrar trechos parecidos nas suas obras (cerca de 1,2 GB).",
    )
    num_ctx = st.selectbox(
        "Memória de contexto",
        [8192, 16384, 32768],
        index=1,
        help="Sessões longas precisam de mais. Usa mais memória da placa de vídeo.",
    )
    termo = st.selectbox("Como chamar quem é atendido", ["paciente", "analisando"])
    incluir_aviso = st.checkbox("Incluir aviso de rascunho no Word", value=True)

    st.divider()
    with st.expander("📱 Acesso pelo celular"):
        _painel_acesso()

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

data_iso = data_sessao.strftime("%Y-%m-%d")
sessoes_anteriores = pacientes.anteriores(codigo, data_iso) if codigo.strip() else []
usar_historico = False
if sessoes_anteriores:
    with st.expander(f"🧠 Memória deste {termo}: {len(sessoes_anteriores)} sessão(ões) anterior(es)"):
        st.text(pacientes.formatar_historico(sessoes_anteriores))
    usar_historico = st.checkbox(
        "Usar esse histórico nos rascunhos (continuidade entre sessões)",
        value=True,
        help="Os resumos salvos entram no pedido ao modelo local, só como contexto.",
    )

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

fonte = st.session_state.get("transcricao_anon") or st.session_state.get("transcricao", "")

# ───────────────────────────── 5. Sugestões das obras ─────────────────────────────
st.header("5. Sugestões a partir das suas obras")
st.caption(
    "Opcional. O app procura, nas obras que você cadastrou, trechos que dialogam com a sessão. "
    "As citações vêm **copiadas do livro** (nunca escritas pela IA) e você decide quais entram no relato."
)


def _painel_biblioteca() -> None:
    obras_ = biblioteca.listar_obras()
    st.caption(
        f"Os livros ficam só neste computador, em: `{biblioteca.pasta_biblioteca()}`. "
        "Use apenas obras que você possui legitimamente."
    )
    if modelos_disponiveis and not llm.tem_modelo(modelo_busca, modelos_disponiveis):
        st.info(f"Falta baixar o modelo de busca ({modelo_busca}, cerca de 1,2 GB). É só uma vez.")
        if st.button("Baixar o modelo de busca", type="primary"):
            _baixar_modelo(modelo_busca, url_ollama)
        return

    n = st.session_state.get("upl_n", 0)
    arquivos = st.file_uploader(
        "Adicionar obras (PDF com texto, EPUB, Word ou texto)",
        type=biblioteca.EXTENSOES,
        accept_multiple_files=True,
        key=f"upl_{n}",
    )
    dados_obras = []
    for k, arq in enumerate(arquivos or []):
        c1_, c2_, c3_ = st.columns([3, 2, 2])
        titulo_ = c1_.text_input("Título", Path(arq.name).stem, key=f"tit_{n}_{k}")
        autor_ = c2_.text_input("Autor", key=f"aut_{n}_{k}")
        lente_ = c3_.text_input("Lente (escola/autor)", key=f"len_{n}_{k}", help="Ex.: Winnicott, Lacan, Klein. Serve para filtrar.")
        dados_obras.append((arq, titulo_, autor_, lente_))
    if dados_obras and st.button("Adicionar à biblioteca", type="primary"):
        for arq, titulo_, autor_, lente_ in dados_obras:
            barra_ = st.progress(0.0, text=f"{arq.name}…")
            try:
                biblioteca.indexar(
                    arq.name, arq.getvalue(), titulo_, autor_, lente_ or autor_, modelo_busca, url_ollama,
                    progresso=lambda p, t, b=barra_: b.progress(p, text=t),
                )
                barra_.empty()
            except (biblioteca.ErroBiblioteca, llm.ErroModelo, llm.ErroPrivacidade) as e:
                barra_.empty()
                st.error(f"{arq.name}: {e}")
                break
        else:
            st.session_state["upl_n"] = n + 1
            st.rerun()

    for o in obras_:
        a_, b_ = st.columns([6, 1])
        aviso_ = "" if o.modelo_emb == modelo_busca else f" ⚠️ indexada com outro modelo ({o.modelo_emb}); remova e adicione de novo"
        a_.markdown(
            f"**{o.autor or 'autor não informado'}** — {o.titulo} · lente: {o.lente or '—'} · {o.n_trechos} trechos{aviso_}"
        )
        if b_.button("Remover", key=f"rm_{o.id}"):
            biblioteca.remover_obra(o.id)
            st.rerun()


with st.expander("📚 Biblioteca de obras", expanded=not biblioteca.listar_obras()):
    _painel_biblioteca()

obras = biblioteca.listar_obras()
lentes_disp = sorted({o.lente for o in obras if o.lente})
lentes_sel = (
    st.multiselect("Lentes a considerar nesta sessão", lentes_disp, default=lentes_disp) if lentes_disp else []
)
s1, s2 = st.columns(2)
n_sug = s1.slider("Quantas sugestões", 3, 12, 6)
rigor = s2.slider(
    "Rigor da busca", 0.20, 0.70, 0.40, 0.05,
    help="Mais alto = menos sugestões, mais parecidas com a sessão.",
)
if st.button("Buscar sugestões nas obras", disabled=not (fonte.strip() and obras)):
    indice = biblioteca.carregar_indice(modelo_busca, set(lentes_sel) or None)
    if indice is None:
        st.error(f"Nenhuma obra (nas lentes escolhidas) foi indexada com o modelo de busca '{modelo_busca}'.")
    else:
        barra_s = st.progress(0.0, text="Procurando nas obras…")
        try:
            achadas = sugestoes.sugerir(
                fonte, indice, modelo_busca, modelo_llm, url_ollama,
                max_sugestoes=n_sug, minimo=rigor,
                avisar=lambda p, t: barra_s.progress(min(p, 1.0), text=t),
            )
            for k_ in [k_ for k_ in st.session_state if str(k_).startswith("sug_ok_")]:
                del st.session_state[k_]
            st.session_state["sugestoes"] = achadas
        except (llm.ErroModelo, llm.ErroPrivacidade) as e:
            st.error(str(e))
        barra_s.empty()

lista_sug = st.session_state.get("sugestoes")
if lista_sug is not None:
    if not lista_sug:
        st.info("Nenhuma sugestão passou no filtro. Tente baixar o rigor ou incluir mais lentes.")
    else:
        st.caption(
            "Marque as que quer levar para o relato de supervisão. "
            "A página indicada é a do arquivo e pode diferir da numeração impressa no livro."
        )
    for i_, s_ in enumerate(lista_sug):
        with st.container(border=True):
            titulo_s = f"**{s_.citacao()}**" + (f" · lente: {s_.lente}" if s_.lente else "")
            st.checkbox(titulo_s + (f" · sessão [{s_.tempo}]" if s_.tempo else ""), key=f"sug_ok_{i_}")
            st.markdown(f"**Hipótese de leitura:** {s_.nota}")
            if s_.pergunta:
                st.markdown(f"**Para pensar:** {s_.pergunta}")
            with st.expander("Ver os trechos"):
                st.caption("Da sessão")
                st.write(s_.trecho_sessao)
                st.caption("Da obra (cópia literal)")
                st.write(f"“{s_.trecho_obra}”")
aceitas = [s_ for i_, s_ in enumerate(lista_sug or []) if st.session_state.get(f"sug_ok_{i_}")]

# ───────────────────────────── 6. Rascunhos ─────────────────────────────
st.header("6. Rascunhos")
escolhidos = st.multiselect(
    "Documentos a gerar",
    options=list(draft.DOCUMENTOS),
    default=draft.PADRAO,
    format_func=draft.DOCUMENTOS.get,
)
if fonte and not st.session_state.get("transcricao_anon"):
    st.caption("⚠️ Usando a transcrição SEM anonimização (o modelo roda localmente, mas o rascunho pode conter nomes).")
if aceitas:
    st.caption(f"{len(aceitas)} referência(s) aceita(s) vão para o relato de supervisão.")

if "evolucao" in escolhidos and not usar_historico:
    st.caption("A evolução do acompanhamento precisa de sessões anteriores salvas (veja a seção 7) e do histórico ligado.")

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
                            referencias=sugestoes.formatar_referencias(aceitas),
                            historico=pacientes.formatar_historico(sessoes_anteriores) if usar_historico else "",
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


# ───────────────────────────── 7. Memória do paciente ─────────────────────────────
st.header(f"7. Memória do {termo}")
st.caption(
    "Guarda só um **resumo curto** desta sessão, a partir do texto anonimizado e revisado por você. "
    "Não guarda áudio nem transcrição. Fica neste computador e você pode apagar quando quiser."
)
anon_ok = bool(st.session_state.get("transcricao_anon"))
if not codigo.strip():
    st.info(f"Preencha o código do {termo} na seção 1 para usar a memória.")
else:
    if not anon_ok:
        st.warning("Aplique a anonimização (seção 3) antes de salvar na memória.", icon="⚠️")
    if st.button("Propor resumo da sessão", disabled=not (anon_ok and modelo_llm)):
        try:
            with st.spinner("Escrevendo o resumo…"):
                st.session_state["resumo_memoria"] = pacientes.gerar_resumo(
                    st.session_state["transcricao_anon"], notas, modelo_llm,
                    url=url_ollama, num_ctx=num_ctx, termo=termo,
                )
        except (llm.ErroModelo, llm.ErroPrivacidade) as e:
            st.error(str(e))
    if "resumo_memoria" in st.session_state:
        st.text_area("Resumo para a memória (revise e edite)", key="resumo_memoria", height=180)
        if st.button("Salvar na memória", type="primary", disabled=not anon_ok):
            try:
                pacientes.salvar_sessao(codigo, sessao_num, data_iso, st.session_state["resumo_memoria"])
                st.success("Resumo salvo na memória.")
            except pacientes.ErroPaciente as e:
                st.error(str(e))

    todas = pacientes.carregar(codigo)
    if todas:
        st.subheader("Sessões guardadas")
        for sv in reversed(todas):
            col_a, col_b = st.columns([6, 1])
            col_a.markdown(f"**Sessão {sv.sessao or 's/n'} · {sv.data[8:]}/{sv.data[5:7]}/{sv.data[:4]}**  \n{sv.resumo}")
            if col_b.button("Apagar", key=f"ap_{sv.id}"):
                pacientes.apagar_sessao(codigo, sv.id)
                st.rerun()
        with st.expander("Apagar todo o histórico deste " + termo):
            if st.checkbox("Confirmo que quero apagar tudo", key="conf_apagar_pac") and st.button(
                "Apagar histórico completo"
            ):
                pacientes.apagar_paciente(codigo)
                st.rerun()
