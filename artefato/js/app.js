/* Assistente de Sessão (artefato): interface e ligação com os recursos da plataforma
   (sample = Claude, db = dados da pessoa, downloads = Word). A lógica pura está em nucleo.js. */
(function () {
  'use strict';
  const N = window.Nucleo, D = window.DADOS;
  const $ = (id) => document.getElementById(id);
  const TIPOS = { prontuario: 'Prontuário', supervisao: 'Relato para supervisão', evolucao: 'Evolução do acompanhamento', laudo: 'Laudo', analise: 'Análise com as obras' };
  const ARQ = { prontuario: 'Prontuario', supervisao: 'Supervisao', evolucao: 'Evolucao', laudo: 'Laudo', analise: 'Analise' };
  const PADRAO = ['prontuario', 'supervisao'];
  const hojeISO = () => { const d = new Date(); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); };

  /* ───────────── estado ───────────── */
  const S = {
    aba: 'sessao', codigo: '', sessao: '', data: hojeISO(), duracao: '', transcricao: '', nomes: '', outros: '', anon: '', anonDe: '', contagem: {},
    notas: '', finalidade: '', termo: 'paciente', aviso: '1', qualidade: 'default', hist: '1', docsSel: PADRAO.slice(), docs: {}, sug: [], aceitas: {}, resumo: '', modeloTipo: 'prontuario',
  };
  const svc = { sample: null, db: null, downloads: null, user: null, uid: null };
  let dadosOk = false, obras = [], memoria = [], modelos = {}, indice = null, pend = [];
  let ctlBusca = null, ctlDocs = null;

  /* ───────────── utilitários de tela ───────────── */
  function el(tag, attrs, ...filhos) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === 'class') e.className = v; else if (k.startsWith('on')) e.addEventListener(k.slice(2).toLowerCase(), v); else if (v !== false && v !== null && v !== undefined) e.setAttribute(k, v === true ? '' : v);
    }
    for (const f of filhos.flat()) if (f !== null && f !== undefined && f !== false) e.append(f.nodeType ? f : document.createTextNode(String(f)));
    return e;
  }
  function aviso(id, tipo, texto) { const n = $(id); if (!n) return; n.className = 'aviso' + (texto ? ' ' + tipo : ''); n.textContent = texto || ''; }
  function chip(qual, estado, texto) { const n = $('chip-' + qual); n.className = 'chip' + (estado === 'off' ? ' off' : estado === 'espera' ? ' espera' : ''); n.textContent = texto; }
  const dataBR = (iso) => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ''); return m ? m[3] + '/' + m[2] + '/' + m[1] : (iso || ''); };
  const slug = (c) => (c || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60);
  const nomesP = () => N.linhas(S.nomes), nomesO = () => N.linhas(S.outros);
  const seguro = (t) => N.anonimizar(t || '', nomesP(), nomesO(), S.termo).texto;

  const abortou = (e) => !!e && (e.name === 'AbortError' || ['cancelled', 'aborted', 'abort'].includes(e.code));
  function msgSample(e) {
    const c = abortou(e) ? 'cancelled' : e && e.code;
    return ({
      not_granted: 'Você não autorizou o uso do Claude nesta página. Clique em “Gerar” de novo e aceite o pedido.',
      rate_limited: e && e.reason === 'usage_limit' ? 'O limite de uso do Claude da sua conta acabou por agora. Tente de novo mais tarde.' : 'Muitos pedidos em pouco tempo. Espere um instante e tente de novo.',
      session_expired: 'Sua sessão no Claude expirou. Entre de novo na sua conta e recarregue a página.',
      sampling_disabled: 'O Claude não está disponível para esta conta ou organização.',
      refused: 'O Claude recusou este pedido. Revise o texto e tente de novo.',
      empty_completion: 'O Claude não devolveu texto. Tente de novo.',
      prompt_too_large: 'O texto é grande demais para um pedido só. Divida a sessão em partes.',
      invalid_json: 'A resposta veio num formato que não consegui ler. Tente de novo.',
      cancelled: 'Interrompido.',
    })[c] || 'O Claude não respondeu agora (' + (c || 'erro') + '). Tente de novo.';
  }
  function msgDb(e) {
    const c = e && e.code;
    if (c === 'quota_exceeded') return 'O espaço da sua conta está cheio. Remova obras ou sessões antigas.';
    if (c === 'invalid_argument') return 'Não consegui gravar. Para guardar obras e memória, quem compartilhou a página precisa convidar você como Editora.';
    return 'Não consegui acessar seus dados agora' + (c ? ' (' + c + ')' : '') + '.';
  }

  /* ───────────── abas e campos ───────────── */
  function abrirAba(nome) {
    S.aba = nome;
    document.querySelectorAll('.aba').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.aba === nome)));
    document.querySelectorAll('.painel').forEach((p) => { p.hidden = p.id !== 'p-' + nome; });
    if (nome === 'memoria') renderMemoria();
    if (nome === 'obras') renderObras();
  }
  const CAMPOS = { 'f-codigo': 'codigo', 'f-sessao': 'sessao', 'f-data': 'data', 'f-duracao': 'duracao', 'f-transcricao': 'transcricao', 'f-nomes': 'nomes', 'f-outros': 'outros', 'f-anon': 'anon', 'f-notas': 'notas', 'f-finalidade': 'finalidade', 'f-resumo': 'resumo', 'f-termo': 'termo', 'f-aviso': 'aviso', 'f-qualidade': 'qualidade', 'f-hist': 'hist' };
  function sincronizarCampos() {
    for (const [id, k] of Object.entries(CAMPOS)) { const n = $(id); if (n && n.value !== String(S[k])) n.value = S[k]; }
    document.querySelectorAll('.rot-termo').forEach((n) => { n.textContent = S.termo; });
    $('bloco-anon').hidden = !S.anon && !S.anonDe;
    const velho = S.anonDe && S.anonDe !== S.transcricao;
    $('c-anon').textContent = velho ? '⚠️ O texto original mudou desde a anonimização. Aplique de novo.' : (S.anonDe ? Object.entries(S.contagem).map(([k, v]) => k + ': ' + v).join(' · ') || 'Nenhuma substituição feita.' : '');
    $('c-transcricao').textContent = S.transcricao ? N.contarPalavras(S.transcricao) + ' palavras' : '';
    $('b-salvar-mem').disabled = !S.resumo.trim() || !dadosOk || !S.codigo.trim();
  }
  let tCfg = null;
  function ligarCampos() {
    for (const [id, k] of Object.entries(CAMPOS)) {
      $(id).addEventListener('input', () => {
        S[k] = $(id).value;
        if (['termo', 'aviso', 'qualidade', 'hist'].includes(k)) { clearTimeout(tCfg); tCfg = setTimeout(salvarCfg, 800); }
        if (k === 'codigo') { renderMemoria(); }
        sincronizarCampos(); renderDocsSel();
      });
    }
    document.querySelectorAll('.aba').forEach((b) => b.addEventListener('click', () => abrirAba(b.dataset.aba)));
    $('n-sug').addEventListener('input', () => { $('n-sug-v').textContent = $('n-sug').value; });
    $('b-anonimizar').addEventListener('click', aplicarAnonimizacao);
    $('f-obras').addEventListener('change', escolherObras);
    $('b-add-obras').addEventListener('click', adicionarObras);
    $('b-buscar').addEventListener('click', buscarNasObras);
    $('b-buscar-parar').addEventListener('click', () => ctlBusca && ctlBusca.abort());
    $('b-gerar').addEventListener('click', gerarDocumentos);
    $('b-gerar-parar').addEventListener('click', () => ctlDocs && ctlDocs.abort());
    $('b-resumo').addEventListener('click', proporResumo);
    $('b-salvar-mem').addEventListener('click', salvarMemoria);
    $('b-apagar-paciente').addEventListener('click', apagarPaciente);
    $('b-piloto').addEventListener('click', carregarPiloto);
    $('b-piloto-sair').addEventListener('click', removerPiloto);
    $('m-tipo').addEventListener('change', () => { S.modeloTipo = $('m-tipo').value; renderModelo(); });
    $('b-m-salvar').addEventListener('click', salvarModelo);
    $('b-m-restaurar').addEventListener('click', restaurarModelo);
    $('b-exportar').addEventListener('click', exportarCopia);
    $('f-importar').addEventListener('change', importarCopia);
  }

  /* ───────────── dados (db) ───────────── */
  const base = () => svc.db.doc('data/users/' + svc.uid + '/cfg');
  const sub = (n) => base().collection(n);
  async function carregarDados() {
    try {
      const [cf, ob, me, mo] = await Promise.all([base().get(), sub('obras').get(), sub('memoria').get(), sub('modelos').get()]);
      if (cf.exists) { const d = Object.assign({}, cf.data()); for (const k of ['termo', 'aviso', 'qualidade', 'hist']) if (d[k]) S[k] = d[k]; }
      obras = ob.docs.map((d) => Object.assign({ id: d.id }, d.data()));
      memoria = me.docs.map((d) => Object.assign({ id: d.id }, d.data()));
      modelos = {}; mo.docs.forEach((d) => { modelos[d.id] = d.data().texto; });
      dadosOk = true; chip('dados', 'ok', 'Seus dados: guardados na sua conta');
    } catch (e) { dadosOk = false; chip('dados', 'off', 'Seus dados: indisponíveis'); aviso('aviso-obras', 'alerta', msgDb(e)); }
    renderTudo();
  }
  async function salvarCfg() {
    if (!dadosOk) return;
    try { await base().set({ termo: S.termo, aviso: S.aviso, qualidade: S.qualidade, hist: S.hist }); } catch (e) { /* preferências são opcionais */ }
  }

  /* ───────────── gravação por voz (transcrição do navegador) ───────────── */
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const G = { rec: null, ativo: false, inicio: 0, ultimoMarco: -999, parcial: '', base: '', tick: null, falhas: 0, trava: null, ultimaFala: 0, pausas: 0 };
  const mmss = (ms) => { const t = Math.floor(ms / 1000); return String(Math.floor(t / 60)).padStart(2, '0') + ':' + String(t % 60).padStart(2, '0'); };
  function gravarEstado(txt) { $('c-gravar').textContent = txt || ''; }
  function mostrarTexto() {
    const ta = $('f-transcricao');
    ta.value = G.base + G.parcial; S.transcricao = ta.value; ta.scrollTop = ta.scrollHeight; sincronizarCampos();
  }
  function iniciarGravacao() {
    if (!SR) return;
    const r = new SR(); r.lang = 'pt-BR'; r.continuous = true; r.interimResults = true;
    r.onresult = (ev) => {
      G.falhas = 0; G.ultimaFala = Date.now();
      let parcial = '';
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const txt = ev.results[i][0].transcript.trim();
        if (ev.results[i].isFinal) {
          const agora = Date.now() - G.inicio, marca = agora - G.ultimoMarco >= 45000;
          if (marca) G.ultimoMarco = agora;
          G.base += (G.base && !/\s$/.test(G.base) ? (marca ? '\n' : ' ') : '') + (marca ? '[' + mmss(agora) + '] ' : '') + txt;
        } else parcial += (parcial ? ' ' : '') + txt;
      }
      G.parcial = parcial ? (G.base ? ' ' : '') + parcial : ''; mostrarTexto();
    };
    r.onerror = (e) => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { G.ativo = false; gravarEstado('Sem permissão para o microfone ou para a transcrição por voz. Digite ou cole o texto.'); }
      else if (e.error === 'audio-capture') { G.ativo = false; gravarEstado('Não encontrei um microfone neste aparelho.'); }
      else if (e.error === 'network') { G.falhas++; }
    };
    r.onend = () => {
      G.base += G.parcial.trim() ? G.parcial : ''; G.parcial = ''; mostrarTexto();
      if (G.ativo) {
        G.pausas++;
        if (G.falhas >= 8) { pararGravacao(); gravarEstado('A transcrição parou (sem conexão com o serviço de voz?). O que já foi transcrito foi mantido. Clique em gravar para continuar.'); return; }
        const espera = Math.min(4000, 150 + G.falhas * 500); G.falhas++;
        setTimeout(() => { if (G.ativo) { try { r.start(); } catch (_) { try { iniciarGravacao(); } catch (e) { pararGravacao(); } } } }, espera);
        return;
      }
      pararGravacao();
    };
    G.rec = r; r.start();
  }
  function alternarGravacao() {
    if (G.ativo) { pararGravacao(); return; }
    const ta = $('f-transcricao');
    G.base = ta.value ? ta.value.replace(/\s+$/, '') + '\n' : ''; G.parcial = ''; G.falhas = 0; G.pausas = 0; G.ultimaFala = Date.now();
    const m = /\[(\d+):(\d{2})\]\s*[^\[]*$/.exec(G.base);
    G.inicio = Date.now() - (m ? (Number(m[1]) * 60 + Number(m[2])) * 1000 + 1000 : 0); G.ultimoMarco = m ? (Date.now() - G.inicio) : -999;
    G.ativo = true; $('b-gravar').textContent = '⏹ Parar gravação'; $('b-gravar').classList.add('principal');
    clearInterval(G.tick); G.tick = setInterval(() => { const calado = Date.now() - G.ultimaFala > 90000; gravarEstado('● Gravando… ' + mmss(Date.now() - G.inicio) + (document.hidden ? ' · ⚠️ página fora da tela, a transcrição pode parar' : '') + (calado ? ' · sem fala há mais de 1 min (o microfone está captando?)' : '')); }, 500);
    try { iniciarGravacao(); } catch (e) { pararGravacao(); gravarEstado('Não consegui iniciar a gravação.'); return; }
    window.addEventListener('beforeunload', avisarSaida);
    pedirTela();
  }
  function pedirTela() { try { navigator.wakeLock && navigator.wakeLock.request('screen').then((w) => { G.trava = w; }).catch(() => {}); } catch (_) { /* opcional */ } }
  function avisarSaida(e) { if (G.ativo) { e.preventDefault(); e.returnValue = ''; } }
  function aoMudarVisibilidade() { if (G.ativo && !document.hidden && !G.trava) pedirTela(); }
  function pararGravacao() {
    const eraAtivo = G.ativo; G.ativo = false; clearInterval(G.tick); window.removeEventListener('beforeunload', avisarSaida);
    try { G.trava && G.trava.release(); } catch (_) { /* já liberada */ } G.trava = null;
    try { G.rec && G.rec.stop(); } catch (_) { /* já parou */ }
    $('b-gravar').textContent = '🎙️ Gravar e transcrever'; $('b-gravar').classList.remove('principal');
    if (eraAtivo) gravarEstado('Gravação encerrada. Confira o texto antes de seguir.');
  }
  function ligarGravacao() {
    if (!SR) return;
    $('bloco-gravar').hidden = false; $('dica-gravar').hidden = false;
    $('b-gravar').addEventListener('click', alternarGravacao);
    document.addEventListener('visibilitychange', aoMudarVisibilidade);
  }

  /* ───────────── anonimização ───────────── */
  function aplicarAnonimizacao() {
    if (!S.transcricao.trim()) { $('c-anon').textContent = 'Cole o texto da sessão primeiro.'; return; }
    const r = N.anonimizar(S.transcricao, nomesP(), nomesO(), S.termo);
    S.anon = r.texto; S.anonDe = S.transcricao; S.contagem = r.contagem;
    sincronizarCampos();
  }

  /* ───────────── obras: leitura de arquivos ───────────── */
  function paginasVirtuais(texto, porPagina) {
    porPagina = porPagina || 400;
    const ps = texto.split(/\s+/).filter(Boolean), out = [];
    for (let i = 0, n = 1; i < ps.length; i += porPagina, n++) out.push({ p: n, texto: ps.slice(i, i + porPagina).join(' ') });
    return out;
  }
  async function lerPdf(buf) {
    const lib = window.pdfjsLib;
    if (!lib) throw new Error('O leitor de PDF não carregou. Recarregue a página.');
    lib.GlobalWorkerOptions.workerSrc = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
    const pdf = await lib.getDocument({ data: new Uint8Array(buf) }).promise;
    const paginas = []; let chars = 0;
    for (let i = 1; i <= pdf.numPages; i++) {
      const pg = await pdf.getPage(i), tc = await pg.getTextContent();
      let s = ''; for (const it of tc.items) s += it.str + (it.hasEOL ? '\n' : ' ');
      chars += s.length; paginas.push({ p: i, texto: s });
      if (i % 10 === 0) $('prog-obras').textContent = 'Lendo o PDF… página ' + i + ' de ' + pdf.numPages;
    }
    if (chars < 80 * pdf.numPages) throw new Error('Este PDF parece digitalizado (as páginas são imagens, sem texto). Use uma versão com texto pesquisável (OCR) e adicione de novo.');
    return { paginas, unidade: 'p.' };
  }
  async function lerEpub(buf) {
    const z = await JSZip.loadAsync(buf);
    const cont = await z.file('META-INF/container.xml').async('string');
    const opfPath = /full-path="([^"]+)"/.exec(cont)[1];
    const opf = new DOMParser().parseFromString(await z.file(opfPath).async('string'), 'application/xml');
    const dir = opfPath.includes('/') ? opfPath.slice(0, opfPath.lastIndexOf('/') + 1) : '';
    const mani = new Map(); opf.querySelectorAll('manifest > item').forEach((i) => mani.set(i.getAttribute('id'), i.getAttribute('href')));
    const paginas = []; let n = 0;
    for (const ir of opf.querySelectorAll('spine > itemref')) {
      const href = mani.get(ir.getAttribute('idref')); if (!href) continue;
      const f = z.file(decodeURIComponent(dir + href)) || z.file(dir + href); if (!f) continue;
      const doc = new DOMParser().parseFromString(await f.async('string'), 'text/html');
      const texto = (doc.body ? doc.body.textContent : '').replace(/\s+/g, ' ').trim();
      if (texto.length > 40) paginas.push({ p: ++n, texto });
    }
    if (!paginas.length) throw new Error('Não encontrei texto neste EPUB.');
    return { paginas, unidade: 'seç.' };
  }
  async function lerDocx(buf) {
    const z = await JSZip.loadAsync(buf);
    const xml = new DOMParser().parseFromString(await z.file('word/document.xml').async('string'), 'application/xml');
    const linhas = [];
    xml.getElementsByTagNameNS('*', 'p').forEach((p) => { let s = ''; p.getElementsByTagNameNS('*', 't').forEach((t) => { s += t.textContent; }); if (s.trim()) linhas.push(s); });
    return { paginas: paginasVirtuais(linhas.join('\n')), unidade: 'trecho' };
  }
  async function lerArquivo(file) {
    const nome = file.name.toLowerCase(), buf = await file.arrayBuffer();
    if (nome.endsWith('.pdf')) return lerPdf(buf);
    if (nome.endsWith('.epub')) return lerEpub(buf);
    if (nome.endsWith('.docx')) return lerDocx(buf);
    return { paginas: paginasVirtuais(new TextDecoder('utf-8').decode(buf)), unidade: 'trecho' };
  }

  function escolherObras() {
    pend = Array.from($('f-obras').files || []).map((f) => ({ file: f, titulo: f.name.replace(/\.[^.]+$/, ''), autor: '', lente: '' }));
    renderPendentes();
  }
  function renderPendentes() {
    const box = $('pend-obras'); box.replaceChildren();
    pend.forEach((p) => {
      const campo = (rot, k, ph) => el('label', {}, rot, el('input', { value: p[k], placeholder: ph || '', onInput: (e) => { p[k] = e.target.value; } }));
      box.append(el('div', { class: 'pend' }, campo('Título', 'titulo'), campo('Autor', 'autor'), campo('Lente (escola/autor)', 'lente', 'Ex.: Klein, Winnicott'), el('div', { class: 'arq' }, p.file.name + ' · ' + (p.file.size / 1e6).toFixed(1) + ' MB')));
    });
    $('b-add-obras').hidden = !pend.length;
  }
  async function adicionarObras() {
    if (!dadosOk) { aviso('aviso-obras', 'alerta', 'Seus dados não estão disponíveis, então não dá para guardar obras. Veja o aviso no topo da página.'); return; }
    $('b-add-obras').disabled = true; aviso('aviso-obras', 'info', '');
    const feitos = [], falhas = [];
    for (const p of pend) {
      let gravados = [];
      try {
        $('prog-obras').textContent = 'Lendo ' + p.file.name + '…';
        const { paginas, unidade } = await lerArquivo(p.file);
        const pass = N.segmentarPassagens(paginas);
        if (!pass.length) throw new Error('Não encontrei texto neste arquivo.');
        const blocos = N.empacotar(pass), id = 'o' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
        for (let k = 0; k < blocos.length; k++) {
          $('prog-obras').textContent = p.file.name + ': guardando ' + (k + 1) + ' de ' + blocos.length + '…';
          const ref = sub('trechos').doc(id + '_' + k); gravados.push(ref);
          await ref.set({ obra: id, k, ps: blocos[k] });
        }
        const meta = { titulo: p.titulo || p.file.name, autor: p.autor, lente: p.lente || p.autor, unidade, nTrechos: pass.length, nBlocos: blocos.length, criada: new Date().toISOString() };
        await sub('obras').doc(id).set(meta);
        obras.push(Object.assign({ id }, meta)); feitos.push(p.file.name);
      } catch (e) {
        for (const r of gravados) { try { await r.delete(); } catch (_) { /* limpeza */ } }
        falhas.push(p.file.name + ': ' + (e && e.message && !e.code ? e.message : msgDb(e)));
      }
    }
    indice = null; pend = []; $('f-obras').value = ''; renderPendentes(); renderObras();
    $('prog-obras').textContent = '';
    aviso('aviso-obras', falhas.length ? 'alerta' : 'ok', (feitos.length ? feitos.length + ' obra(s) adicionada(s). ' : '') + falhas.join(' · '));
    $('b-add-obras').disabled = false;
  }
  async function removerObra(o) {
    try {
      for (let k = 0; k < (o.nBlocos || 0); k++) await sub('trechos').doc(o.id + '_' + k).delete();
      await sub('obras').doc(o.id).delete();
      obras = obras.filter((x) => x.id !== o.id); indice = null; renderObras();
    } catch (e) { aviso('aviso-obras', 'alerta', msgDb(e)); }
  }
  function renderObras() {
    const box = $('lista-obras'); box.replaceChildren();
    if (!dadosOk) { aviso('aviso-obras', 'alerta', 'Para guardar obras, a página precisa acessar seus dados. Se aparecer “indisponíveis” no topo, peça a quem compartilhou a página que convide você como Editora.'); }
    else if (!obras.length) aviso('aviso-obras', 'info', 'Sua biblioteca está vazia. Adicione livros e artigos para a análise usar como referência.');
    else aviso('aviso-obras', '', '');
    for (const o of obras) {
      box.append(el('div', { class: 'item' }, el('div', {}, el('div', { class: 't' }, o.titulo), el('div', { class: 'm' }, [o.autor || 'autor não informado', 'lente: ' + (o.lente || '—'), o.nTrechos + ' trechos'].join(' · '))),
        el('button', { class: 'b leve', onClick: () => removerObra(o) }, 'Remover')));
    }
  }
  async function carregarIndice() {
    if (indice) return indice;
    const snap = await sub('trechos').get(), ids = new Set(obras.map((o) => o.id)), lista = [];
    snap.docs.forEach((d) => { const x = d.data(); if (!ids.has(x.obra)) return; x.ps.forEach(([p, t], i) => lista.push({ id: x.obra + ':' + x.k + ':' + i, obra: x.obra, p, t })); });
    indice = new N.Indice(lista); return indice;
  }

  /* ───────────── buscar nas obras (análise e ponderações) ───────────── */
  function problemasDeEnvio(extra) {
    const partes = [['texto da sessão', S.anon], ['anotações', seguro(S.notas)]].concat(extra || []);
    return N.conferirEnvio(partes, nomesP(), nomesO(), S.termo);
  }
  function prontoParaEnviar(idAviso) {
    if (!svc.sample) { aviso(idAviso, 'erro', 'O Claude não está disponível nesta página. Abra o artefato pelo aplicativo do Claude, com a sua conta.'); return false; }
    if (!S.anon.trim()) { aviso(idAviso, 'alerta', 'Primeiro cole o texto da sessão e aplique a anonimização (aba 1 · Sessão, passos 2 e 3).'); return false; }
    const prob = problemasDeEnvio();
    if (prob.length) { aviso(idAviso, 'erro', 'Nada foi enviado. Ainda há dados pessoais: ' + prob.join('; ') + '. Corrija na aba 1 e tente de novo.'); return false; }
    return true;
  }
  async function buscarNasObras() {
    aviso('aviso-busca', '', '');
    if (!dadosOk || !obras.length) { aviso('aviso-busca', 'alerta', 'Adicione pelo menos uma obra à biblioteca primeiro.'); return; }
    if (!prontoParaEnviar('aviso-busca')) return;
    const n = Number($('n-sug').value) || 6, ctl = new AbortController(); ctlBusca = ctl;
    $('b-buscar').disabled = true; $('b-buscar-parar').hidden = false; $('res-sug').replaceChildren();
    try {
      $('prog-busca').textContent = 'Pensando nos temas da sessão…';
      const sessao = S.anon.slice(0, 100000), notas = seguro(S.notas);
      const termos = await svc.sample.json('Você ajuda uma analista a procurar trechos em livros e artigos teóricos.\nLeia o texto ANONIMIZADO de uma sessão e as anotações dela. Liste de 8 a 14 expressões curtas (1 a 4 palavras cada), em português, que ela procuraria nas obras: conceitos, mecanismos, imagens, afetos e temas que a sessão levanta (por exemplo: "culpa", "silêncio materno", "reparação", "angústia de separação"). Não use nomes de pessoas nem de autores. Responda só com um JSON: uma lista de textos.\n\nANOTAÇÕES:\n' + (notas || '[sem notas]') + '\n\nSESSÃO:\n' + sessao, { modelTier: 'quick', signal: ctl.signal, cache: false });
      const frases = (Array.isArray(termos) ? termos : []).map(String).concat([notas]);
      $('prog-busca').textContent = 'Procurando nas suas obras…';
      const idx = await carregarIndice();
      const achadas = idx.buscar(frases, 18);
      if (!achadas.length) { aviso('aviso-busca', 'info', 'Não encontrei trechos parecidos nas obras cadastradas.'); return; }
      const porObra = new Map(obras.map((o) => [o.id, o]));
      const blocoP = achadas.map((x, i) => 'P' + (i + 1) + (porObra.get(x.obra) && porObra.get(x.obra).lente ? ' [lente: ' + porObra.get(x.obra).lente + ']' : '') + ': ' + N.recorte(x.t, 900)).join('\n\n');
      $('prog-busca').textContent = 'Lendo os trechos e escrevendo as ponderações…';
      const lista = await svc.sample.json('Você é um assistente de estudo para uma analista (psicanalista). Abaixo estão o texto ANONIMIZADO de uma sessão, as anotações dela e ' + achadas.length + ' PASSAGENS copiadas das obras que ela cadastrou (P1, P2, …).\n\nTarefa: escolha até ' + n + ' passagens que realmente dialogam com algo que aparece na sessão e, para cada uma, escreva em português do Brasil, em tom sóbrio, sem diagnóstico e sem conclusão:\n- "tempo": o tempo [mm:ss] do trecho da sessão ao qual se liga, se houver; senão "".\n- "hipotese": uma hipótese de leitura, escrita como possibilidade ("Talvez…", "Pode ser que…") ou como pergunta.\n- "ponderacao": o que na sessão sustenta essa leitura, o que a contraria ou ficou de fora, e o que ainda não se sabe (2 a 4 frases).\n- "pergunta": uma pergunta aberta para a analista pensar.\nRegras: use SOMENTE ids das passagens fornecidas; não cite autores, livros nem páginas e não reproduza as passagens (a página as mostra); não invente fatos da sessão; descarte passagens fracas (pode devolver menos de ' + n + '); preserve etiquetas como [PACIENTE].\nResponda só com um JSON: lista de objetos {"id","tempo","hipotese","ponderacao","pergunta"}.\n\nANOTAÇÕES:\n' + (notas || '[sem notas]') + '\n\nSESSÃO:\n' + sessao + '\n\nPASSAGENS DAS OBRAS:\n' + blocoP, { signal: ctl.signal, cache: false });
      const vistos = new Set(), res = [];
      for (const it of Array.isArray(lista) ? lista : []) {
        const m = /^P(\d+)$/.exec(String(it && it.id || '').trim()); if (!m) continue;
        const x = achadas[Number(m[1]) - 1]; if (!x || vistos.has(x.id)) continue; vistos.add(x.id);
        const obra = porObra.get(x.obra); if (!obra) continue;
        res.push({ id: x.id, obra: obra.titulo, citacao: N.citacao(obra, x), trecho: N.recorte(x.t, 420), tempo: String(it.tempo || '').replace(/[\[\]]/g, ''), nota: String(it.hipotese || ''), ponderacao: String(it.ponderacao || ''), pergunta: String(it.pergunta || '') });
        if (res.length >= n) break;
      }
      S.sug = res; S.aceitas = {}; renderSugestoes();
      if (!res.length) aviso('aviso-busca', 'info', 'O Claude não achou nenhuma passagem forte o bastante. Tente adicionar mais obras.');
    } catch (e) {
      if (abortou(e)) aviso('aviso-busca', 'info', 'Busca interrompida.');
      else aviso('aviso-busca', 'erro', e && e.code ? msgSample(e) : msgDb(e));
    } finally { $('prog-busca').textContent = ''; $('b-buscar').disabled = false; $('b-buscar-parar').hidden = true; ctlBusca = null; }
  }
  function renderSugestoes() {
    const box = $('res-sug'); box.replaceChildren();
    if (S.sug.length) box.append(el('p', { class: 'dica' }, 'Marque as que quer levar para os documentos. A página indicada é a do arquivo e pode diferir da numeração impressa no livro.'));
    for (const s of S.sug) {
      const caixa = el('input', { type: 'checkbox', id: 'sug-' + s.id.replace(/[^a-z0-9]/gi, '_'), onChange: (e) => { S.aceitas[s.id] = e.target.checked; renderSugestoes(); } });
      caixa.checked = !!S.aceitas[s.id];
      box.append(el('div', { class: 'sug' + (S.aceitas[s.id] ? ' aceita' : '') },
        el('label', { style: 'flex-direction:row;align-items:center;gap:8px;font-weight:600' }, caixa, 'Levar para os documentos' + (s.tempo ? ' · sessão [' + s.tempo + ']' : '')),
        el('p', { class: 'cita' }, s.citacao),
        el('p', {}, el('span', { class: 'etiqueta' }, 'Hipótese de leitura: '), s.nota),
        el('p', {}, el('span', { class: 'etiqueta' }, 'Ponderação: '), s.ponderacao),
        s.pergunta ? el('p', {}, el('span', { class: 'etiqueta' }, 'Para pensar: '), s.pergunta) : null));
    }
    renderDocsSel();
  }
  const aceitasLista = () => S.sug.filter((s) => S.aceitas[s.id]);

  /* ───────────── documentos ───────────── */
  const modeloDe = (t) => modelos[t] || D.MODELOS[t];
  const instrucoesAtuais = () => modelos._instrucoes || D.INSTRUCOES;
  function historicoTexto() {
    if (S.hist !== '1' || !S.codigo.trim()) return '';
    return memoriaDoPaciente().filter((m) => m.data < S.data).map((m) => '- Sessão ' + (m.sessao || 's/n') + ' (' + dataBR(m.data) + '): ' + (m.resumo || '').trim()).join('\n');
  }
  function renderDocsSel() {
    const box = $('sel-docs'); if (!box) return;
    if (!box.childElementCount) {
      Object.entries(TIPOS).forEach(([t, nome]) => {
        const c = el('input', { type: 'checkbox', value: t, onChange: () => { S.docsSel = Array.from(box.querySelectorAll('input:checked')).map((i) => i.value); renderDocsSel(); } });
        box.append(el('label', {}, c, nome));
      });
    }
    box.querySelectorAll('input').forEach((c) => { c.checked = S.docsSel.includes(c.value); });
    $('rot-finalidade').hidden = !S.docsSel.includes('laudo');
    const falta = [];
    if (!S.anon.trim()) falta.push('aplique a anonimização na aba 1 · Sessão');
    if (['evolucao', 'laudo'].some((t) => S.docsSel.includes(t)) && !historicoTexto()) falta.push('evolução e laudo ficam bem melhores com sessões anteriores guardadas na aba 4 · Memória');
    if (S.docsSel.includes('analise') && !aceitasLista().length) falta.push('a análise com as obras usa os trechos que você marcar na aba 2 · Obras');
    aviso('aviso-docs', falta.length ? 'alerta' : '', falta.length ? 'Antes de gerar: ' + falta.join('; ') + '.' : '');
  }
  function pedidoDe(tipo) {
    const meta = { codigo: S.codigo.trim(), sessao: S.sessao.trim(), data: dataBR(S.data), duracao: S.duracao.trim(), termo: S.termo, finalidade: seguro(S.finalidade) };
    return N.montarPrompt(tipo, { modelo: modeloDe(tipo), instrucoes: instrucoesAtuais(), meta, notas: seguro(S.notas), transcricao: S.anon, referencias: N.formatarReferencias(aceitasLista()), historico: historicoTexto() });
  }
  async function gerarDocumentos() {
    aviso('aviso-docs', '', '');
    if (!S.docsSel.length) { aviso('aviso-docs', 'alerta', 'Escolha pelo menos um documento.'); return; }
    if (!prontoParaEnviar('aviso-docs')) return;
    const extra = [['histórico', historicoTexto()], ['finalidade', seguro(S.finalidade)]];
    const prob = problemasDeEnvio(extra);
    if (prob.length) { aviso('aviso-docs', 'erro', 'Nada foi enviado. Ainda há dados pessoais: ' + prob.join('; ') + '.'); return; }
    const ctl = new AbortController(); ctlDocs = ctl;
    $('b-gerar').disabled = true; $('b-gerar-parar').hidden = false;
    try {
      for (const tipo of S.docsSel) {
        $('prog-docs').textContent = 'Escrevendo: ' + TIPOS[tipo] + '… (pode levar alguns minutos)';
        S.docs[tipo] = ''; renderSaidas(tipo);
        const ped = pedidoDe(tipo);
        const r = await svc.sample(ped.texto, { modelTier: S.qualidade, signal: ctl.signal, cache: false, onText: ({ text }) => { S.docs[tipo] = text; const t = $('doc-' + tipo); if (t) t.value = text; } });
        S.docs[tipo] = r.text; renderSaidas();
        if (r.truncated) aviso('aviso-docs', 'alerta', TIPOS[tipo] + ': o texto foi cortado pelo limite de tamanho. Confira o final.');
      }
    } catch (e) {
      aviso('aviso-docs', abortou(e) ? 'info' : 'erro', msgSample(e));
      if (e && e.text) { const t = S.docsSel.find((x) => S.docs[x] !== undefined && !S.docs[x]); if (t) S.docs[t] = e.text; }
      renderSaidas();
    } finally { $('prog-docs').textContent = ''; $('b-gerar').disabled = false; $('b-gerar-parar').hidden = true; ctlDocs = null; }
  }
  function renderSaidas(foco) {
    const box = $('saidas');
    for (const tipo of Object.keys(TIPOS)) {
      let card = $('card-' + tipo);
      if (S.docs[tipo] === undefined) { if (card) card.remove(); continue; }
      if (!card) {
        const ta = el('textarea', { id: 'doc-' + tipo, rows: 18, class: 'leitura', onInput: (e) => { S.docs[tipo] = e.target.value; } });
        card = el('div', { class: 'cartao', id: 'card-' + tipo }, el('header', {}, el('h2', {}, TIPOS[tipo])), ta,
          el('div', { class: 'linha' },
            el('button', { class: 'b principal', onClick: () => baixarWord(tipo) }, 'Baixar em Word'),
            el('button', { class: 'b', onClick: (e) => copiar(tipo, e.target) }, 'Copiar texto'),
            el('button', { class: 'b leve', onClick: () => regerar(tipo) }, 'Gerar de novo')),
          el('p', { class: 'aviso', id: 'av-' + tipo }));
        box.append(card);
      }
      const ta = $('doc-' + tipo); if (ta.value !== S.docs[tipo]) ta.value = S.docs[tipo];
    }
  }
  function regerar(tipo) { S.docsSel = [tipo]; renderDocsSel(); gerarDocumentos(); }
  async function baixarWord(tipo) {
    const md = S.docs[tipo] || ''; if (!md.trim()) return;
    const nome = ARQ[tipo] + '_' + (slug(S.codigo) || 'sessao') + '_' + S.data;
    if (!svc.downloads) { aviso('av-' + tipo, 'alerta', 'O download não está disponível aqui. Use “Copiar texto” e cole no Word.'); return; }
    try {
      let data, ext;
      if (window.JSZip) { data = await N.montarDocx(window.JSZip, md, S.aviso === '1'); ext = 'docx'; } else { data = md; ext = 'md'; }
      await svc.downloads.save({ filename: nome + '.' + ext, data });
      aviso('av-' + tipo, 'ok', 'Arquivo enviado para o seu computador.');
    } catch (e) { aviso('av-' + tipo, e && e.code === 'declined' ? 'info' : 'alerta', e && e.code === 'declined' ? 'Download cancelado.' : 'Não consegui baixar. Use “Copiar texto” e cole no Word.'); }
  }
  async function copiar(tipo, botao) {
    const ta = $('doc-' + tipo);
    try { await navigator.clipboard.writeText(ta.value); aviso('av-' + tipo, 'ok', 'Texto copiado.'); }
    catch (_) { ta.focus(); ta.select(); aviso('av-' + tipo, 'info', 'Texto selecionado: use Ctrl+C (ou “Copiar” no celular).'); }
  }

  /* ───────────── memória por paciente ───────────── */
  const memoriaDoPaciente = () => memoria.filter((m) => m.slug === slug(S.codigo)).sort((a, b) => (a.data || '').localeCompare(b.data || ''));
  const aberta = {}, textos = {};
  async function abrirSessao(m, modo) {
    aberta[m.id] = modo; if (!modo) delete aberta[m.id];
    renderMemoria();
    if (modo === 'sessao' && textos[m.id] === undefined) {
      try { const d = await sub('sessoes').doc(m.id).get(); textos[m.id] = d.exists ? (d.data().texto || '') : 'O texto desta sessão não foi encontrado.'; }
      catch (e) { textos[m.id] = msgDb(e); }
      renderMemoria();
    }
  }
  async function apagarTexto(m) {
    try { await sub('sessoes').doc(m.id).delete(); const { id, ...r } = m; await sub('memoria').doc(m.id).set(Object.assign(r, { temTexto: false })); } catch (e) { aviso('aviso-mem', 'erro', msgDb(e)); return; }
    m.temTexto = false; delete textos[m.id]; aberta[m.id] = 'resumo'; renderMemoria();
  }
  function renderMemoria() {
    const lista = $('lista-mem'); lista.replaceChildren();
    const dl = $('lista-codigos'); dl.replaceChildren();
    Array.from(new Set(memoria.map((m) => m.codigo))).forEach((c) => dl.append(el('option', { value: c })));
    if (!dadosOk) aviso('aviso-mem', 'alerta', 'A memória precisa acessar seus dados, que estão indisponíveis agora.');
    else if (!S.codigo.trim()) aviso('aviso-mem', 'info', 'Preencha o código do ' + S.termo + ' na aba 1 · Sessão para usar a memória.');
    else if (!S.anon.trim()) aviso('aviso-mem', 'alerta', 'Aplique a anonimização (aba 1 · Sessão) antes de propor o resumo.');
    else aviso('aviso-mem', '', '');
    const ms = memoriaDoPaciente();
    if (!ms.length) lista.append(el('p', { class: 'dica' }, S.codigo.trim() ? 'Nenhuma sessão guardada para este código.' : 'Escolha um código na aba 1 · Sessão.'));
    for (const m of ms) {
      const modo = aberta[m.id] || '';
      const botao = (rot, qual, desligado) => el('button', { class: 'b leve' + (modo === qual ? ' ativo' : ''), disabled: desligado, title: desligado ? 'O texto desta sessão não foi guardado.' : false, onClick: () => abrirSessao(m, modo === qual ? '' : qual) }, rot);
      const cab = el('div', { class: 'item' }, el('div', {}, el('div', { class: 't' }, 'Sessão ' + (m.sessao || 's/n') + ' · ' + dataBR(m.data)), el('div', { class: 'm' }, modo ? '' : (m.resumo.length > 140 ? m.resumo.slice(0, 140) + '…' : m.resumo))),
        el('div', { class: 'linha' }, botao('Resumo', 'resumo', false), botao('Sessão inteira', 'sessao', !m.temTexto), el('button', { class: 'b leve', onClick: () => apagarSessao(m) }, 'Apagar')));
      lista.append(cab);
      if (modo) {
        const texto = modo === 'resumo' ? m.resumo : (textos[m.id] === undefined ? 'Carregando…' : textos[m.id]);
        const ta = el('textarea', { rows: modo === 'resumo' ? 6 : 16, class: 'leitura', readonly: true }); ta.value = texto;
        const acoes = [el('button', { class: 'b', onClick: async () => { try { await navigator.clipboard.writeText(ta.value); aviso('aviso-mem', 'ok', 'Texto copiado.'); } catch (_) { ta.focus(); ta.select(); aviso('aviso-mem', 'info', 'Texto selecionado: use Ctrl+C.'); } } }, 'Copiar')];
        if (modo === 'sessao') acoes.push(el('button', { class: 'b leve', onClick: () => apagarTexto(m) }, 'Apagar só o texto (manter o resumo)'));
        lista.append(el('div', { class: 'cartao' }, el('p', { class: 'dica' }, modo === 'resumo' ? 'Resumo desta sessão.' : 'Texto anonimizado da sessão, como foi guardado.'), ta, el('div', { class: 'linha' }, acoes)));
      }
    }
    $('b-apagar-paciente').hidden = !ms.length;
    sincronizarCampos();
  }
  async function proporResumo() {
    if (!prontoParaEnviar('aviso-mem')) return;
    $('b-resumo').disabled = true; aviso('aviso-mem', 'info', 'Escrevendo o resumo…');
    try {
      const r = await svc.sample('Você ajuda uma analista a manter a memória de acompanhamento de um ' + S.termo + '. Escreva em português do Brasil, tom sóbrio, SOMENTE com o que está na transcrição e nas notas. Faça um resumo factual de até 120 palavras: temas centrais, acontecimentos relatados, combinados e o que ficou em aberto para a próxima sessão. Não interprete, não diagnostique, não invente. Preserve marcadores como [PACIENTE] ou [NOME A]. Responda só com o texto do resumo, sem título.\n\nNOTAS DO ANALISTA:\n' + (seguro(S.notas) || '[sem notas]') + '\n\nTRANSCRIÇÃO:\n' + S.anon, { cache: false });
      S.resumo = r.text.trim(); aviso('aviso-mem', '', ''); sincronizarCampos();
    } catch (e) { aviso('aviso-mem', 'erro', msgSample(e)); } finally { $('b-resumo').disabled = false; }
  }
  async function salvarMemoria() {
    if (!dadosOk || !S.codigo.trim() || !S.resumo.trim()) return;
    const id = slug(S.codigo) + '_' + Date.now().toString(36);
    const guardar = $('f-guardar-texto').checked && !!S.anon.trim();
    const doc = { codigo: S.codigo.trim(), slug: slug(S.codigo), sessao: S.sessao.trim(), data: S.data, resumo: seguro(S.resumo).trim(), temTexto: guardar, criado: new Date().toISOString() };
    try {
      if (guardar) { if (N.conferirEnvio([['texto da sessão', S.anon]], nomesP(), nomesO(), S.termo).length) { aviso('aviso-mem', 'erro', 'Ainda há dados pessoais no texto anonimizado. Corrija na aba 1 antes de guardar o texto.'); return; } await sub('sessoes').doc(id).set({ texto: S.anon }); }
      await sub('memoria').doc(id).set(doc); memoria.push(Object.assign({ id }, doc)); if (guardar) textos[id] = S.anon;
      S.resumo = ''; $('f-guardar-texto').checked = false; aviso('aviso-mem', 'ok', guardar ? 'Resumo e texto anonimizado salvos na memória.' : 'Resumo salvo na memória.'); renderMemoria(); }
    catch (e) { aviso('aviso-mem', 'erro', msgDb(e)); }
  }
  async function apagarSessao(m) {
    try { if (m.temTexto) await sub('sessoes').doc(m.id).delete(); await sub('memoria').doc(m.id).delete(); memoria = memoria.filter((x) => x.id !== m.id); delete aberta[m.id]; delete textos[m.id]; renderMemoria(); } catch (e) { aviso('aviso-mem', 'erro', msgDb(e)); }
  }
  async function apagarPaciente() {
    if (!window.confirm || true) { /* confirm() é bloqueado no quadro da página: pedimos um segundo clique */ }
    const b = $('b-apagar-paciente');
    if (b.dataset.certeza !== '1') { b.dataset.certeza = '1'; b.textContent = 'Clique de novo para confirmar'; setTimeout(() => { b.dataset.certeza = ''; b.textContent = 'Apagar toda a memória deste paciente'; }, 5000); return; }
    b.dataset.certeza = ''; b.textContent = 'Apagar toda a memória deste paciente';
    for (const m of memoriaDoPaciente()) await apagarSessao(m);
  }

  /* ───────────── modelos, cópia de segurança, piloto ───────────── */
  function renderModelo() {
    const sel = $('m-tipo');
    if (!sel.childElementCount) { Object.entries(TIPOS).forEach(([t, n]) => sel.append(el('option', { value: t }, n))); sel.append(el('option', { value: '_instrucoes' }, 'Regras gerais de escrita (avançado)')); }
    sel.value = S.modeloTipo;
    const t = S.modeloTipo === '_instrucoes' ? instrucoesAtuais() : modeloDe(S.modeloTipo);
    $('m-texto').value = t;
    $('c-modelo').textContent = modelos[S.modeloTipo] ? 'Modelo personalizado' : 'Modelo original';
  }
  async function salvarModelo() {
    if (!dadosOk) { $('c-modelo').textContent = 'Seus dados estão indisponíveis.'; return; }
    try { await sub('modelos').doc(S.modeloTipo).set({ texto: $('m-texto').value }); modelos[S.modeloTipo] = $('m-texto').value; renderModelo(); $('c-modelo').textContent = 'Modelo salvo.'; }
    catch (e) { $('c-modelo').textContent = msgDb(e); }
  }
  async function restaurarModelo() {
    try { if (dadosOk && modelos[S.modeloTipo]) await sub('modelos').doc(S.modeloTipo).delete(); delete modelos[S.modeloTipo]; renderModelo(); $('c-modelo').textContent = 'Voltou ao modelo original.'; }
    catch (e) { $('c-modelo').textContent = msgDb(e); }
  }
  async function exportarCopia() {
    if (!svc.downloads) { aviso('aviso-backup', 'alerta', 'O download não está disponível aqui.'); return; }
    const dados = { app: 'assistente-de-sessao', versao: 2, config: { termo: S.termo, aviso: S.aviso, qualidade: S.qualidade, hist: S.hist }, memoria: memoria.map(({ id, ...r }) => Object.assign({ id }, r)), modelos, sessoes: {} };
    try {
      for (const m of memoria.filter((x) => x.temTexto)) { const d = await sub('sessoes').doc(m.id).get(); if (d.exists) dados.sessoes[m.id] = d.data().texto || ''; } await svc.downloads.save({ filename: 'copia-assistente-' + hojeISO() + '.json', data: JSON.stringify(dados, null, 1) }); aviso('aviso-backup', 'ok', 'Cópia enviada para o seu computador.'); }
    catch (e) { aviso('aviso-backup', 'info', e && e.code === 'declined' ? 'Download cancelado.' : 'Não consegui baixar a cópia.'); }
  }
  async function importarCopia() {
    const f = $('f-importar').files[0]; if (!f) return;
    try {
      const d = JSON.parse(await f.text());
      if (d.app !== 'assistente-de-sessao') throw new Error('Este arquivo não é uma cópia do Assistente de Sessão.');
      if (!dadosOk) throw new Error('Seus dados estão indisponíveis.');
      let n = 0;
      for (const m of d.memoria || []) { const { id, ...r } = m; await sub('memoria').doc(id).set(r); memoria = memoria.filter((x) => x.id !== id).concat([Object.assign({ id }, r)]); n++; }
      for (const [id, texto] of Object.entries(d.sessoes || {})) { await sub('sessoes').doc(id).set({ texto }); textos[id] = texto; }
      for (const [t, texto] of Object.entries(d.modelos || {})) { await sub('modelos').doc(t).set({ texto }); modelos[t] = texto; }
      if (d.config) { Object.assign(S, d.config); await salvarCfg(); }
      aviso('aviso-backup', 'ok', 'Cópia restaurada: ' + n + ' sessão(ões) de memória.'); renderTudo();
    } catch (e) { aviso('aviso-backup', 'erro', e && e.message ? e.message : msgDb(e)); }
    $('f-importar').value = '';
  }
  // Textos fictícios (já anonimizados) das 3 sessões anteriores do paciente piloto.
  const TEXTOS_PILOTO = [
    '[00:05] Boa tarde. Pode ficar à vontade.\n[00:12] Obrigada. Eu não sei bem por onde começar. Ando muito cansada, e no trabalho fico ansiosa o tempo todo.\n[00:40] O que acontece no trabalho?\n[00:48] Sou professora. Sou a que resolve tudo para todo mundo. Se alguém falta, eu cubro. Se alguém erra, eu arrumo.\n[01:30] E em casa?\n[01:35] Em casa também. [MÃE] liga, e eu atendo, mas... enfim. Isso não é o ponto.\n[01:50] Você mudou de assunto.\n[01:55] É. Prefiro falar do trabalho.\n[02:40] Podemos nos encontrar toda semana, às terças, no mesmo horário.\n[02:46] Combinado. Obrigada por me ouvir.',
    '[00:04] Como foi a semana?\n[00:10] Difícil. Dormi mal. Domingo à noite é sempre pior.\n[00:30] O que se passa nos domingos?\n[00:38] Penso na semana inteira antes de ela começar. [MARIDO] dorme, e eu fico olhando o teto.\n[01:05] E com [MARIDO]?\n[01:10] Ele é bom, mas quase não conversa. A casa é muito quieta.\n[01:45] Quieta como?\n[01:50] Como era na infância. Eu ficava em silêncio para não incomodar [MÃE], que vivia cansada.\n[02:30] O que a faz calar?\n[02:35] Não sei. Nunca pensei nisso.',
    '[00:03] Pode começar por onde quiser.\n[00:11] Trouxe [FILHA] à consulta da escola. Ela começou a ter dor de barriga antes de ir.\n[00:45] E o que você sentiu?\n[00:50] Culpa. Sinto que não estou presente o bastante.\n[01:20] Isso lhe é familiar?\n[01:26] Lembrei de uma vez em que [MÃE] adoeceu. Eu tinha uns 9 anos. Achei que era por causa do meu mau comportamento.\n[02:10] Você carregou isso por muito tempo.\n[02:16] Carreguei. Nunca contei a ninguém.\n[02:50] Na próxima semana a visita de [MÃE] está marcada. Não sei como vou me sentir.',
  ];
  async function carregarPiloto() {
    const P = D.PILOTO;
    Object.assign(S, { codigo: P.codigo, sessao: P.sessao, data: hojeISO(), duracao: P.duracao, transcricao: P.transcricao, nomes: P.nomesPaciente, outros: P.outrosNomes, notas: P.notas, finalidade: P.finalidade, anon: '', anonDe: '', contagem: {}, docs: {}, sug: [], aceitas: {}, resumo: '' });
    renderTudo();
    if (!dadosOk) { $('info-piloto').textContent = 'Campos preenchidos. Como seus dados estão indisponíveis, a memória e a obra de exemplo não foram criadas.'; return; }
    try {
      const hoje = new Date();
      for (const [i, a] of P.anteriores.entries()) {
        const dt = new Date(hoje); dt.setDate(dt.getDate() - a.dias);
        const iso = dt.getFullYear() + '-' + String(dt.getMonth() + 1).padStart(2, '0') + '-' + String(dt.getDate()).padStart(2, '0');
        const id = 'piloto-01_s' + (i + 1), txt = TEXTOS_PILOTO[i] || '', doc = { codigo: P.codigo, slug: slug(P.codigo), sessao: a.sessao, data: iso, resumo: a.resumo, temTexto: !!txt, criado: new Date().toISOString() };
        if (txt) { await sub('sessoes').doc(id).set({ texto: txt }); textos[id] = txt; }
        await sub('memoria').doc(id).set(doc); memoria = memoria.filter((x) => x.id !== id).concat([Object.assign({ id }, doc)]);
      }
      const pass = N.segmentarPassagens(paginasVirtuais(P.textoObra, 120)), blocos = N.empacotar(pass);
      for (let k = 0; k < blocos.length; k++) await sub('trechos').doc('opiloto_' + k).set({ obra: 'opiloto', k, ps: blocos[k] });
      const meta = { titulo: P.tituloObra, autor: 'Autoria fictícia', lente: 'Exemplo', unidade: 'trecho', nTrechos: pass.length, nBlocos: blocos.length, criada: new Date().toISOString() };
      await sub('obras').doc('opiloto').set(meta); obras = obras.filter((o) => o.id !== 'opiloto').concat([Object.assign({ id: 'opiloto' }, meta)]); indice = null;
      $('info-piloto').textContent = 'Pronto: 3 sessões anteriores na memória e uma obra de exemplo na biblioteca. Siga os passos: aplicar a anonimização, buscar nas obras e gerar os documentos.';
      renderTudo();
    } catch (e) { $('info-piloto').textContent = msgDb(e); }
  }
  async function removerPiloto() {
    try {
      if (dadosOk) {
        for (const m of memoria.filter((x) => x.slug === slug(D.PILOTO.codigo))) await apagarSessao(m);
        const o = obras.find((x) => x.id === 'opiloto'); if (o) await removerObra(o);
      }
      if (S.codigo === D.PILOTO.codigo) Object.assign(S, { codigo: '', sessao: '', duracao: '', transcricao: '', nomes: '', outros: '', notas: '', finalidade: '', anon: '', anonDe: '', contagem: {}, docs: {}, sug: [], aceitas: {}, resumo: '' });
      $('info-piloto').textContent = 'Piloto removido.'; renderTudo();
    } catch (e) { $('info-piloto').textContent = msgDb(e); }
  }

  /* ───────────── início ───────────── */
  function renderTudo() {
    sincronizarCampos(); renderObras(); renderMemoria(); renderDocsSel(); renderModelo(); renderSugestoes();
    $('saidas').replaceChildren(); renderSaidas();
    abrirAba(S.aba);
  }
  function ligarServicos() {
    const c = window.claude;
    if (!c || !c.use) { chip('claude', 'off', 'Claude: indisponível'); chip('dados', 'off', 'Seus dados: indisponíveis'); chip('word', 'off', 'Word: indisponível'); return; }
    c.use('sample').catch(() => null).then((v) => { svc.sample = v; chip('claude', v ? 'ok' : 'off', v ? 'Claude: pronto' : 'Claude: indisponível'); });
    c.use('downloads').catch(() => null).then((v) => { svc.downloads = v; chip('word', v ? 'ok' : 'off', v ? 'Word: pronto para baixar' : 'Word: use “Copiar texto”'); });
    Promise.all([c.use('db').catch(() => null), c.use('user').catch(() => null)]).then(async ([db, user]) => {
      svc.db = db; svc.user = user; svc.uid = user ? await user.id() : null;
      if (db && svc.uid) await carregarDados();
      else { chip('dados', 'off', 'Seus dados: indisponíveis'); renderTudo(); }
    });
  }
  function comecar(guardado) {
    if (guardado && guardado.S) Object.assign(S, guardado.S);
    ligarCampos(); ligarGravacao(); renderTudo(); ligarServicos();
    if (window.claude && window.claude.hot && window.claude.hot.snapshot) window.claude.hot.snapshot(() => ({ S }));
  }
  const hot = window.claude && window.claude.hot;
  if (hot && hot.ready) hot.ready(comecar); else comecar((hot && hot.data) || {});
})();
