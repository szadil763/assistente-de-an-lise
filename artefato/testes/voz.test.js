const { chromium } = require(require('path').join(process.env.GLOBAL_NM, 'playwright'));
const path = require('path');
(async () => {
  const b = await chromium.launch(); const pg = await b.newPage(); const erros = [];
  pg.on('pageerror', (e) => erros.push(String(e)));
  await pg.route('**/*', (rt) => { const u = rt.request().url();
    if (u.includes('jszip')) return rt.fulfill({ path: 'node_modules/jszip/dist/jszip.min.js', contentType: 'text/javascript' });
    if (u.includes('pdf.min.js')) return rt.fulfill({ path: 'node_modules/pdfjs-dist/build/pdf.min.js', contentType: 'text/javascript' });
    if (u.startsWith('file://')) return rt.continue(); return rt.abort(); });
  await pg.addInitScript(() => {
    window.SpeechRecognition = class { start() { window.__r = this; this.n = (this.n || 0); } stop() { setTimeout(() => this.onend && this.onend(), 0); } };
  });
  await pg.goto('file://' + path.resolve(__dirname, '..', 'index.html'));
  await pg.waitForTimeout(500);
  await pg.click('#b-gravar');
  const fala = (txt, fin) => pg.evaluate(([t, f]) => { const r = window.__r; r.onresult({ resultIndex: 0, results: [Object.assign([{ transcript: t }], { isFinal: f })] }); }, [txt, fin]);
  for (let k = 0; k < 40; k++) { await fala('frase ' + k, true); await pg.evaluate(() => window.__r.onend()); await pg.waitForTimeout(260); }
  let t = await pg.inputValue('#f-transcricao'); console.log('após 40 reinícios:', t.split('frase').length - 1, 'frases; ainda gravando:', (await pg.textContent('#b-gravar')).includes('Parar'));
  for (let k = 0; k < 9; k++) { await pg.evaluate(() => { window.__r.onerror({ error: 'network' }); window.__r.onend(); }); await pg.waitForTimeout(300); }
  await pg.waitForTimeout(4500);
  console.log('após rede caída:', await pg.textContent('#c-gravar'), '|', await pg.textContent('#b-gravar'));
  await pg.click('#b-gravar'); await fala('de volta', true);
  console.log('retomou:', (await pg.inputValue('#f-transcricao')).slice(-40).replace(/\n/g,' / '), erros);
  await b.close();
})();
