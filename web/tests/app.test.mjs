import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

import {
  ApiError,
  buildCsv,
  businessDateISO,
  convertCurrency,
  sliceSeriesByRange,
  classifyCreateResult,
  createAnalysisLoader,
  createApiClient,
  groupByMap,
  importTransactions,
} from '../app.js';

test('businessDateISO respeta el día de Buenos Aires en el borde UTC', () => {
  assert.equal(businessDateISO(new Date('2026-07-21T00:30:00Z')), '2026-07-20');
  assert.equal(businessDateISO(new Date('2026-07-21T02:59:59Z')), '2026-07-20');
  assert.equal(businessDateISO(new Date('2026-07-21T03:00:00Z')), '2026-07-21');
});

test('classifyCreateResult sólo reconoce creado y duplicado explícitos', () => {
  assert.equal(classifyCreateResult({ status: 'ok' }), 'created');
  assert.equal(classifyCreateResult({ status: 'created' }), 'created');
  assert.equal(classifyCreateResult({ status: 'duplicado' }), 'duplicate');
  assert.throws(() => classifyCreateResult({ detail: 'validación fallida' }), (error) => (
    error instanceof ApiError && error.kind === 'error'
  ));
});

function apiFor(responseFactory) {
  return createApiClient({
    getBaseUrl: () => 'https://example.test/api',
    fetchImpl: async () => responseFactory(),
  });
}

test('el cliente HTTP devuelve JSON 2xx y clasifica 422 como rejected', async () => {
  const ok = apiFor(() => new Response(JSON.stringify({ status: 'ok' }), {
    status: 201,
    headers: { 'Content-Type': 'application/json' },
  }));
  assert.deepEqual(await ok('/tx'), { status: 'ok' });

  const rejected = apiFor(() => new Response(JSON.stringify({
    detail: [{ loc: ['body', 'monto'], msg: 'debe ser mayor a cero' }],
  }), {
    status: 422,
    headers: { 'Content-Type': 'application/json' },
  }));
  await assert.rejects(rejected('/tx'), (error) => (
    error instanceof ApiError
      && error.kind === 'rejected'
      && error.status === 422
      && error.message === 'monto: debe ser mayor a cero'
  ));
});

test('el cliente HTTP clasifica 5xx, texto inválido y red como error', async () => {
  const server = apiFor(() => new Response('Internal Server Error', { status: 500 }));
  await assert.rejects(server('/tx'), (error) => error instanceof ApiError && error.kind === 'error');

  const invalidSuccess = apiFor(() => new Response('<html>no json</html>', { status: 200 }));
  await assert.rejects(invalidSuccess('/tx'), (error) => error instanceof ApiError && error.kind === 'error');

  const network = createApiClient({
    getBaseUrl: () => 'https://example.test/api',
    fetchImpl: async () => { throw new Error('offline'); },
  });
  await assert.rejects(network('/tx'), (error) => error instanceof ApiError && error.kind === 'error');
});

test('el cliente usa la cookie de sesión y nunca envía X-API-Key', async () => {
  let request;
  const client = createApiClient({
    getBaseUrl: () => 'https://example.test/api',
    fetchImpl: async (_url, options) => {
      request = options;
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    },
  });

  await client('/resumen');

  assert.equal(request.credentials, 'same-origin');
  assert.equal(Object.hasOwn(request.headers, 'X-API-Key'), false);
});

test('importTransactions mantiene contadores separados', async () => {
  const outcomes = [
    'created',
    'duplicate',
    new ApiError('rejected', 'inválido', { status: 422 }),
    new ApiError('error', 'offline'),
  ];
  const counts = await importTransactions([0, 1, 2, 3], async (index) => {
    const outcome = outcomes[index];
    if (outcome instanceof Error) throw outcome;
    return outcome;
  });
  assert.deepEqual(counts, { created: 1, duplicate: 1, rejected: 1, error: 1 });
});

test('Análisis acepta una base vacía sin recargar desde el render', async () => {
  let calls = 0;
  const states = [];
  let release;
  const waiting = new Promise((resolve) => { release = resolve; });
  const loader = createAnalysisLoader({
    fetchTransactions: async () => {
      calls += 1;
      await waiting;
      return [];
    },
    onStateChange: (state) => states.push(state.status),
  });

  const first = loader.load();
  const second = loader.load();
  assert.strictEqual(first, second, 'las cargas simultáneas comparten la misma promesa');
  release();
  assert.deepEqual(await first, []);
  assert.equal(calls, 1);
  assert.deepEqual(loader.getState(), { status: 'ready', data: [], error: null });

  loader.render();
  loader.render();
  assert.equal(calls, 1, 'render no dispara I/O aunque data sea []');
  assert.deepEqual(states, ['loading', 'ready', 'ready', 'ready']);
});

test('groupByMap trata __proto__ y constructor como datos normales', () => {
  const groups = groupByMap([
    { key: '__proto__', value: 1 },
    { key: 'constructor', value: 2 },
    { key: '__proto__', value: 3 },
  ], (item) => item.key);
  assert.deepEqual(groups.get('__proto__').map((item) => item.value), [1, 3]);
  assert.deepEqual(groups.get('constructor').map((item) => item.value), [2]);
});

