/* Núcleo do Assistente de Sessão (artefato): funções puras, sem DOM e sem rede.
   Porta para JavaScript a anonimização, a montagem dos pedidos, a busca nas obras e a exportação para Word
   do app em Python (core/anonymize.py, core/draft.py, core/docs.py). Testado em Node e no navegador. */
(function (raiz) {
  'use strict';

  /* ───────────── texto ───────────── */
  // Minúsculas e sem acento, preservando o comprimento (1 unidade -> 1 unidade).
  function dobrar(texto) {
    let s = '';
    for (let i = 0; i < texto.length; i++) {
      const ch = texto[i];
      const base = ch.normalize('NFD')[0] || ch;
      s += (base.toLowerCase() || base)[0];
    }
    return s;
  }

  function contarPalavras(t) {
    const m = (t || '').trim().match(/\S+/g);
    return m ? m.length : 0;
  }

  /* ───────────── anonimização ───────────── */
  const CONECTORES = new Set(['da', 'de', 'do', 'das', 'dos', 'e', 'di', 'du', 'van', 'von', 'la', 'le']);
  const PADROES = [
    ['CPF', /(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)/g],
    ['CNPJ', /(?<!\d)\d{2}\.?\d{3}\.?\d{3}\/?\d{4}-?\d{2}(?!\d)/g],
    ['EMAIL', /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g],
    ['CEP', /(?<!\d)\d{5}-\d{3}(?!\d)/g],
    ['TELEFONE', /(?<!\d)(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)?9?\s?\d{4}[-\s]?\d{4}(?!\d)/g],
  ];

  function rotulo(texto) {
    return '[' + texto.trim().replace(/\s+/g, ' ').toUpperCase() + ']';
  }

  function letra(indice) {
    const letras = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
    let s = '';
    indice += 1;
    while (indice) {
      const resto = (indice - 1) % 26;
      indice = Math.floor((indice - 1) / 26);
      s = letras[resto] + s;
    }
    return s;
  }

  function linhas(texto) {
    return (texto || '').split(/\r?\n/).filter((l) => l.trim());
  }

  // 'Nome' ou 'Nome = rótulo' -> pares [nome, rótulo]
  function entradas(lista, rotuloPadrao) {
    const pares = [];
    let contador = 0;
    for (let linha of lista) {
      linha = linha.trim();
      if (!linha) continue;
      if (linha.includes('=')) {
        const i = linha.indexOf('=');
        const nome = linha.slice(0, i).trim();
        const rot = linha.slice(i + 1).trim();
        if (nome && rot) { pares.push([nome, rotulo(rot)]); continue; }
        linha = nome || linha.replace(/=/g, '').trim();
      }
      if (rotuloPadrao !== null && rotuloPadrao !== undefined) pares.push([linha, rotulo(rotuloPadrao)]);
      else { pares.push([linha, rotulo('Nome ' + letra(contador))]); contador += 1; }
    }
    return pares;
  }

  function termosDe(nome) {
    const termos = [nome];
    for (const parte of nome.trim().split(/\s+/)) {
      if (parte.length >= 3 && !CONECTORES.has(dobrar(parte))) termos.push(parte);
    }
    const vistos = new Set();
    return termos.filter((t) => { const k = dobrar(t); if (vistos.has(k)) return false; vistos.add(k); return true; });
  }

  function escaparRegex(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  function anonimizar(texto, nomesPaciente, outrosNomes, termo) {
    termo = termo || 'paciente';
    const pares = [].concat(entradas(nomesPaciente || [], termo), entradas(outrosNomes || [], null));
    const dobrado = dobrar(texto);
    const achados = [];
    for (const [nome, rot] of pares) {
      for (const t of termosDe(nome)) {
        const chave = dobrar(t);
        if (!chave) continue;
        const re = new RegExp('(?<![\\p{L}\\p{N}_])' + escaparRegex(chave) + '(?![\\p{L}\\p{N}_])', 'gu');
        let m;
        while ((m = re.exec(dobrado))) achados.push([m.index, m.index + m[0].length, rot, 'NOMES']);
      }
    }
    for (const [categoria, padrao] of PADROES) {
      const re = new RegExp(padrao.source, 'g');
      let m;
      while ((m = re.exec(texto))) achados.push([m.index, m.index + m[0].length, rotulo(categoria), categoria]);
    }
    achados.sort((a, b) => a[0] - b[0] || (b[1] - b[0]) - (a[1] - a[0]));
    const escolhidos = [];
    let fimAtual = -1;
    for (const a of achados) { if (a[0] >= fimAtual) { escolhidos.push(a); fimAtual = a[1]; } }
    const contagem = {};
    const partes = [];
    let cursor = 0;
    for (const [ini, fim, rot, cat] of escolhidos) {
      partes.push(texto.slice(cursor, ini), rot);
      cursor = fim;
      const chave = cat === 'NOMES' ? rot : cat;
      contagem[chave] = (contagem[chave] || 0) + 1;
    }
    partes.push(texto.slice(cursor));
    const total = Object.values(contagem).reduce((a, b) => a + b, 0);
    return { texto: partes.join(''), contagem, total };
  }

  /* ───────────── pedidos ao Claude ───────────── */
  function instrucoesGerais(base, termo) {
    termo = termo || 'paciente';
    let t = base;
    if (termo !== 'paciente') t = t.split('[PACIENTE]').join('[' + termo.toUpperCase() + ']').split('paciente').join(termo);
    return t;
  }

  function preencherCabecalho(modelo, meta) {
    const v = (x) => x || '[não informado]';
    return modelo.split('{codigo}').join(v(meta.codigo)).split('{sessao}').join(v(meta.sessao))
      .split('{data}').join(v(meta.data)).split('{duracao}').join(v(meta.duracao))
      .split('{finalidade}').join(v(meta.finalidade));
  }

  const COM_REFERENCIAS = ['supervisao', 'laudo', 'analise'];
  const SO_COM_HISTORICO = ['evolucao', 'laudo'];

  function montarPrompt(tipo, o) {
    const modelo = preencherCabecalho(o.modelo, o.meta);
    const sistema = instrucoesGerais(o.instrucoes, o.meta.termo);
    let blocoRef = '';
    if (COM_REFERENCIAS.includes(tipo)) {
      blocoRef = 'REFERÊNCIAS ACEITAS PELO ANALISTA (use SOMENTE estas na seção de referências, copiando a CITAÇÃO exatamente como está; ' +
        'não acrescente nenhuma outra obra, autor ou página):\n' + ((o.referencias || '').trim() || '[nenhuma selecionada]') + '\n\n';
    }
    let blocoHist = '';
    if ((o.historico || '').trim()) {
      blocoHist = 'HISTÓRICO DE SESSÕES ANTERIORES (resumos aprovados pelo analista; use só para dar continuidade e notar mudanças. ' +
        'NÃO trate como dito nesta sessão, NÃO tire citações daqui e NÃO complete lacunas da sessão atual com isto):\n' + o.historico.trim() + '\n\n';
    } else if (SO_COM_HISTORICO.includes(tipo)) {
      blocoHist = 'HISTÓRICO DE SESSÕES ANTERIORES: [nenhum salvo]\n\n';
    }
    const usuario = 'ESTRUTURA A SEGUIR (preencha cada seção; o texto entre colchetes é instrução, não deve aparecer na resposta):\n\n' +
      modelo + '\n\nNOTAS DO ANALISTA (prioridade):\n' + ((o.notas || '').trim() || '[sem notas]') + '\n\n' +
      blocoHist + blocoRef + 'TRANSCRIÇÃO (com tempos entre colchetes; sem identificação de quem fala):\n' + (o.transcricao || '').trim() + '\n';
    return { sistema, usuario, texto: sistema + '\n\n=====\n\n' + usuario };
  }

  /* ───────────── obras: passagens, busca ───────────── */
  function limparTexto(t) {
    return t.replace(/-\s*\n\s*/g, '').replace(/\s*\n\s*/g, ' ').replace(/[ \t\u00a0]+/g, ' ').trim();
  }

  // paginas: [{p: número ou rótulo, texto}] -> [{p, t}] em janelas de ~palavras palavras
  function segmentarPassagens(paginas, palavras, sobreposicao) {
    palavras = palavras || 130; sobreposicao = sobreposicao === undefined ? 25 : sobreposicao;
    const saida = [];
    for (const pg of paginas) {
      const ps = limparTexto(pg.texto || '').split(' ').filter(Boolean);
      if (ps.length < 12) continue;
      const passo = Math.max(palavras - sobreposicao, 20);
      for (let i = 0; i < ps.length; i += passo) {
        const jan = ps.slice(i, i + palavras);
        if (jan.length < 12 && i > 0) break;
        saida.push({ p: pg.p, t: jan.join(' ') });
        if (i + palavras >= ps.length) break;
      }
    }
    return saida;
  }

  function bytesUtf8(s) { return new TextEncoder().encode(s).length; }

  // Agrupa passagens em blocos que cabem num documento do banco (limite 256 KiB; usamos bem menos).
  function empacotar(passagens, maxBytes) {
    maxBytes = maxBytes || 160000;
    const blocos = [];
    let atual = [], tam = 0;
    for (const x of passagens) {
      const b = bytesUtf8(x.t) + 24;
      if (atual.length && tam + b > maxBytes) { blocos.push(atual); atual = []; tam = 0; }
      atual.push([x.p, x.t]); tam += b;
    }
    if (atual.length) blocos.push(atual);
    return blocos;
  }

  const PARADAS = new Set(('a o as os um uma uns umas de do da dos das em no na nos nas por para com sem sob sobre entre ate ao aos e ou mas que se ' +
    'como mais menos muito muita muitos muitas ja nao sim eu tu ele ela nos eles elas me te lhe lhes meu minha meus minhas seu sua seus suas ' +
    'esse essa esses essas este esta estes estas isso isto aquele aquela aquilo foi ser sao era eram tem ter tinha tinham ha havia ' +
    'quando onde quem qual quais porque pois tambem so ainda depois antes entao assim aqui ali la cada todo toda todos todas outro outra outros outras ' +
    'sua seu pelo pela pelos pelas num numa dele dela deles delas ele').split(' '));

  function tokens(texto) {
    const out = [];
    for (const w of dobrar(texto).split(/[^a-z0-9]+/)) {
      if (w.length < 3 || PARADAS.has(w)) continue;
      out.push(w.length > 6 ? w.slice(0, 6) : w);   // radical simples: transferencia ~ transferir
    }
    return out;
  }

  class Indice {
    constructor(passagens) {
      this.p = passagens;            // [{id, obra, p, t}]
      this.tf = []; this.len = []; this.df = new Map();
      for (const x of passagens) {
        const m = new Map();
        for (const w of tokens(x.t)) m.set(w, (m.get(w) || 0) + 1);
        this.tf.push(m); this.len.push(Array.from(m.values()).reduce((a, b) => a + b, 0));
        for (const w of m.keys()) this.df.set(w, (this.df.get(w) || 0) + 1);
      }
      this.avg = this.len.length ? this.len.reduce((a, b) => a + b, 0) / this.len.length : 1;
    }

    // frases: lista de textos (conceitos). Devolve as k melhores passagens, sem repetir a mesma página mais de 2 vezes.
    buscar(frases, k) {
      k = k || 20;
      const q = new Set();
      for (const f of frases) for (const w of tokens(f)) q.add(w);
      if (!q.size || !this.p.length) return [];
      const N = this.p.length, k1 = 1.5, b = 0.75;
      const pont = [];
      for (let i = 0; i < N; i++) {
        let s = 0;
        const m = this.tf[i];
        for (const w of q) {
          const f = m.get(w); if (!f) continue;
          const df = this.df.get(w) || 0;
          const idf = Math.log(1 + (N - df + 0.5) / (df + 0.5));
          s += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * this.len[i] / this.avg));
        }
        if (s > 0) pont.push([s, i]);
      }
      pont.sort((a, c) => c[0] - a[0]);
      const usadas = new Map(), res = [];
      for (const [s, i] of pont) {
        const x = this.p[i], chave = x.obra + '|' + x.p;
        if ((usadas.get(chave) || 0) >= 2) continue;
        usadas.set(chave, (usadas.get(chave) || 0) + 1);
        res.push(Object.assign({ pontos: s }, x));
        if (res.length >= k) break;
      }
      return res;
    }
  }

  function recorte(texto, limite) {
    limite = limite || 420;
    if (texto.length <= limite) return texto;
    const corte = texto.slice(0, limite);
    const fim = Math.max(corte.lastIndexOf('. '), corte.lastIndexOf('? '), corte.lastIndexOf('! '));
    if (fim > limite * 0.5) return corte.slice(0, fim + 1);
    return corte.slice(0, corte.lastIndexOf(' ')).trimEnd() + '…';
  }

  // Citação com o trecho COPIADO da obra (nunca escrito pelo modelo).
  function citacao(obra, passagem, limite) {
    const quem = [obra.autor, obra.titulo].filter(Boolean).join(', ');
    const un = obra.unidade || 'p.';
    return '“' + recorte(passagem.t, limite) + '” (' + quem + ', ' + un + ' ' + passagem.p + (un === 'p.' ? ' do arquivo' : '') + ')';
  }

  function formatarReferencias(aceitas) {
    return aceitas.map((s, i) => (i + 1) + '. ' + s.citacao + (s.tempo ? ' · sessão [' + s.tempo + ']' : '') +
      (s.nota ? '\n   Hipótese de leitura: ' + s.nota : '')).join('\n');
  }

  /* ───────────── Word (.docx) ───────────── */
  function xmlEscapar(s) {
    return s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
      .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '');
  }

  function runs(texto, base) {
    base = base || '';
    const out = [];
    const partes = texto.split(/(\*\*[^*]+\*\*)/);
    const run = (t, extra) => out.push('<w:r><w:rPr>' + base + extra + '</w:rPr><w:t xml:space="preserve">' + xmlEscapar(t) + '</w:t></w:r>');
    for (const p of partes) {
      if (p.startsWith('**') && p.endsWith('**') && p.length > 4) { run(p.slice(2, -2), '<w:b/>'); continue; }
      let ultimo = 0;
      const re = /(?<![*\w])\*([^*\n]+)\*(?![*\w])/g;
      let m;
      while ((m = re.exec(p))) {
        if (m.index > ultimo) run(p.slice(ultimo, m.index), '');
        run(m[1], '<w:i/>');
        ultimo = m.index + m[0].length;
      }
      if (ultimo < p.length) run(p.slice(ultimo), '');
    }
    return out.join('');
  }

  function paragrafo(conteudo, props) { return '<w:p><w:pPr>' + (props || '') + '</w:pPr>' + conteudo + '</w:p>'; }

  const AVISO_RASCUNHO = 'RASCUNHO gerado com apoio de IA, a partir de texto fornecido pela analista. ' +
    'Revise, corrija e valide antes de assinar ou arquivar. (Apague este aviso ao finalizar.)';

  function markdownParaXml(md, incluirAviso) {
    const corpo = [];
    if (incluirAviso) {
      corpo.push(paragrafo(runs(AVISO_RASCUNHO, '<w:i/><w:color w:val="B02A2A"/><w:sz w:val="18"/>'), '<w:spacing w:after="160"/>'));
    }
    for (const bruto of md.split(/\r?\n/)) {
      const linha = bruto.replace(/\s+$/, '');
      if (!linha.trim()) continue;
      let m;
      if (linha.startsWith('### ')) corpo.push(paragrafo(runs(linha.slice(4).trim(), '<w:b/><w:sz w:val="24"/>'), '<w:keepNext/><w:spacing w:before="200" w:after="60"/>'));
      else if (linha.startsWith('## ')) corpo.push(paragrafo(runs(linha.slice(3).trim(), '<w:b/><w:color w:val="2F6F6B"/><w:sz w:val="28"/>'), '<w:keepNext/><w:spacing w:before="280" w:after="80"/>'));
      else if (linha.startsWith('# ')) corpo.push(paragrafo(runs(linha.slice(2).trim(), '<w:b/><w:sz w:val="34"/>'), '<w:keepNext/><w:spacing w:before="120" w:after="160"/>'));
      else if ((m = linha.match(/^\s*[-*•]\s+(.*)$/))) corpo.push(paragrafo(runs('•\u00a0\u00a0' + m[1]), '<w:spacing w:after="60"/><w:ind w:left="567" w:hanging="283"/>'));
      else if ((m = linha.match(/^\s*(\d+[.)])\s+(.*)$/))) corpo.push(paragrafo(runs(m[1] + '\u00a0' + m[2]), '<w:spacing w:after="60"/><w:ind w:left="567" w:hanging="340"/>'));
      else if (linha.trimStart().startsWith('>')) corpo.push(paragrafo(runs(linha.trimStart().slice(1).trim(), '<w:i/>'), '<w:spacing w:after="100"/><w:ind w:left="567"/>'));
      else corpo.push(paragrafo(runs(linha.trim()), '<w:spacing w:after="100"/>'));
    }
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' + corpo.join('') +
      '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>';
  }

  const ESTILOS = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">' +
    '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri" w:eastAsia="Calibri"/><w:sz w:val="22"/><w:lang w:val="pt-BR"/></w:rPr></w:rPrDefault>' +
    '<w:pPrDefault><w:pPr><w:spacing w:after="100" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>' +
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>';

  // JSZip é passado de fora (vem do cdnjs no navegador; do npm nos testes).
  async function montarDocx(JSZip, md, incluirAviso) {
    const z = new JSZip();
    z.file('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' +
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>' +
      '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>' +
      '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>');
    z.file('_rels/.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
      '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>');
    z.file('word/_rels/document.xml.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
      '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>');
    z.file('word/styles.xml', ESTILOS);
    z.file('word/document.xml', markdownParaXml(md, incluirAviso));
    return z.generateAsync({ type: 'uint8array', compression: 'DEFLATE' });
  }

  /* ───────────── conferência de envio ───────────── */
  // Devolve a lista de motivos que impedem o envio. Vazia = pode enviar.
  function conferirEnvio(partes, nomesPaciente, outrosNomes, termo) {
    const problemas = [];
    for (const [rotuloParte, texto] of partes) {
      if (!texto || !texto.trim()) continue;
      const r = anonimizar(texto, nomesPaciente, outrosNomes, termo);
      if (r.total) problemas.push(rotuloParte + ': ainda há ' + r.total + ' nome(s) ou dado(s) pessoal(is) (' + Object.keys(r.contagem).join(', ') + ')');
    }
    return problemas;
  }

  const api = {
    dobrar, contarPalavras, anonimizar, linhas, entradas, instrucoesGerais, preencherCabecalho, montarPrompt,
    limparTexto, segmentarPassagens, empacotar, tokens, Indice, recorte, citacao, formatarReferencias,
    markdownParaXml, montarDocx, conferirEnvio, AVISO_RASCUNHO, bytesUtf8,
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else raiz.Nucleo = api;
})(typeof window !== 'undefined' ? window : globalThis);
