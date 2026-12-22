const { chromium } = require(require('path').join(process.env.GLOBAL_NM,'playwright'));
const fs = require('fs'), path = require('path');
const R = path.resolve(__dirname, '..');
const mime = { '.js': 'text/javascript', '.html': 'text/html' };
(async () => {
  const b = await chromium.launch(); const pg = await b.newPage();
  const erros = []; pg.on('pageerror', (e) => erros.push(String(e))); pg.on('console', (m) => { if (m.type() === 'error') erros.push(m.text()); });
  await pg.route('**/*', (rt) => {
    const u = rt.request().url();
    if (u.includes('jszip')) return rt.fulfill({ path: 'node_modules/jszip/dist/jszip.min.js', contentType: 'text/javascript' });
    if (u.includes('pdf.worker')) return rt.fulfill({ path: 'node_modules/pdfjs-dist/build/pdf.worker.min.js', contentType: 'text/javascript' });
    if (u.includes('pdf.min.js')) return rt.fulfill({ path: 'node_modules/pdfjs-dist/build/pdf.min.js', contentType: 'text/javascript' });
    if (u.startsWith('file://') || u.startsWith('http://t/')) {
      const f = path.join(R, u.replace(/^(file:\/\/|http:\/\/t\/)/, '').replace(/^.*artefato\//, ''));
      return rt.fulfill({ path: f, contentType: mime[path.extname(f)] || 'text/plain' });
    }
    return rt.abort();
  });
  await pg.addInitScript(() => {
    const store = new Map(); const saved = []; window.__saved = saved; window.__prompts = [];
    const snap = (p) => ({ id: p.split('/').pop(), exists: store.has(p), data: () => store.get(p) });
    const col = (p) => ({ doc: (i) => docRef(p + '/' + i), get: async () => ({ docs: [...store.keys()].filter((k) => k.startsWith(p + '/') && !k.slice(p.length + 1).includes('/')).map(snap) }) });
    const docRef = (p) => ({ get: async () => snap(p), set: async (d) => { store.set(p, JSON.parse(JSON.stringify(d))); }, delete: async () => { store.delete(p); }, collection: (n) => col(p + '/' + n) });
    const sample = async (inp, o) => { window.__prompts.push(inp); const t = 'Texto gerado de teste.'; o && o.onText && o.onText({ text: t, delta: t }); return { text: t, truncated: false }; };
    sample.json = async (inp) => { window.__prompts.push(inp); if (inp.includes('expressões curtas')) return ['culpa', 'reparação', 'silêncio materno']; return [{ id: 'P1', tempo: '01:00', hipotese: 'Talvez haja culpa.', ponderacao: 'Sustenta X.', pergunta: 'E se?' }]; };
    window.claude = { use: async (n) => ({ sample, db: { doc: docRef, collection: col }, downloads: { save: async (f) => { saved.push(f.filename); } }, user: { id: async () => 'u1' } })[n] || null };
  });
  await pg.goto('file://' + path.join(R, 'index.html'));
  await pg.waitForTimeout(800);
  console.log('ERROS0', erros, await pg.evaluate(()=>[...document.querySelectorAll('.painel')].map(p=>p.id+':'+p.hidden)));await pg.click('[data-aba=sessao]'); await pg.click('#b-piloto'); await pg.waitForTimeout(600);
  console.log('piloto:', await pg.textContent('#info-piloto'));
  await pg.click('#b-anonimizar'); console.log('anon:', await pg.textContent('#c-anon'));
  await pg.click('[data-aba=obras]'); await pg.setInputFiles('#f-obras', 'saida/obra.pdf'); await pg.click('#b-add-obras'); await pg.waitForTimeout(2500);
  console.log('obras:', (await pg.textContent('#lista-obras')).slice(0, 200), '|', await pg.textContent('#aviso-obras'));
  await pg.click('[data-aba=obras]'); await pg.click('#b-buscar'); await pg.waitForTimeout(1200);
  console.log('busca:', (await pg.textContent('#res-sug')).slice(0, 300), '|', await pg.textContent('#aviso-busca'));
  const cx = pg.locator('#res-sug input[type=checkbox]').first(); if (await cx.count()) await cx.check();
  await pg.click('[data-aba=docs]'); await pg.locator('#sel-docs input[value=analise]').check(); await pg.click('#b-gerar'); await pg.waitForTimeout(5000);
  await pg.locator('#card-prontuario button', { hasText: 'Word' }).click(); await pg.waitForTimeout(500);
  console.log('baixado:', await pg.evaluate(() => window.__saved));
  const prompts = await pg.evaluate(() => window.__prompts.join('\n'));
  console.log('vazou nome?', /Lúcia|Helena|Rogério|Luzinha/i.test(prompts) ? 'SIM' : 'não', prompts.length);
  await pg.click('[data-aba=memoria]'); await pg.check('#f-guardar-texto'); await pg.click('#b-resumo'); await pg.waitForTimeout(500); await pg.click('#b-salvar-mem'); await pg.waitForTimeout(300);
  const bs = pg.locator('#lista-mem .item').last().locator('button');
  console.log('botões:', await bs.allTextContents());
  await bs.nth(1).click(); await pg.waitForTimeout(300);
  console.log('sessão inteira:', (await pg.locator('#lista-mem textarea').inputValue()).slice(0, 60).replace(/\n/g, ' '));
  await bs.nth(0).click(); await pg.waitForTimeout(200);
  console.log('resumo aberto:', (await pg.locator('#lista-mem textarea').inputValue()).slice(0, 50));
  await pg.locator('#lista-mem .item').first().locator('button').nth(1).click(); await pg.waitForTimeout(300); console.log('piloto antiga:', (await pg.locator('#lista-mem textarea').first().inputValue()).slice(0,60).replace(/\n/g,' '));
  const ant = pg.locator('#lista-mem .item').first().locator('button').nth(1);
  
  await pg.locator('#lista-mem .item').first().locator('button').nth(1).click(); await pg.waitForTimeout(200);
  await pg.locator('#lista-mem .item').last().locator('button').nth(1).click(); await pg.waitForTimeout(300); await pg.locator('#lista-mem button', { hasText: 'Apagar só o texto' }).click(); await pg.waitForTimeout(300);
  console.log('após apagar texto, desabilitado =', await pg.locator('#lista-mem .item').last().locator('button').nth(1).isDisabled());
  console.log('mem:', (await pg.textContent('#lista-mem')).slice(0, 150));
  await pg.screenshot({ path: 'saida/tela.png', fullPage: true });
  console.log('ERROS:', erros);
  await b.close();
})();