test('convertCurrency usa la punta correcta en cada dirección', () => {
  const quote = { code: 'blue', name: 'Blue', buy: 1530, sell: 1550 };

  // Comprar dólares se paga a la venta.
  const toUsd = convertCurrency(155000, quote, 'ARS_USD');
  assert.equal(toUsd.result, 100);
  assert.equal(toUsd.rate, 1550);
  assert.equal(toUsd.side, 'venta');

  // Vender dólares se cobra a la compra.
  const toArs = convertCurrency(100, quote, 'USD_ARS');
  assert.equal(toArs.result, 153000);
  assert.equal(toArs.side, 'compra');
});

test('convertCurrency devuelve null ante montos o cotizaciones inválidos', () => {
  const quote = { code: 'blue', buy: 1530, sell: 1550 };
  for (const amount of ['', 'abc', 0, -5, null]) {
    assert.equal(convertCurrency(amount, quote, 'ARS_USD'), null);
  }
  assert.equal(convertCurrency(1000, null, 'ARS_USD'), null);
  assert.equal(convertCurrency(1000, { buy: 0, sell: 0 }, 'ARS_USD'), null);
  // Cotización con una sola punta: solo sirve para esa dirección.
  assert.equal(convertCurrency(1000, { buy: 1530, sell: null }, 'ARS_USD'), null);
  assert.equal(convertCurrency(1000, { buy: 1530, sell: null }, 'USD_ARS').result, 1530000);
});

test('sliceSeriesByRange recorta por fecha y adelgaza series largas', () => {
  const now = new Date('2026-07-24T12:00:00Z');
  // Serie diaria que termina hoy, como los datos reales (sin fechas futuras).
  const points = Array.from({ length: 400 }, (_, i) => {
    const d = new Date('2026-07-24T00:00:00Z');
    d.setUTCDate(d.getUTCDate() - (399 - i));
    return { date: d.toISOString().slice(0, 10), value: 1000 + i };
  });

  // 1 semana = 7 días hacia atrás desde el 24/07.
  const week = sliceSeriesByRange(points, '1s', { now });
  assert.ok(week.every((p) => p.date >= '2026-07-17'));
  assert.ok(week.length > 0 && week.length <= 8);

  // max no recorta por fecha, pero adelgaza a <= maxPoints y conserva el último.
  const full = sliceSeriesByRange(points, 'max', { now, maxPoints: 100 });
  assert.ok(full.length <= 101);
  assert.equal(full[full.length - 1].date, points[points.length - 1].date);

  // Pocos puntos dentro del rango se devuelven intactos (sin adelgazar).
  const small = sliceSeriesByRange(points.slice(-5), '1a', { now });
  assert.equal(small.length, 5);
});

test('buildCsv escapa celdas peligrosas y usa formato Excel es-AR', () => {
  const csv = buildCsv([
    {
      fecha: '2026-07-23', tipo: 'gasto', monto: '1500.50', moneda: 'ARS',
      cuenta: 'efectivo', categoria: 'comida',
      beneficiario: 'Kiosco "El Túnel"; centro', descripcion: 'línea1\nlínea2', nota: null,
    },
  ]);

  assert.ok(csv.startsWith('﻿'), 'lleva BOM para Excel');
  const [header, row] = csv.slice(1).split('\r\n');
  assert.equal(header, 'fecha;tipo;monto;moneda;cuenta;categoria;beneficiario;descripcion;nota');
  assert.ok(row.includes('1500,50'), 'decimal con coma');
  assert.ok(row.includes('"Kiosco ""El Túnel""; centro"'), 'comillas y ; escapados');
  assert.ok(row.includes('"línea1\nlínea2"'), 'saltos de línea encerrados');
  assert.ok(row.endsWith(';'), 'nota null queda vacía');
});

test('el frontend no contiene sinks HTML ni handlers inline', async () => {
  const [html, app] = await Promise.all([
    readFile(new URL('../index.html', import.meta.url), 'utf8'),
    readFile(new URL('../app.js', import.meta.url), 'utf8'),
  ]);

  for (const source of [html, app]) {
    assert.doesNotMatch(source, /\.innerHTML\b|\.outerHTML\b|insertAdjacentHTML\b|document\.write\b/);
  }
  assert.doesNotMatch(html, /\son[a-z]+\s*=/i);
  assert.doesNotMatch(html, /<script(?![^>]*\bsrc=)/i);
  // CSP: todo recurso (script/estilo) vive en el mismo origen; nada de CDNs.
  // Los <a href> externos siguen permitidos: son navegación, no recursos.
  assert.doesNotMatch(html, /<script[^>]*\bsrc="https?:\/\//i, 'scripts externos rompen la CSP self');
  assert.doesNotMatch(html, /<link[^>]*\bhref="https?:\/\//i, 'estilos externos rompen la CSP self');
  assert.match(app, /\.textContent\s*=/);
  assert.match(app, /\.value\s*=/);
  assert.match(app, /addEventListener\(/);
  assert.doesNotMatch(app, /setItem\(['"]tf_key['"]/);

  const htmlIds = new Set([...html.matchAll(/\bid="([^"]+)"/g)].map((match) => match[1]));
  const referencedIds = [...app.matchAll(/(?<!\.)\bget\('([^']+)'\)/g)].map((match) => match[1]);
  const missingIds = [...new Set(referencedIds.filter((id) => !htmlIds.has(id)))];
  assert.deepEqual(missingIds, [], `IDs referenciados pero ausentes: ${missingIds.join(', ')}`);
});
