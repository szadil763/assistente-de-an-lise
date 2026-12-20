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

from core import atualizar, nuvem, piloto, preparo, gravacoes, servidor, trabalhos, versao, pacientes, acesso, anonymize, biblioteca, draft, llm, sugestoes
from core.docs import markdown_para_docx
from core.transcribe import formatar_tempo, tem_gpu, transcrever, trechos_para_texto

st.set_page_config(
    page_title="Assistente de Sessão",
    page_icon="🗂️",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
<style>
html, body, [class*="css"], .stMarkdown, label, .stTextInput input, .stTextArea textarea { font-size: 17px !important; }
.block-container { max-width: 900px; padding-top: 1.6rem; }
h1 { color: #2F6F6B; font-weight: 700; }
h2 { color: #2F6F6B; margin-top: 2.2rem; padding-top: .4rem; border-top: 2px solid #E2EAE7; }
.stButton > button, .stDownloadButton > button, .stLinkButton > a {
  border-radius: 12px; padding: .65rem 1.3rem; font-weight: 600; min-height: 3rem;
}
[data-testid="stSidebar"] { background: #EEF3F1; }
[data-testid="stExpander"] { border-radius: 12px; }
#MainMenu, footer { visibility: hidden; }
.passos { display: flex; flex-wrap: wrap; gap: .5rem; margin: .5rem 0 1rem 0; }
.passo { padding: .35rem .8rem; border-radius: 999px; background: #E9EEEC; color: #4a5a57; font-size: .9rem; }
.passo.ok { background: #2F6F6B; color: #fff; }
.passo.opcional { border: 1px dashed #9db3ae; background: transparent; }
</style>
""",
    unsafe_allow_html=True,
)

def _script_invisivel(html: str) -> None:
    """Roda um pequeno script no navegador, sem mostrar nada na tela."""
    if hasattr(st, "iframe"):
        st.iframe(html, height=1)
    else:  # Streamlit mais antigo
        import streamlit.components.v1 as components

        components.html(html, height=0)


def _instalavel_no_celular() -> None:
    """Liga o manifesto do app (ícone na tela inicial, tela cheia). Roda no navegador."""
    _script_invisivel(
        """<script>
const d = window.parent.document;
const meta = (n, c) => { if (!d.querySelector(`meta[name="${n}"]`)) { const m = d.createElement('meta'); m.name = n; m.content = c; d.head.appendChild(m); } };
if (!d.querySelector('link[rel="manifest"]')) {
  const l = d.createElement('link'); l.rel = 'manifest'; l.href = '/app/static/manifest.webmanifest'; d.head.appendChild(l);
  const a = d.createElement('link'); a.rel = 'apple-touch-icon'; a.href = '/app/static/icone-180.png'; d.head.appendChild(a);
}
meta('theme-color', '#2F6F6B'); meta('apple-mobile-web-app-capable', 'yes'); meta('mobile-web-app-capable', 'yes');
meta('apple-mobile-web-app-title', 'Sessão');
</script>"""
    )


_instalavel_no_celular()

def _passo(titulo: str, dica: str) -> None:
    st.header(titulo)
    st.caption(dica)


@st.cache_resource
def _limite_tentativas() -> acesso.LimiteTentativas:
    return acesso.LimiteTentativas()


def _exigir_senha() -> None:
    """No modo rede, nada aparece antes da senha."""
    if not acesso.exige_senha() or st.session_state.get("autenticado"):
        return
    st.title("🔒 Assistente de Sessão")
    if not acesso.senha_definida():
        if servidor.modo_servidor():
            st.error("O servidor ainda não tem senha. Defina ASSISTENTE_SENHA (8 caracteres ou mais) no arquivo .env e reinicie.")
        else:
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


if servidor.modo_servidor():
    try:
        servidor.garantir_senha()
    except ValueError:
        pass
    trabalhos.iniciar_worker()  # transcreve em segundo plano, mesmo com a página fechada

_exigir_senha()


def _pagina_gravar() -> None:
    """Página simples para gravar a sessão pelo celular. O áudio vai para o computador do analista."""
    st.title("🎙️ Gravar sessão")
    if servidor.modo_servidor():
        st.caption("O áudio vai para o servidor, é transcrito lá e apagado em seguida. Você pode fechar a página depois de enviar.")
    else:
        st.caption("O áudio é guardado no computador do analista. Depois ele transcreve pela tela principal.")
    st.markdown(
        "1. Deixe o celular **carregando** e com a **tela ligada** (travar a tela pode parar a gravação).\n"
        "2. Toque no microfone para começar. Toque no quadrado para terminar.\n"
        "3. Toque em **Enviar para o computador**."
    )
    _script_invisivel(
        """<script>
const p = window.parent;
async function ligar() { try { if (p.navigator.wakeLock && p.document.visibilityState === 'visible') { await p.navigator.wakeLock.request('screen'); } } catch (e) {} }
ligar(); p.document.addEventListener('visibilitychange', ligar);
</script>"""
    )
    audio = st.audio_input("Gravação", key="gravacao_celular")
    if audio is not None:
        st.audio(audio)
        if st.button("Enviar para o servidor" if servidor.modo_servidor() else "Enviar para o computador", type="primary"):
            try:
                if servidor.modo_servidor():
                    trabalhos.criar(audio.getvalue(), ".wav", servidor.whisper_padrao(), "auto")
                    st.success("Pronto! A gravação foi enviada e está sendo transcrita. Você já pode fechar esta página; o texto aparece na aba 2 · Áudio.")
                else:
                    g = gravacoes.salvar(audio.getvalue(), "wav")
                    st.success(f"Pronto! Gravação guardada no computador ({g.rotulo}). Você já pode fechar esta página.")
            except (ValueError, OSError) as e:
                st.error(f"Não consegui guardar: {e}")
    st.link_button("Voltar ao app", "/")


if st.query_params.get("modo") == "gravar":
    _pagina_gravar()
    st.stop()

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
        st.markdown(f"🎙️ **Página de gravação:** {est.url}/?modo=gravar")
        st.caption(
            "**Para ter o ícone na tela inicial:** no Android (Chrome), toque nos três pontinhos e em "
            "*Instalar app* ou *Adicionar à tela inicial*. No iPhone (Safari), toque em *Compartilhar* e em "
            "*Adicionar à Tela de Início*."
        )
    else:
        st.error(est.detalhe or "Não consegui consultar o Tailscale.")
    if st.button("Atualizar", key="atualizar_acesso"):
        _estado_tailscale.clear()
        st.rerun()


topo = st.container()
abas = st.tabs(["1 · Sessão", "2 · Áudio", "3 · Privacidade", "4 · Notas", "5 · Obras", "6 · Documentos", "7 · Memória", "⚙️ Ajustes"])

# ───────────────────────────── Barra lateral ─────────────────────────────
with abas[7]:
    st.header("Ajustes")
    st.caption("Normalmente você não precisa mexer aqui.")
    gpu = _gpu_disponivel()
    _plano = preparo.planejar(gpu)
    if servidor.modo_servidor():
        st.caption("Modo servidor: a transcrição roda no servidor, em segundo plano.")
    else:
        st.caption("Placa NVIDIA detectada ✅" if gpu else "Sem placa NVIDIA detectada: usando processador (mais lento).")

    modelo_whisper = st.selectbox(
        "Modelo de transcrição",
        ["large-v3", "medium", "small", "base"],
        index=["large-v3", "medium", "small", "base"].index(servidor.whisper_padrao() if servidor.modo_servidor() else _plano.whisper),
        help="large-v3 é o mais preciso; no processador, prefira small ou medium. O app já escolheu o que serve neste computador.",
    )
    dispositivo = st.selectbox("Dispositivo", ["auto", "cuda", "cpu"], index=0)
    vocabulario = st.text_area(
        "Termos para ajudar a transcrição (opcional)",
        placeholder="Ex.: transferência, associação livre, ato falho, nomes próprios recorrentes",
        height=80,
    )

    st.divider()
    EM_NUVEM = nuvem.configurada()  # servidor com chave da IA na nuvem: escrita por API, só texto anonimizado
    if EM_NUVEM:
        url_ollama = nuvem.NUVEM
        st.caption("☁️ A escrita dos documentos usa uma IA na nuvem, **sempre com o texto já anonimizado**.")
    else:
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

    if EM_NUVEM:
        modelo_llm = modelos_chat[0]
    elif modelos_chat:
        padrao = next((i for i, m in enumerate(modelos_chat) if llm.tem_modelo(_plano.llm, [m])), 0)
        modelo_llm = st.selectbox("Modelo de linguagem", modelos_chat, index=padrao)
    else:
        modelo_llm = st.text_input("Modelo de linguagem", _plano.llm)
    if EM_NUVEM:
        modelo_busca = llm.MODELO_BUSCA
    else:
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
    if servidor.modo_servidor():
        avisar_versao = False  # no servidor, quem atualiza é o administrador, não a usuária
    else:
        avisar_versao = st.checkbox(
            "Atualizar o app automaticamente",
            value=versao.avisar_ligado(),
            help="Ao abrir, o app consulta o GitHub e baixa só o código novo (poucos MB). "
            "Nenhum dado seu ou de pacientes é enviado.",
        )
        if avisar_versao != versao.avisar_ligado():
            versao.definir_avisar(avisar_versao)
    st.caption(f"Versão: {versao.versao_instalada() or 'desconhecida'}")
    termo = st.selectbox("Como chamar quem é atendido", ["paciente", "analisando"])
    incluir_aviso = st.checkbox("Incluir aviso de rascunho no Word", value=True)

    if not servidor.modo_servidor():
        st.divider()
        with st.expander("📱 Acesso pelo celular"):
            _painel_acesso()
    else:
        st.divider()
        st.markdown(f"🎙️ **Página para gravar pelo celular:** adicione `?modo=gravar` ao endereço deste site.")

with topo:
    # ───────────────────────────── Cabeçalho ─────────────────────────────
    @st.cache_data(ttl=6 * 3600, show_spinner=False)
    def _ultima_versao() -> str:
        return versao.versao_publicada()

    _nova = _ultima_versao() if avisar_versao else ""
    _ha_nova = bool(_nova and versao.e_mais_nova(_nova, atualizar.versao_em_uso() or versao.versao_instalada()))

    _t1, _t2 = st.columns([3, 1], vertical_alignment="center")
    _t1.title("🗂️ Assistente de Sessão")
    _clicou_atualizar = False if servidor.modo_servidor() else _t2.button(
        "🔄 Atualizar", type="primary" if _ha_nova else "secondary", use_container_width=True,
        help="Atualiza o app, instala as bibliotecas novas e atualiza os modelos. Seus dados não são mexidos.",
    )
    st.caption(
        "Do áudio da consulta ao rascunho dos seus documentos, em poucos passos. "
        + ("Funciona pelo navegador; o áudio é apagado do servidor logo após a transcrição." if servidor.modo_servidor() else "Tudo neste computador.")
    )

    if _clicou_atualizar:
        with st.status("Atualizando… pode demorar alguns minutos. Deixe esta janela aberta.", expanded=True) as _status:
            _barra = st.progress(0.0, text="Começando…")
            _modelos_em_uso = [m for m in {modelo_llm, modelo_busca} if m and llm.tem_modelo(m, modelos_disponiveis)]
            _res = atualizar.atualizar_tudo(
                url_ollama, _modelos_em_uso, lambda p, t: _barra.progress(min(p, 1.0), text=t)
            )
            _status.update(label="Atualização concluída" if not _res.erro else "Atualização concluída, com avisos",
                           state="complete", expanded=False)
        st.session_state["res_atualizacao"] = _res
        _ultima_versao.clear()

    _r = st.session_state.get("res_atualizacao")
    if _r is not None:
        with st.container(border=True):
            for _linha in _r.linhas:
                st.markdown(_linha)
            if _r.reiniciar:
                if os.environ.get("ASSISTENTE_REINICIAVEL") == "1":
                    st.write("Para usar a versão nova, o app precisa abrir de novo (leva alguns segundos).")
                    if st.button("Reiniciar o app agora", type="primary"):
                        st.write("Reiniciando… esta página volta sozinha.")
                        time.sleep(0.5)
                        os._exit(75)
                else:
                    st.write("Para usar a versão nova, **feche o app (a janela preta) e abra de novo**.")
    elif _ha_nova:
        st.info(f"🆕 Há uma versão nova do app ({_nova}). Clique em **Atualizar**.", icon="🔄")
    if servidor.modo_servidor():
        st.info(
            "**Privado:** o acesso é protegido por senha e HTTPS. O áudio é **apagado do servidor** assim que a "
            f"transcrição termina e o texto some sozinho em {trabalhos.retencao_dias():g} dias. "
            "Os rascunhos são um apoio: **você revisa e assina**.",
            icon="🔒",
        )
    else:
        st.info(
            "**Privado:** o áudio, o texto e os rascunhos **não saem deste computador**. "
            "Os rascunhos são um apoio: **você revisa e assina**. Depois de conferir, apague o áudio original.",
            icon="🔒",
        )


    def _preparo() -> bool:
        """Primeira abertura: mostra o que falta e prepara tudo com um clique. True se já dá para escrever."""
        lista = preparo.etapas(_plano, url_ollama)
        pendentes = [e for e in lista if not e.pronta()]
        essencial_ok = (not ollama_fora) and bool(modelos_chat)
        if not pendentes:
            return True
        if ollama_fora and not sys.platform == "win32":
            with st.container(border=True):
                st.subheader("Falta um programa: o Ollama")
                st.write("Ele é quem escreve os rascunhos, dentro do seu computador. Instale uma única vez.")
                st.write("1. Abra o **Terminal** e cole o comando abaixo (digite a senha do computador quando pedir):")
                st.code("curl -fsSL https://ollama.com/install.sh | sh", language="bash")
                st.write("2. Volte aqui e clique em **Verificar de novo**. Depois o app prepara o resto sozinho.")
                st.button("Verificar de novo", type="primary")
            return False
        with st.container(border=True):
            st.subheader("Primeira abertura: vamos preparar o computador")
            st.write(
                "Falta baixar alguns programas e modelos. **É só uma vez** e precisa de internet. "
                "Pode demorar (de 20 a 40 minutos, conforme a internet). Deixe esta janela aberta."
            )
            st.caption(_plano.resumo() + " Escolhi os tamanhos que servem bem para ele.")
            if _plano.aviso:
                st.warning(_plano.aviso, icon="⚠️")
            for e in lista:
                pronta_ = e.pronta()
                st.markdown(f"{'✅' if pronta_ else '⬜'} {e.nome}" + ("" if pronta_ else f" · {e.detalhe}"))
            if st.button("Preparar tudo", type="primary"):
                barra = st.progress(0.0, text="Começando…")
                try:
                    preparo.executar_todas(lista, lambda p, t: barra.progress(min(p, 1.0), text=t), url_ollama)
                except preparo.ErroPreparo as e:
                    barra.empty()
                    st.error(f"{e}")
                    st.caption("Confira a internet e clique em **Preparar tudo** de novo: o que já foi baixado não se perde.")
                else:
                    st.rerun()
            if ollama_fora:
                st.link_button("Prefiro baixar o Ollama eu mesmo", "https://ollama.com/download")
                st.button("Verificar de novo")
        return essencial_ok

    if servidor.modo_servidor():
        _pronto = EM_NUVEM and bool(modelos_chat)
        if not _pronto:
            st.info("A escrita dos rascunhos ainda não está ligada neste servidor (falta a chave da IA, ANTHROPIC_API_KEY). "
                    "Já dá para enviar o áudio, transcrever, anonimizar e conferir o texto.", icon="🛠️")
    else:
        _pronto = _preparo()


def _ctx_nuvem():
    """Na nuvem, declara os nomes da sessão; qualquer envio é conferido contra eles. Local: não faz nada."""
    from contextlib import nullcontext

    if not EM_NUVEM:
        return nullcontext()
    return nuvem.com_anonimizacao(anonymize.linhas(nomes_paciente), anonymize.linhas(outros_nomes), termo)


def _seguro(texto: str) -> str:
    return nuvem.anonimizar_para_envio(texto) if EM_NUVEM else texto


with abas[0]:
    # ───────────────────────────── 1. Dados da sessão ─────────────────────────────
    _passo("1. Quem e quando", "Use um código no lugar do nome (ex.: P-014). Assim o nome nunca fica gravado.")
    c1, c2, c3, c4 = st.columns(4)
    codigo = c1.text_input("Código do " + termo, key="campo_codigo", placeholder="Ex.: P-014 (não use o nome)")
    sessao_num = c2.text_input("Sessão nº", key="campo_sessao")
    data_sessao = c3.date_input("Data", value=date.today(), format="DD/MM/YYYY", key="campo_data")
    duracao = c4.text_input("Duração", key="duracao", placeholder="preenche após transcrever")

    with st.expander("🧪 Paciente piloto (exemplo inventado, para testar o app)"):
        st.caption(
            "Uma pessoa e uma história **inventadas**. Preenche todos os campos e guarda 3 sessões anteriores na "
            f"memória (código **{piloto.CODIGO}**). Serve para o analista conhecer cada recurso sem usar dados reais."
        )
        st.button("Preencher com o paciente piloto", type="primary", on_click=piloto.preencher_estado, args=(st.session_state,))
        if st.button("Adicionar a obra de exemplo à biblioteca", disabled=not (modelos_disponiveis and llm.tem_modelo(modelo_busca, modelos_disponiveis))):
            barra_p = st.progress(0.0, text="Indexando a obra de exemplo…")
            try:
                piloto.adicionar_obra(modelo_busca, url_ollama, lambda p, t: barra_p.progress(min(p, 1.0), text=t))
                st.success("Obra de exemplo adicionada (aba 5 · Obras).")
            except (biblioteca.ErroBiblioteca, llm.ErroModelo, llm.ErroPrivacidade) as e:
                st.error(str(e))
            barra_p.empty()
        if st.button("Remover o piloto (memória e obra de exemplo)"):
            piloto.remover_tudo()
            st.rerun()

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


with abas[1]:
    # ───────────────────────────── 2. Áudio ─────────────────────────────
    _passo("2. Gravação da sessão", "Escolha o arquivo de áudio. A transcrição leva alguns minutos; você pode corrigir o texto depois.")

    @st.fragment(run_every=4)
    def _fila_servidor(modelo: str, disp: str, vocab: str) -> None:
        """Lista as transcrições do servidor; atualiza sozinha enquanto houver alguma em andamento."""
        itens = trabalhos.listar()
        if not itens:
            st.caption("Nenhum áudio enviado ainda.")
            return
        with st.container(border=True):
            st.markdown("🕐 **Transcrições no servidor**")
            for t in itens[:8]:
                a, b, c = st.columns([3, 3, 2], vertical_alignment="center")
                a.write(f"{t.rotulo}" + (f" · {t.duracao}" if t.duracao else ""))
                if t.estado == trabalhos.PRONTO:
                    b.write("✅ Pronta")
                    if c.button("Usar este texto", key=f"usar_{t.id}", type="primary"):
                        st.session_state["transcricao"] = trabalhos.texto(t)
                        st.session_state["duracao"] = t.duracao
                        st.session_state.pop("transcricao_anon", None)
                        st.session_state.pop("relatorio_anon", None)
                        st.rerun(scope="app")
                elif t.estado == trabalhos.ERRO:
                    b.write(f"⚠️ Falhou: {t.erro}")
                else:
                    b.progress(t.progresso, text="Na fila…" if t.estado == trabalhos.NA_FILA else f"Transcrevendo… {int(t.progresso * 100)}%")
                if t.estado in (trabalhos.PRONTO, trabalhos.ERRO) and c.button("Apagar", key=f"apagar_{t.id}"):
                    trabalhos.apagar(t)
                    st.rerun()

    def _transcrever_arquivo(caminho: str, apagar_depois: bool) -> None:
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
            return
        finally:
            if apagar_depois:
                try:
                    os.remove(caminho)
                except OSError:
                    pass


    if servidor.modo_servidor():
        _fila_servidor(modelo_whisper, dispositivo, vocabulario)
    recebidas = [] if servidor.modo_servidor() else gravacoes.listar()
    if recebidas:
        with st.container(border=True):
            st.markdown("📱 **Gravações recebidas do celular**")
            escolhida = st.selectbox("Escolha a gravação", recebidas, format_func=lambda g: g.rotulo)
            apagar_apos = st.checkbox("Apagar a gravação do computador depois de transcrever", value=True)
            r1, r2 = st.columns(2)
            if r1.button("Transcrever esta gravação", type="primary"):
                _transcrever_arquivo(str(escolhida.caminho), apagar_apos)
            if r2.button("Apagar esta gravação"):
                gravacoes.apagar(escolhida.caminho)
                st.rerun()

    arquivo = st.file_uploader("Ou escolha um arquivo de áudio do computador", type=TIPOS_AUDIO)
    if servidor.modo_servidor():
        if st.button("Enviar para transcrever", type="primary", disabled=arquivo is None):
            trabalhos.criar(arquivo.getvalue(), Path(arquivo.name).suffix or ".audio", modelo_whisper, dispositivo, vocabulario)
            st.success("Áudio enviado! Pode fechar a página: a transcrição continua no servidor e aparece na lista acima.")
            st.rerun()
    elif st.button("Transcrever o arquivo", type="primary", disabled=arquivo is None):
        sufixo = Path(arquivo.name).suffix or ".audio"
        with tempfile.NamedTemporaryFile(delete=False, suffix=sufixo) as f:
            f.write(arquivo.getbuffer())
            caminho = f.name
        _transcrever_arquivo(caminho, True)  # a cópia temporária é apagada sempre

    st.text_area(
        "Transcrição (editável; os tempos entre colchetes servem para citar trechos)",
        key="transcricao",
        height=300,
        placeholder="A transcrição aparece aqui. Você também pode colar um texto.",
    )


with abas[2]:
    # ───────────────────────────── 3. Anonimização ─────────────────────────────
    _passo("3. Proteger as identidades", "Escreva os nomes que aparecem na conversa. O app troca por etiquetas como [PACIENTE]. Leia o resultado antes de seguir.")
    a1, a2 = st.columns(2)
    nomes_paciente = a1.text_area(
        f"Nome e apelidos do {termo} (um por linha)",
        key="campo_nomes_paciente",
        height=110,
        help=f"Viram [{termo.upper()}].",
    )
    outros_nomes = a2.text_area(
        "Outras pessoas, lugares e instituições (um por linha)",
        key="campo_outros_nomes",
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


with abas[3]:
    # ───────────────────────────── 4. Notas ─────────────────────────────
    _passo("4. Suas anotações (opcional)", "O que você percebeu na sessão. As suas anotações valem mais do que a transcrição.")
    notas = st.text_area(
        "Impressões, associações, o que chamou sua atenção (têm prioridade sobre a transcrição)",
        key="campo_notas",
        height=140,
    )

    fonte = st.session_state.get("transcricao_anon") or st.session_state.get("transcricao", "")


with abas[4]:
    # ───────────────────────────── 5. Sugestões das obras ─────────────────────────────
    _passo("5. Ideias das suas obras (opcional)", "O app procura, nos livros que você cadastrou, trechos que conversam com a sessão.")
    st.caption("As citações vêm **copiadas do livro** (nunca escritas pela IA) e você decide quais entram no documento.")


    def _painel_biblioteca() -> None:
        if EM_NUVEM:
            st.info("A busca nas obras ainda não está disponível no servidor. Ela volta numa próxima etapa.", icon="🛠️")
            return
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
            aviso_ = " · 🔎 lida por OCR (confira as citações)" if o.ocr else ""
            aviso_ += "" if o.modelo_emb == modelo_busca else f" ⚠️ indexada com outro modelo ({o.modelo_emb}); remova e adicione de novo"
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
    if st.button("Buscar sugestões nas obras", disabled=not (fonte.strip() and obras) or EM_NUVEM):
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


with abas[5]:
    # ───────────────────────────── 6. Rascunhos ─────────────────────────────
    _passo("6. Documentos", "Escolha o que quer gerar. Cada um vira um rascunho que você edita e baixa em Word.")
    escolhidos = st.multiselect(
        "Documentos a gerar",
        options=list(draft.DOCUMENTOS),
        default=draft.PADRAO,
        format_func=draft.DOCUMENTOS.get,
    )
    if EM_NUVEM and fonte and not st.session_state.get("transcricao_anon"):
        st.warning("Aplique a anonimização na aba 3 antes de gerar: na nuvem, só texto anonimizado é enviado.", icon="🔒")
    elif fonte and not st.session_state.get("transcricao_anon"):
        st.caption("⚠️ Usando a transcrição SEM anonimização (o modelo roda localmente, mas o rascunho pode conter nomes).")
    if aceitas:
        st.caption(f"{len(aceitas)} referência(s) aceita(s) vão para o relato de supervisão.")

    finalidade = ""
    if "laudo" in escolhidos:
        finalidade = st.text_input(
            "Para que serve o laudo e para quem? (aparece no documento)",
            key="campo_finalidade",
            placeholder="Ex.: Solicitação de escola; ou: Encaminhamento a psiquiatra",
        )
    if {"evolucao", "laudo"} & set(escolhidos) and not (usar_historico and sessoes_anteriores):
        st.caption(
            "💡 A evolução e o laudo ficam bem melhores com sessões anteriores guardadas na memória (veja a seção 7, no fim da página)."
        )

    if st.button("Gerar rascunhos", type="primary", disabled=not (fonte.strip() and escolhidos and _pronto and (st.session_state.get("transcricao_anon") or not EM_NUVEM))):
        meta = draft.Meta(
            codigo=codigo,
            sessao=sessao_num,
            data=data_sessao.strftime("%d/%m/%Y"),
            duracao=st.session_state.get("duracao", ""),
            termo=termo,
            finalidade=finalidade,
        )
        if EM_NUVEM:
            with _ctx_nuvem():
                meta.finalidade = _seguro(finalidade)
        for tipo in escolhidos:
            try:
                with st.status(f"{draft.DOCUMENTOS[tipo]}…", expanded=True) as status, _ctx_nuvem():
                    caixa = st.empty()
                    with caixa.container():
                        texto = st.write_stream(
                            draft.gerar_stream(
                                tipo, fonte, _seguro(notas), meta, modelo_llm,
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



with abas[6]:
    # ───────────────────────────── 7. Memória do paciente ─────────────────────────────
    _passo(f"7. Memória do {termo}", "Guarda um resumo curto de cada sessão, para dar continuidade nas próximas.")
    st.caption(
        "Guarda só um **resumo curto**, feito a partir do texto anonimizado. Não guarda áudio nem transcrição, "
        "e você pode apagar quando quiser."
    )
    anon_ok = bool(st.session_state.get("transcricao_anon"))
    if not codigo.strip():
        st.info(f"Preencha o código do {termo} na seção 1 para usar a memória.")
    else:
        if not anon_ok:
            st.warning("Aplique a anonimização (seção 3) antes de salvar na memória.", icon="⚠️")
        if st.button("Propor resumo da sessão", disabled=not (anon_ok and modelo_llm)):
            try:
                with st.spinner("Escrevendo o resumo…"), _ctx_nuvem():
                    st.session_state["resumo_memoria"] = pacientes.gerar_resumo(
                        st.session_state["transcricao_anon"], _seguro(notas), modelo_llm,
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
