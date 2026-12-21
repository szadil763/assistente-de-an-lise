const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const JSZip = require('jszip');
const N = require('../js/nucleo.js');
global.window = {};
eval(fs.readFileSync(path.join(__dirname, '../js/dados.js'), 'utf8'));
const D = window.DADOS;

test('anonimiza nomes, apelidos, rótulos e padrões como o app em Python', () => {
  const r = N.anonimizar('A Maria falou. Carlos ligou: carlos@x.com, CPF 123.456.789-09, (11) 91234-5678.', ['Maria'], ['Carlos = marido'], 'paciente');
  assert.strictEqual(r.texto, 'A [PACIENTE] falou. [MARIDO] ligou: [EMAIL], CPF [CPF], [TELEFONE].');
  assert.strictEqual(r.total, 5);
  // acentos e maiúsculas são ignorados ao procurar
  assert.strictEqual(N.anonimizar('LÚCIA e lucia', ['Lúcia'], [], 'analisando').texto, '[ANALISANDO] e [ANALISANDO]');
  // não troca dentro de outra palavra
  assert.strictEqual(N.anonimizar('Anabela e Ana', [], ['Ana'], 'paciente').texto, 'Anabela e [NOME A]');
});

test('piloto: texto anonimizado sem nenhum nome e conferência passa', () => {
  const P = D.PILOTO;
  const r = N.anonimizar(P.transcricao, N.linhas(P.nomesPaciente), N.linhas(P.outrosNomes), 'paciente');
  for (const nome of ['Lúcia', 'Helena', 'Rogério', 'Clara', 'Santa Luzia', 'São Carlos']) assert.ok(!r.texto.includes(nome), nome);
  assert.deepStrictEqual(N.conferirEnvio([['transcrição', r.texto]], N.linhas(P.nomesPaciente), N.linhas(P.outrosNomes), 'paciente'), []);
  const falhas = N.conferirEnvio([['notas', 'Falei com a Helena']], [], ['Helena = mãe'], 'paciente');
  assert.strictEqual(falhas.length, 1);
});

test('todos os modelos e o pedido saem completos', () => {
  const meta = { codigo: 'P-1', sessao: '3', data: '20/12/2026', duracao: '50 min', termo: 'paciente', finalidade: 'Escola' };
  for (const tipo of Object.keys(D.MODELOS)) {
    const p = N.montarPrompt(tipo, { modelo: D.MODELOS[tipo], instrucoes: D.INSTRUCOES, meta, notas: 'nota', transcricao: '[00:01] oi', referencias: '', historico: '' });
    assert.ok(p.usuario.includes('P-1') && p.usuario.includes('[00:01] oi'), tipo);
    assert.ok(!/\{(codigo|sessao|data|duracao|finalidade)\}/.test(p.usuario), tipo + ' ficou com marcador');
    assert.strictEqual(p.usuario.includes('[nenhuma selecionada]'), ['supervisao', 'laudo', 'analise'].includes(tipo));
    assert.strictEqual(p.usuario.includes('HISTÓRICO DE SESSÕES ANTERIORES: [nenhum salvo]'), ['evolucao', 'laudo'].includes(tipo));
  }
  assert.ok(N.instrucoesGerais(D.INSTRUCOES, 'analisando').includes('[ANALISANDO]'));
});

test('segmenta, empacota e busca nas obras (BM25 em português)', () => {
  const pass = N.segmentarPassagens([{ p: 1, texto: D.PILOTO.textoObra }], 60, 10);
  assert.ok(pass.length >= 4);
  const blocos = N.empacotar(pass, 800);
  assert.ok(blocos.length >= 2 && blocos.every((b) => N.bytesUtf8(JSON.stringify(b)) < 1200));
  const idx = new N.Indice(pass.map((x, i) => ({ id: 'o:' + i, obra: 'o', p: x.p, t: x.t })));
  const r = idx.buscar(['silêncio da mãe como castigo', 'reparação'], 3);
  assert.ok(r.length >= 1 && /silêncio|repara/i.test(r[0].t), r[0] && r[0].t);
  assert.deepStrictEqual(idx.buscar(['palavraquenaoexiste'], 3), []);
  // a citação é cópia literal, cortada no fim de uma frase ou palavra
  const c = N.citacao({ autor: 'Autoria fictícia', titulo: 'Exemplo', unidade: 'p.' }, { p: 7, t: pass[0].t }, 200);
  assert.ok(c.startsWith('“') && c.includes('Autoria fictícia, Exemplo, p. 7 do arquivo'));
  assert.ok(pass[0].t.startsWith(c.slice(1, 40)));
});

test('gera .docx que o Word (python-docx) consegue abrir', async () => {
  const md = '# Registro de Atendimento\n\n## Identificação\n- Paciente (código): P-1\n- Data: **20/12/2026**\n\n## Resumo\nTexto com *ênfase*, acentuação & símbolos <ok>.\n1. primeiro\n> citação “aqui” [12:34]\n';
  const bytes = await N.montarDocx(JSZip, md, true);
  const arq = path.join(__dirname, 'saida'); fs.mkdirSync(arq, { recursive: true });
  const f = path.join(arq, 'teste.docx'); fs.writeFileSync(f, bytes);
  const out = execFileSync('python3', ['-c', `
import docx,sys
d=docx.Document(sys.argv[1]); t=[p.text for p in d.paragraphs]
print("\\n".join(t))`, f], { encoding: 'utf8' });
  assert.ok(out.includes('RASCUNHO gerado') && out.includes('Registro de Atendimento') && out.includes('Paciente (código): P-1'));
  assert.ok(out.includes('Texto com ênfase, acentuação & símbolos <ok>.') && out.includes('citação “aqui” [12:34]'));
});
