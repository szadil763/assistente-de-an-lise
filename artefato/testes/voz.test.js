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
  const fala = (txt, fin) => pg.evaluate(([t, f]) => { const r = window.__r; const res = [Object.assign([{ transcript: t }], { isFinal: f })]; r.onresult({ resultIndex: 0, results: res }); }, [txt, fin]);
  await fala('bom dia', false); console.log('parcial:', await pg.inputValue('#f-transcricao'));
  await fala('bom dia, como você está', true);
  await pg.waitForTimeout(100);
  await pg.evaluate(() => { window.__r.onend(); }); // reinício automático
  await fala('estou cansada', true);
  console.log('texto:', JSON.stringify(await pg.inputValue('#f-transcricao')));
  await pg.click('#b-gravar'); await pg.waitForTimeout(200);
  console.log('estado:', await pg.textContent('#c-gravar'), await pg.textContent('#b-gravar'), erros);
  await b.close();
})();
