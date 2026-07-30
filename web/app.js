export const BUSINESS_TIME_ZONE = 'America/Argentina/Buenos_Aires';

export const PULSE_INFO = Object.freeze({
  'dollar.overview': ['Tipos de dólar', 'Cada tarjeta representa un mercado o uso distinto. Compra es lo que pagan por tus dólares; venta, lo que cuesta comprarlos.'],
  'dollar.oficial': ['Dólar oficial', 'Referencia bancaria regulada. Es la base de varias cotizaciones, pero no siempre es el precio final que paga una persona.'],
  'dollar.blue': ['Dólar blue', 'Cotización del mercado informal. Sirve como referencia de la brecha, no como recomendación de operación.'],
  'dollar.bolsa': ['Dólar MEP', 'Tipo de cambio legal obtenido comprando y vendiendo títulos dentro de Argentina.'],
  'dollar.contadoconliqui': ['Dólar CCL', 'Tipo de cambio implícito en títulos que permite mover valor entre el mercado local y el exterior.'],
  'dollar.mayorista': ['Dólar mayorista', 'Referencia del mercado entre bancos y grandes operadores; influye en comercio exterior y precios.'],
  'dollar.tarjeta': ['Dólar tarjeta', 'Costo estimado para consumos en moneda extranjera con tarjeta, incluyendo los recargos vigentes.'],
  'dollar.cripto': ['Dólar cripto', 'Precio implícito al intercambiar pesos por stablecoins vinculadas al dólar. Opera todos los días.'],
  'market.overview': ['Mercados', 'Muestra referencias demoradas de BYMA y riesgo país. La variación es contra el cierre anterior y no implica una recomendación.'],
  'market.MERVAL': ['S&P Merval', 'Principal índice de acciones argentinas. Resume el movimiento de las empresas locales más grandes y líquidas.'],
  'market.RIESGO_PAIS': ['Riesgo país', 'Diferencia de rendimiento frente a bonos de Estados Unidos, expresada en puntos básicos. Cuanto más alto, mayor riesgo percibido.'],
  'market.GGAL': ['Grupo Galicia · GGAL', 'Acción líder del sector financiero argentino. El precio mostrado corresponde a la referencia BYMA a 24 horas.'],
  'market.YPFD': ['YPF · YPFD', 'Acción local de YPF. Suele reflejar expectativas sobre energía, regulación y actividad económica.'],
  'market.PAMP': ['Pampa Energía · PAMP', 'Acción líder vinculada a generación, transmisión y producción de energía.'],
  'market.BMA': ['Banco Macro · BMA', 'Acción líder bancaria. Puede reaccionar a tasas, crédito, liquidez y expectativas sobre la economía local.'],
  'market.AL30': ['Bono AL30', 'Bono soberano argentino bajo ley local con vencimiento en 2030. La tarjeta muestra precio y variación diaria en BYMA.'],
  'market.GD30': ['Bono GD30', 'Bono soberano argentino bajo ley extranjera con vencimiento en 2030. Es una referencia habitual para leer deuda y riesgo argentino.'],
  'market.AL35': ['Bono AL35', 'Bono soberano argentino bajo ley local con vencimiento en 2035. Su precio cambia con tasas y riesgo argentino.'],
  'market.AE38': ['Bono AE38', 'Bono soberano argentino bajo ley local con vencimiento en 2038. Es una referencia de deuda de mayor plazo.'],
  'bond.explorer': ['Explorador de bonos', 'Cada fila es una combinación de especie, moneda y plazo de liquidación. Último es el precio operado; compra y venta son las mejores puntas informadas. Los datos de BYMA tienen demora.'],
  'bond.quote': ['Bono fijado', 'Esta tarjeta corresponde a una variante que elegiste en el explorador. El ticker, la moneda y el plazo de liquidación identifican exactamente qué cotización estás mirando.'],
  'indicator.overview': ['Señales del BCRA', 'Variables monetarias oficiales. Ayudan a leer liquidez, inflación, tasas y capacidad de intervención, pero deben analizarse en conjunto.'],
  'indicator.reservas': ['Reservas internacionales', 'Activos externos informados por el BCRA. El total no equivale necesariamente a reservas de libre disponibilidad.'],
  'indicator.tasa': ['Tasa de política', 'Referencia de política monetaria. Una tasa más alta suele encarecer el crédito y remunerar más el ahorro en pesos.'],
  'indicator.uva': ['UVA', 'Unidad que se actualiza por inflación mediante el CER. Se usa, por ejemplo, en créditos y depósitos ajustables.'],
  'indicator.cer': ['CER', 'Índice basado en inflación que actualiza capital de ciertos bonos, créditos y contratos.'],
  'indicator.tamar': ['TAMAR', 'Tasa mayorista de depósitos a plazo fijo en pesos. Funciona como referencia del costo del dinero para grandes montos.'],
  'indicator.base': ['Base monetaria', 'Billetes, monedas y reservas bancarias en el BCRA. Es una medida de la cantidad de dinero de alta potencia.'],
  'bcra.overview': ['Central de Deudores', 'Reúne financiaciones informadas mensualmente por bancos y otros proveedores de crédito. Situación 1 significa cumplimiento normal.'],
  'bcra.debt': ['Deuda informada', 'Saldo total reportado por las entidades. Puede incluir tarjeta, préstamo o financiación al día; no significa mora por sí solo.'],
  'bcra.entities': ['Entidades', 'Cantidad de bancos o proveedores que informaron una financiación para el último período disponible.'],
  'bcra.period': ['Último período', 'Mes más reciente publicado por el BCRA. La Central de Deudores no se actualiza en tiempo real.'],
  'news.overview': ['Noticias', 'Se muestran sólo título, fecha y fuente. Al tocar una noticia se abre la nota original en el medio que la publicó.'],
});

const DATE_PARTS_FORMATTER = new Intl.DateTimeFormat('en-US', {
  timeZone: BUSINESS_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

export function businessDateISO(now = new Date()) {
  const parts = new Map(
    DATE_PARTS_FORMATTER.formatToParts(now).map(({ type, value }) => [type, value]),
  );
  return `${parts.get('year')}-${parts.get('month')}-${parts.get('day')}`;
}

export function businessDateLabel(now = new Date()) {
  return now.toLocaleDateString('es-AR', {
    timeZone: BUSINESS_TIME_ZONE,
    weekday: 'long',
    day: 'numeric',
    month: 'long',
  });
}

export const CSV_COLUMNS = Object.freeze([
  'fecha', 'tipo', 'monto', 'moneda', 'cuenta', 'categoria',
  'beneficiario', 'descripcion', 'nota',
]);

export function buildCsv(rows) {
  // Separador ';' y decimales con coma: es lo que Excel es-AR abre sin pelear.
  const escapeCell = (value) => {
    const cell = String(value ?? '');
    return /[";\n\r]/.test(cell) ? `"${cell.replace(/"/g, '""')}"` : cell;
  };
  const lines = [CSV_COLUMNS.join(';')];
  for (const row of rows) {
    lines.push(CSV_COLUMNS.map((column) => (
      column === 'monto'
        ? String(row.monto ?? '').replace('.', ',')
        : escapeCell(row[column])
    )).join(';'));
  }
  return '\uFEFF' + lines.join('\r\n');
}

/**
 * Convierte entre ARS y USD con la punta correcta de la cotización:
 * comprar dólares se paga a la VENTA, venderlos se cobra a la COMPRA.
 * Devuelve null si la cotización necesaria no está disponible.
 */
export function convertCurrency(amount, quote, direction) {
  const value = Number(amount);
  if (!Number.isFinite(value) || value <= 0 || !quote) return null;
  const rate = Number(direction === 'ARS_USD' ? quote.sell : quote.buy);
  if (!Number.isFinite(rate) || rate <= 0) return null;
  return {
    result: direction === 'ARS_USD' ? value / rate : value * rate,
    rate,
    side: direction === 'ARS_USD' ? 'venta' : 'compra',
  };
}

export const DOLLAR_HISTORY_RANGES = Object.freeze({
  '1s': 7,
  '1m': 31,
  '3m': 93,
  '6m': 186,
  '1a': 366,
  '2a': 732,
  max: null,
});

/**
 * Recorta los puntos de una serie diaria al rango pedido y, si quedan demasiados,
 * los adelgaza con un paso regular para que el gráfico siga siendo fluido.
 * `points` viene ordenado por fecha ascendente (YYYY-MM-DD).
 */
export function sliceSeriesByRange(points, range, { now = new Date(), maxPoints = 800 } = {}) {
  const source = Array.isArray(points) ? points : [];
  const days = DOLLAR_HISTORY_RANGES[range];
  let sliced = source;
  if (days != null) {
    const cutoff = new Date(now.getTime() - days * 86400000);
    const cutoffISO = cutoff.toISOString().slice(0, 10);
    sliced = source.filter((point) => point.date >= cutoffISO);
  }
  if (sliced.length <= maxPoints) return sliced;
  const step = Math.ceil(sliced.length / maxPoints);
  const thinned = sliced.filter((_, index) => index % step === 0);
  const last = sliced[sliced.length - 1];
  if (thinned[thinned.length - 1] !== last) thinned.push(last);
  return thinned;
}

export class ApiError extends Error {
  constructor(kind, message, { status = 0, payload = null, cause = null } = {}) {
    super(message, cause ? { cause } : undefined);
    this.name = 'ApiError';
    this.kind = kind;
    this.status = status;
    this.payload = payload;
  }
}

export function apiDetail(payload, fallback = 'La API rechazó la operación') {
  const detail = payload && typeof payload === 'object' ? payload.detail : null;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => {
      if (!item || typeof item !== 'object') return String(item);
      const location = Array.isArray(item.loc) ? item.loc.slice(1).join('.') : '';
      return `${location ? `${location}: ` : ''}${item.msg || 'valor inválido'}`;
    });
    return messages.filter(Boolean).join('; ') || fallback;
  }
  if (typeof detail === 'string' && detail.trim()) return detail.trim();
  if (typeof payload === 'string' && payload.trim()) return payload.trim();
  return fallback;
}

export function createApiClient({ getBaseUrl, fetchImpl = globalThis.fetch, onUnauthorized = () => {} }) {
  if (typeof fetchImpl !== 'function') throw new TypeError('fetchImpl debe ser una función');

  return async function api(path, options = {}) {
    const headers = {
      ...(options.body == null ? {} : { 'Content-Type': 'application/json' }),
      ...(options.headers || {}),
    };

    let response;
    try {
      response = await fetchImpl(`${getBaseUrl().replace(/\/$/, '')}${path}`, {
        ...options,
        headers,
        credentials: 'same-origin',
      });
    } catch (cause) {
      throw new ApiError('error', 'No se pudo conectar con la API', { cause });
    }

    let raw = '';
    let payload = null;
    try {
      raw = await response.text();
      payload = raw ? JSON.parse(raw) : null;
    } catch (cause) {
      if (response.ok) {
        throw new ApiError('error', 'La API devolvió una respuesta inválida', {
          status: response.status,
          payload: raw,
          cause,
        });
      }
      payload = raw || null;
    }

    if (!response.ok) {
      if (response.status === 401) onUnauthorized();
      const kind = response.status >= 400 && response.status < 500 ? 'rejected' : 'error';
      throw new ApiError(kind, apiDetail(payload, `Error HTTP ${response.status}`), {
        status: response.status,
        payload,
      });
    }

    return payload;
  };
}

export function classifyCreateResult(payload) {
  const status = String(payload?.status || '').toLowerCase();
  if (status === 'ok' || status === 'created' || status === 'creado') return 'created';
  if (status === 'duplicate' || status === 'duplicado') return 'duplicate';
  throw new ApiError('error', 'La API devolvió un estado de creación desconocido', { payload });
}

export async function createTransaction(api, transaction) {
  try {
    return classifyCreateResult(await api('/tx', {
      method: 'POST',
      body: JSON.stringify(transaction),
    }));
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      const status = String(error.payload?.status || '').toLowerCase();
      if (status === 'duplicate' || status === 'duplicado') return 'duplicate';
    }
    throw error;
  }
}

export async function importTransactions(items, create, onProgress = () => {}) {
  const counts = { created: 0, duplicate: 0, rejected: 0, error: 0 };
  let processed = 0;

  for (const item of items) {
    try {
      const outcome = await create(item);
      if (outcome === 'created' || outcome === 'duplicate') counts[outcome] += 1;
      else counts.error += 1;
    } catch (error) {
      if (error instanceof ApiError && error.kind === 'rejected') counts.rejected += 1;
      else counts.error += 1;
    }
    processed += 1;
    onProgress({ ...counts, processed, total: items.length });
  }

  return counts;
}

export function groupByMap(items, keyFor) {
  const groups = new Map();
  for (const item of items) {
    const key = String(keyFor(item));
    const group = groups.get(key);
    if (group) group.push(item);
    else groups.set(key, [item]);
  }
  return groups;
}

export function createAnalysisLoader({ fetchTransactions, onStateChange = () => {} }) {
  let state = { status: 'idle', data: null, error: null };
  let inFlight = null;

  const publish = (next) => {
    state = next;
    onStateChange(state);
  };

  const load = ({ force = false } = {}) => {
    if (inFlight) return inFlight;
    if (!force && state.status === 'ready') {
      onStateChange(state);
      return Promise.resolve(state.data);
    }

    publish({ status: 'loading', data: null, error: null });
    inFlight = (async () => {
      try {
        const data = await fetchTransactions();
        if (!Array.isArray(data)) {
          throw new ApiError('error', 'La API no devolvió una lista de movimientos');
        }
        publish({ status: 'ready', data, error: null });
        return data;
      } catch (error) {
        publish({ status: 'error', data: null, error });
        throw error;
      } finally {
        inFlight = null;
      }
    })();
    return inFlight;
  };

  return {
    load,
    invalidate({ notify = true } = {}) {
      state = { status: 'idle', data: null, error: null };
      if (notify) onStateChange(state);
    },
    render() {
      onStateChange(state);
    },
    getState() {
      return state;
    },
  };
}

export function createApp({ doc = document, win = window, fetchImpl = win.fetch.bind(win), ChartCtor = win.Chart } = {}) {
  const get = (id) => doc.getElementById(id);
  const text = (value) => String(value ?? '');
  const fmt = (value) => Number(value || 0).toLocaleString('es-AR', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  let config = {
    url: win.localStorage.getItem('tf_url') || '',
  };
  let selectedCurrency = 'ARS';
  let transactionType = 'gasto';
  let analysisGroup = 'beneficiario';
  let beneficiaries = new Map();
  let cardsData = [];
  let budgetsData = [];
  let lastSummary = null;
  const storedDolarType = win.localStorage.getItem('tf_dolar_tipo');
  let dolarType = ['mep', 'blue', 'oficial'].includes(storedDolarType) ? storedDolarType : 'mep';
  let activeTab = 'dash';
  let chartCategory;
  let chartAccount;
  let chartCard;
  let chartCardDetail;
  let chartBcraHistory;
  let pulseInFlight = null;
  let bondInFlight = null;
  let bondsLoaded = false;
  let bondsData = [];
  let bondBoardMeta = null;
  let bondSort = { key: 'symbol', direction: 1 };
  let bondRenderLimit = 120;
  let bondScrollQueued = false;
  let latestMarketsSection = null;
  let favoriteBondKeys = [];
  let bondFavoritesCustomized = false;
  let chartBondHistory = null;
  let bondDetailCurrent = null;
  let bondDetailRange = '3m';
  let chartAhorro = null;
  let ahorroResumen = null;
  let ahorroInFlight = null;
  let converterQuotes = [];
  let converterDirection = 'ARS_USD';
  let chartDollarHistory = null;
  let dollarHistorySeries = null;
  let dollarHistoryInFlight = null;
  let dollarHistoryRange = '6m';
  let bcraInFlight = null;
  const storedBondFavorites = readBondFavorites();
  if (storedBondFavorites !== null) {
    favoriteBondKeys = storedBondFavorites;
    bondFavoritesCustomized = true;
  }
  let activeInfoButton = null;
  const viewTitles = {
    dash: ['Tu plata,', 'sin ruido.'],
    analisis: ['Encontrá el patrón,', 'sin vueltas.'],
    tarjetas: ['Tus tarjetas,', 'bajo control.'],
    pulso: ['Leé el contexto,', 'sin ruido.'],
    ahorro: ['Tu ahorro,', 'trabajando.'],
    add: ['Mové tu plata,', 'sin fricción.'],
  };

  function element(tag, { className = '', textContent = null, title = '' } = {}) {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    if (textContent !== null) node.textContent = text(textContent);
    if (title) node.title = title;
    return node;
  }

  function infoButton(key, label) {
    const button = element('button', { className: 'info-trigger', textContent: 'i' });
    button.type = 'button';
    button.dataset.infoKey = key;
    button.setAttribute('aria-label', label);
    button.setAttribute('aria-expanded', 'false');
    return button;
  }

  function closeInfo() {
    const popover = get('infoPopover');
    if (activeInfoButton) activeInfoButton.setAttribute('aria-expanded', 'false');
    activeInfoButton = null;
    popover.classList.add('hide');
    popover.replaceChildren();
  }

  function openInfo(button) {
    const info = PULSE_INFO[button.dataset.infoKey];
    if (!info) return;
    if (activeInfoButton === button) {
      closeInfo();
      return;
    }
    closeInfo();
    const popover = get('infoPopover');
    popover.replaceChildren(
      element('strong', { textContent: info[0] }),
      element('p', { textContent: info[1] }),
    );
    popover.classList.remove('hide');
    button.setAttribute('aria-expanded', 'true');
    button.setAttribute('aria-controls', 'infoPopover');
    activeInfoButton = button;

    const anchor = button.getBoundingClientRect();
    const box = popover.getBoundingClientRect();
    const left = Math.max(12, Math.min(
      win.innerWidth - box.width - 12,
      anchor.left + anchor.width / 2 - box.width / 2,
    ));
    const below = anchor.bottom + 9;
    const top = below + box.height <= win.innerHeight - 12
      ? below
      : Math.max(12, anchor.top - box.height - 9);
    popover.style.left = `${left}px`;
    popover.style.top = `${top}px`;
  }

  function handleInfoClick(event) {
    const trigger = event.target.closest?.('.info-trigger');
    if (trigger) {
      event.preventDefault();
      event.stopPropagation();
      openInfo(trigger);
      return;
    }
    if (!event.target.closest?.('#infoPopover')) closeInfo();
  }

  function muted(message) {
    return element('div', { className: 'muted', textContent: message });
  }

  function replaceWithMessage(container, message) {
    container.replaceChildren(muted(message));
  }

  function pill(label) {
    return element('span', { className: 'pill', textContent: label });
  }

  function toast(message) {
    const node = get('toast');
    node.textContent = text(message);
    node.classList.add('show');
    win.setTimeout(() => node.classList.remove('show'), 2200);
  }

  function setTheme(theme) {
    const next = theme === 'light' ? 'light' : 'dark';
    doc.documentElement.dataset.theme = next;
    win.localStorage.setItem('tf_theme', next);
    const button = get('themeToggle');
    button.setAttribute('aria-label', next === 'dark' ? 'Activar tema claro' : 'Activar tema oscuro');
    const meta = doc.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', next === 'dark' ? '#000000' : '#deded9');
  }

  function toggleTheme() {
    setTheme(doc.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
    if (!get('dash').classList.contains('hide')) loadDashboard().catch(() => {});
  }

  function errorMessage(error, fallback) {
    return error instanceof ApiError && error.message ? error.message : fallback;
  }

  const api = createApiClient({
    getBaseUrl: () => config.url,
    fetchImpl,
    onUnauthorized: () => {
      showLogin();
      toast('La sesión venció. Volvé a ingresar.');
    },
  });

  function makeDeleteButton(label, handler) {
    const button = element('button', { className: 'del', textContent: '🗑️', title: label });
    button.type = 'button';
    button.setAttribute('aria-label', label);
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      handler();
    });
    return button;
  }

  function makeCollapsible(header, detail) {
    header.tabIndex = 0;
    header.setAttribute('role', 'button');
    header.setAttribute('aria-expanded', 'false');
    const toggle = () => {
      const hidden = detail.classList.toggle('hide');
      header.setAttribute('aria-expanded', String(!hidden));
    };
    header.addEventListener('click', toggle);
    header.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        toggle();
      }
    });
  }

  async function loadBeneficiaries() {
    try {
      const list = await api('/beneficiarios');
      beneficiaries = new Map();
      const datalist = get('benefList');
      const fragment = doc.createDocumentFragment();
      for (const beneficiary of Array.isArray(list) ? list : []) {
        const name = text(beneficiary.beneficiario);
        beneficiaries.set(name, beneficiary);
        const option = doc.createElement('option');
        option.value = name;
        fragment.appendChild(option);
      }
      datalist.replaceChildren(fragment);
    } catch (_) {
      // El autocompletado es auxiliar; el resto del panel debe seguir funcionando.
    }
  }

  function autocompleteBeneficiary() {
    const beneficiary = beneficiaries.get(get('fBenef').value.trim());
    if (!beneficiary) return;
    if (beneficiary.categoria) get('fCat').value = beneficiary.categoria;
    if (beneficiary.cuenta) get('fCuenta').value = beneficiary.cuenta;
    if (beneficiary.descripcion) get('fDesc').value = beneficiary.descripcion;
  }

  function setBusinessDateDefault() {
    const field = get('fFecha');
    const today = businessDateISO();
    if (!field.value || field.value === field.dataset.autoDate) {
      field.value = today;
      field.dataset.autoDate = today;
    }
  }

  function setTab(tabName) {
    closeInfo();
    activeTab = tabName;
    for (const name of ['dash', 'analisis', 'tarjetas', 'pulso', 'ahorro', 'add']) {
      get(name).classList.toggle('hide', name !== tabName);
    }
    doc.querySelectorAll('.nav-item[data-tab], .mobile-nav [data-tab]').forEach((button) => {
      const active = button.dataset.tab === tabName;
      button.classList.toggle('on', active);
      button.classList.toggle('is-active', active);
    });
    const [main, accent] = viewTitles[tabName] || viewTitles.dash;
    get('viewTitleMain').textContent = main;
    get('viewTitleAccent').textContent = accent;
    if (tabName === 'analisis') analysisLoader.load({ force: true }).catch(() => {});
    if (tabName === 'tarjetas') loadCards();
    if (tabName === 'pulso') loadPulse();
    if (tabName === 'ahorro') loadAhorro();
    if (tabName === 'add') setBusinessDateDefault();
    if (typeof win.scrollTo === 'function') win.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function setCurrency(currency) {
    selectedCurrency = currency;
    doc.querySelectorAll('#segMon button').forEach((button) => {
      button.classList.toggle('on', button.dataset.moneda === currency);
    });
    get('heroCurrency').textContent = currency;
    doc.querySelectorAll('.currency-symbol').forEach((node) => {
      node.textContent = currency === 'USD' ? 'US$' : '$';
    });
    loadDashboard().catch(() => toast('No pude actualizar el tablero'));
  }

  function setTransactionType(type) {
    transactionType = type;
    get('tGas').classList.toggle('on', type === 'gasto');
    get('tIng').classList.toggle('on', type === 'ingreso');
  }

  async function submitTransaction() {
    const amount = Number.parseFloat(get('fMonto').value);
    if (!Number.isFinite(amount) || amount <= 0) {
      toast('Poné un monto mayor a cero');
      return;
    }

    const body = {
      tipo: transactionType,
      monto: amount,
      moneda: get('fMoneda').value,
      cuenta: get('fCuenta').value,
      categoria: get('fCat').value,
      descripcion: get('fDesc').value || null,
      beneficiario: get('fBenef').value || null,
      fecha: get('fFecha').value || null,
      origen: 'panel',
    };
    if (transactionType === 'gasto') {
      const fixed = ['alquiler', 'servicios', 'suscripciones', 'educacion'];
      body.clase = fixed.includes(body.categoria) ? 'fijo' : 'variable';
    }

    const button = get('btnEnviar');
    button.disabled = true;
    try {
      const outcome = await createTransaction(api, body);
      if (outcome === 'duplicate') {
        toast('Ese movimiento ya estaba cargado');
        return;
      }
      toast('✓ Cargado');
      get('fMonto').value = '';
      get('fDesc').value = '';
      analysisLoader.invalidate({ notify: false });
      setTab('dash');
      loadDashboard().catch(() => toast('Se cargó, pero no pude actualizar el tablero'));
    } catch (error) {
      const prefix = error instanceof ApiError && error.kind === 'rejected' ? 'Rechazado' : 'No se pudo cargar';
      toast(`${prefix}: ${errorMessage(error, 'error inesperado')}`);
    } finally {
      button.disabled = false;
    }
  }

  async function deleteTransaction(id, prompt = '¿Borrar este movimiento?') {
    if (!win.confirm(prompt)) return;
    try {
      const result = await api(`/tx/${encodeURIComponent(text(id))}`, { method: 'DELETE' });
      if (result?.status !== 'ok' || Number(result.borrados ?? 1) < 1) {
        throw new ApiError('rejected', 'El movimiento no existe o ya fue borrado', { payload: result });
      }
      toast('Borrado');
      analysisLoader.invalidate({ notify: false });
      loadDashboard().catch(() => {});
      if (activeTab === 'analisis') analysisLoader.load({ force: true }).catch(() => {});
    } catch (error) {
      toast(`No pude borrar: ${errorMessage(error, 'error inesperado')}`);
    }
  }

  function formatImportProgress({ processed, total, created, duplicate, rejected, error }) {
    return `Procesados ${processed}/${total} · creados ${created} · duplicados ${duplicate} · rechazados ${rejected} · errores ${error}`;
  }

  async function importBatch() {
    const message = get('impMsg');
    let items;
    try {
      items = JSON.parse(get('impText').value);
    } catch (_) {
      toast('JSON inválido');
      return;
    }
    if (!Array.isArray(items)) {
      toast('Tiene que ser una lista [ ... ]');
      return;
    }

    const button = get('btnImportar');
    button.disabled = true;
    message.textContent = `Importando ${items.length}…`;
    try {
      const counts = await importTransactions(
        items,
        (item) => createTransaction(api, item),
        (progress) => { message.textContent = formatImportProgress(progress); },
      );
      message.textContent = `✓ Creados ${counts.created} · duplicados ${counts.duplicate} · rechazados ${counts.rejected} · errores ${counts.error}`;
      toast(`Creados ${counts.created} · duplicados ${counts.duplicate}`);
      analysisLoader.invalidate({ notify: false });
      loadDashboard().catch(() => {});
      loadBeneficiaries();
    } finally {
      button.disabled = false;
    }
  }

  function renderMovements(movements) {
    const container = get('movs');
    if (!movements.length) {
      replaceWithMessage(container, 'Sin movimientos');
      return;
    }

    const fragment = doc.createDocumentFragment();
    for (const movement of movements) {
      const row = element('div', { className: 'mov' });
      const left = doc.createElement('div');
      left.append(
        element('span', { className: 'cat', textContent: movement.beneficiario || movement.categoria || '(sin dato)' }),
        pill(movement.cuenta || '(sin cuenta)'),
      );
      const metadata = [movement.fecha || '(sin fecha)'];
      if (movement.beneficiario) metadata.push(movement.categoria || '(sin categoría)');
      if (movement.descripcion && movement.descripcion !== movement.beneficiario) metadata.push(movement.descripcion);
      left.appendChild(element('div', { className: 'meta', textContent: metadata.join(' · ') }));

      const right = element('div', { className: 'right-nowrap' });
      const income = movement.tipo === 'ingreso';
      right.append(
        element('span', {
          className: income ? 'pos' : 'neg',
          textContent: `${income ? '+' : '-'}${movement.moneda || ''} ${fmt(movement.monto)}`,
        }),
        makeDeleteButton('Borrar movimiento', () => deleteTransaction(movement.id)),
      );
      row.append(left, right);
      fragment.appendChild(row);
    }
    container.replaceChildren(fragment);
  }

  function renderDebts(debts) {
    const container = get('deudas');
    if (!debts.length) {
      replaceWithMessage(container, 'Sin deudas 👌');
      return;
    }

    const fragment = doc.createDocumentFragment();
    for (const debt of debts) {
      const row = element('div', { className: 'mov' });
      const left = doc.createElement('div');
      left.appendChild(element('span', { className: 'cat', textContent: debt.descripcion || '(sin descripción)' }));
      const installments = debt.cuotas_total ? ` (${debt.cuotas_pagas}/${debt.cuotas_total})` : '';
      const due = debt.dia_venc ? ` · vence ${debt.dia_venc}` : '';
      left.appendChild(element('div', { className: 'meta', textContent: `${debt.moneda || ''}${installments}${due}` }));
      row.append(
        left,
        element('div', { className: 'neg', textContent: debt.monto_cuota ? fmt(debt.monto_cuota) : '—' }),
      );
      fragment.appendChild(row);
    }
    container.replaceChildren(fragment);
  }

  async function loadDashboard() {
    const summary = await api('/resumen');
    lastSummary = summary;
    renderUnifiedBalance();
    const balance = (summary?.balance || []).find((item) => item.moneda === selectedCurrency)
      || { ingresos: 0, gastos: 0, balance: 0 };
    get('kIng').textContent = fmt(balance.ingresos);
    get('kGas').textContent = fmt(balance.gastos);
    const balanceNode = get('kBal');
    balanceNode.textContent = fmt(balance.balance);
    balanceNode.className = `n ${Number(balance.balance) >= 0 ? 'pos' : 'neg'}`;

    const categories = (summary?.categorias || []).filter((item) => item.moneda === selectedCurrency);
    const elapsedDay = Math.max(1, Number.parseInt(businessDateISO().slice(-2), 10) || 1);
    get('kAvg').textContent = `${selectedCurrency} ${fmt(Number(balance.gastos) / elapsedDay)}`;
    const topCategory = categories.reduce((top, item) => (
      !top || Number(item.total) > Number(top.total) ? item : top
    ), null);
    const topShare = topCategory && Number(balance.gastos) > 0
      ? Math.min(100, (Number(topCategory.total) / Number(balance.gastos)) * 100)
      : 0;
    get('kTopCat').textContent = topCategory ? text(topCategory.categoria) : 'Sin gastos';
    get('kTopCatMeta').textContent = topCategory
      ? `${selectedCurrency} ${fmt(topCategory.total)} · ${topShare.toFixed(1).replace('.', ',')}%`
      : 'Todavía no hay movimientos';
    get('kTopCatBar').style.width = `${topShare}%`;
    get('kSignal').textContent = topCategory
      ? `${text(topCategory.categoria)} explica ${topShare.toFixed(0)}% del gasto de este mes.`
      : 'El mes todavía no registra gastos en esta moneda.';
    drawCategory(categories.map((item) => text(item.categoria)), categories.map((item) => Number(item.total)));
    const accounts = (summary?.saldo_cuenta || []).filter((item) => item.moneda === selectedCurrency);
    drawAccount(accounts.map((item) => text(item.cuenta)), accounts.map((item) => Number(item.neto)));

    try {
      const cardTransactions = await api('/tx?cuenta=tarjeta_credito&limit=500');
      drawCard(cardTransactions);
      drawCardDetail(cardTransactions);
    } catch (_) {
      // Los gráficos de tarjeta no bloquean el resto del tablero.
    }

    const movements = await api('/tx?limit=50');
    renderMovements(Array.isArray(movements) ? movements : []);
    const debts = await api('/deudas');
    renderDebts(Array.isArray(debts) ? debts : []);
    loadBudgets().catch(() => {
      replaceWithMessage(get('budgetBars'), 'No pude cargar los presupuestos.');
    });
  }

  function renderUnifiedBalance() {
    const container = get('heroUnified');
    const balances = Array.isArray(lastSummary?.balance) ? lastSummary.balance : [];
    const ars = Number(balances.find((item) => item.moneda === 'ARS')?.balance || 0);
    const usd = Number(balances.find((item) => item.moneda === 'USD')?.balance || 0);
    const rate = Number(lastSummary?.dolar?.rates?.[dolarType]);
    doc.querySelectorAll('[data-dolar]').forEach((button) => {
      button.classList.toggle('on', button.dataset.dolar === dolarType);
    });
    if (!usd || !Number.isFinite(rate) || rate <= 0) {
      // Sin USD en el mes (o sin cotización) el balance ya está completo en ARS.
      container.classList.add('hide');
      return;
    }
    container.classList.remove('hide');
    const unified = ars + usd * rate;
    const node = get('kUnified');
    node.textContent = `$ ${fmt(unified)}`;
    node.className = unified >= 0 ? 'pos' : 'neg';
    const staleLabel = lastSummary?.dolar?.stale ? ' · última lectura' : '';
    get('kUnifiedMeta').textContent = `USD ${fmt(usd)} × $ ${fmt(rate)} (${dolarType.toUpperCase()} compra${staleLabel})`;
  }

  function setDolarType(type) {
    if (!['mep', 'blue', 'oficial'].includes(type) || type === dolarType) return;
    dolarType = type;
    try {
      win.localStorage.setItem('tf_dolar_tipo', type);
    } catch { /* sin storage */ }
    renderUnifiedBalance();
    ahorroResumen = null;
    if (activeTab === 'ahorro') loadAhorro({ refresh: true });
  }

  function exportAnalysisCsv() {
    const state = analysisLoader.getState();
    const data = Array.isArray(state.data) ? state.data : [];
    const currency = get('aMon').value;
    const type = get('aTipo').value;
    const filtered = data.filter((item) => (
      item.moneda === currency && (!type || item.tipo === type)
    ));
    if (!filtered.length) {
      toast('No hay movimientos para exportar con este filtro.');
      return;
    }
    const blob = new win.Blob([buildCsv(filtered)], { type: 'text/csv;charset=utf-8' });
    const url = win.URL.createObjectURL(blob);
    const link = doc.createElement('a');
    link.href = url;
    link.download = `trincherfin_analisis_${businessDateISO()}.csv`;
    doc.body.appendChild(link);
    link.click();
    link.remove();
    win.URL.revokeObjectURL(url);
    toast(`CSV listo: ${filtered.length} movimientos.`);
  }

  async function loadBudgets() {
    const payload = await api('/presupuestos');
    budgetsData = Array.isArray(payload?.presupuestos) ? payload.presupuestos : [];
    renderBudgetBars();
    renderBudgetEditor();
  }

  function renderBudgetBars() {
    const container = get('budgetBars');
    if (!budgetsData.length) {
      replaceWithMessage(container, 'Sin presupuestos definidos. Fijalos desde ➕ Cargar.');
      return;
    }
    const fragment = doc.createDocumentFragment();
    for (const item of budgetsData) {
      const pct = Number(item.porcentaje);
      const level = pct >= 100 ? 'over' : (pct >= 80 ? 'warn' : 'ok');
      const row = element('div', { className: 'budget-row' });
      const head = element('div', { className: 'budget-row-head' });
      head.append(
        element('strong', { textContent: item.categoria }),
        element('span', {
          className: 'budget-numbers',
          textContent: `${item.moneda} ${fmt(item.gastado)} de ${fmt(item.monto)} · ${Number.isFinite(pct) ? `${pct.toLocaleString('es-AR', { maximumFractionDigits: 0 })}%` : '—'}`,
        }),
      );
      const track = element('div', { className: 'budget-track' });
      const bar = element('i', { className: `budget-bar is-${level}` });
      bar.style.width = `${Math.min(100, Math.max(0, Number.isFinite(pct) ? pct : 0))}%`;
      track.appendChild(bar);
      row.append(head, track);
      fragment.appendChild(row);
    }
    container.replaceChildren(fragment);
  }

  function budgetCategoryOptions() {
    return [...get('fCat').options].map((option) => ({
      value: option.value,
      label: option.textContent,
    }));
  }

  function addBudgetEditorRow({ categoria = '', monto = '' } = {}) {
    const editor = get('budgetEditor');
    if (editor.querySelector('.muted')) editor.replaceChildren();
    const row = element('div', { className: 'budget-edit-row' });
    const select = doc.createElement('select');
    for (const option of budgetCategoryOptions()) {
      const node = doc.createElement('option');
      node.value = option.value;
      node.textContent = option.label;
      select.appendChild(node);
    }
    if (categoria) {
      const known = [...select.options].some((option) => option.value === categoria);
      if (!known) {
        const extra = doc.createElement('option');
        extra.value = categoria;
        extra.textContent = categoria;
        select.appendChild(extra);
      }
      select.value = categoria;
    }
    const amount = doc.createElement('input');
    amount.type = 'number';
    amount.inputMode = 'decimal';
    amount.min = '0';
    amount.step = '0.01';
    amount.placeholder = 'Límite mensual';
    if (monto !== '') amount.value = String(monto);
    const remove = makeDeleteButton('Quitar este presupuesto', () => row.remove());
    row.append(select, amount, remove);
    editor.appendChild(row);
  }

  function renderBudgetEditor() {
    const editor = get('budgetEditor');
    editor.replaceChildren();
    if (!budgetsData.length) {
      replaceWithMessage(editor, 'Todavía no definiste límites. Agregá tu primera categoría.');
      return;
    }
    for (const item of budgetsData) {
      addBudgetEditorRow({ categoria: item.categoria, monto: item.monto });
    }
  }

  async function saveBudgets() {
    const rows = [...get('budgetEditor').querySelectorAll('.budget-edit-row')];
    const items = [];
    const seen = new Set();
    for (const row of rows) {
      const categoria = row.querySelector('select')?.value || '';
      const monto = Number(row.querySelector('input')?.value);
      if (!categoria) continue;
      if (!Number.isFinite(monto) || monto <= 0) {
        toast(`Poné un límite válido para ${categoria}.`);
        return;
      }
      if (seen.has(categoria)) {
        toast(`La categoría ${categoria} está repetida.`);
        return;
      }
      seen.add(categoria);
      items.push({ categoria, monto: monto.toFixed(2), moneda: 'ARS' });
    }
    const button = get('btnBudgetSave');
    button.disabled = true;
    try {
      await api('/presupuestos', {
        method: 'PUT',
        body: JSON.stringify({ presupuestos: items }),
      });
      get('budgetMsg').textContent = items.length
        ? `Guardado: ${items.length} límite(s).`
        : 'Presupuestos vaciados.';
      await loadBudgets();
      toast('Presupuestos guardados ✔');
    } catch (error) {
      toast(errorMessage(error, 'No pude guardar los presupuestos'));
    } finally {
      button.disabled = false;
    }
  }

  function setAnalysisTotal(prefix, amount, suffix) {
    const container = get('aTotal');
    const strong = element('strong', { textContent: amount });
    container.replaceChildren(
      doc.createTextNode(prefix),
      strong,
      doc.createTextNode(suffix),
    );
  }

  function cardBadge(transaction) {
    if (transaction.cuenta !== 'tarjeta_credito') return null;
    const installment = installmentOf(transaction.descripcion);
    return pill(`💳${installment ? ` cuota ${installment}` : ''}`);
  }

  function makeAnalysisHeader(title, count, total, currency) {
    const header = element('div', { className: 'grp-row' });
    header.appendChild(element('div', { className: 'grp-name', textContent: `▸ ${title}` }));
    const metadata = element('div', { className: 'grp-meta' });
    metadata.append(pill(count), element('strong', { textContent: `${currency} ${fmt(total)}` }));
    header.appendChild(metadata);
    return header;
  }

  function renderAnalysisData(transactions) {
    if (analysisGroup === 'tarjeta') {
      renderCardAnalysis(transactions);
      return;
    }
    const currency = get('aMon').value;
    const type = get('aTipo').value;
    const data = transactions.filter((item) => item.moneda === currency && (!type || item.tipo === type));
    const groups = groupByMap(data, (item) => (
      analysisGroup === 'mes' ? text(item.fecha).slice(0, 7) : (item[analysisGroup] || '(sin dato)')
    ));
    const rows = [...groups.entries()].map(([key, items]) => ({
      key,
      items,
      total: items.reduce((sum, item) => sum + Number(item.monto), 0),
    })).sort((left, right) => right.total - left.total);
    const grandTotal = rows.reduce((sum, group) => sum + group.total, 0);
    setAnalysisTotal('Total: ', `${currency} ${fmt(grandTotal)}`, ` · ${data.length} mov · ${rows.length} grupos`);

    const container = get('aGrupos');
    if (!rows.length) {
      replaceWithMessage(container, 'Sin datos para ese filtro');
      return;
    }
    const fragment = doc.createDocumentFragment();
    for (const group of rows) {
      const detail = element('div', { className: 'grp-det hide' });
      for (const transaction of [...group.items].sort((a, b) => Number(b.monto) - Number(a.monto))) {
        const row = element('div', { className: 'det-row' });
        const label = element('span');
        const counterpart = analysisGroup === 'beneficiario'
          ? transaction.categoria
          : (transaction.beneficiario || transaction.categoria);
        label.appendChild(doc.createTextNode(`${transaction.fecha || '(sin fecha)'} · ${counterpart || '(sin dato)'}`));
        const badge = cardBadge(transaction);
        if (badge) label.appendChild(badge);
        const amount = element('span', { className: 'nowrap', textContent: `${currency} ${fmt(transaction.monto)} ` });
        amount.appendChild(makeDeleteButton('Borrar movimiento', () => deleteTransaction(transaction.id)));
        row.append(label, amount);
        detail.appendChild(row);
      }
      const header = makeAnalysisHeader(group.key, group.items.length, group.total, currency);
      makeCollapsible(header, detail);
      fragment.append(header, detail);
    }
    container.replaceChildren(fragment);
  }

  function renderCardAnalysis(transactions) {
    const currency = get('aMon').value;
    const items = transactions.filter((item) => item.cuenta === 'tarjeta_credito' && item.moneda === currency);
    const groups = groupByMap(items, (item) => text(item.fecha).slice(0, 7));
    const rows = [...groups.entries()].sort((left, right) => right[0].localeCompare(left[0]));
    const grandTotal = items.reduce((sum, item) => sum + Number(item.monto), 0);
    setAnalysisTotal(
      'Total tarjeta: ',
      `${currency} ${fmt(grandTotal)}`,
      ` · ${items.length} consumos · ${rows.length} resúmenes`,
    );

    const container = get('aGrupos');
    if (!rows.length) {
      replaceWithMessage(container, `Sin consumos de tarjeta en ${currency}`);
      return;
    }
    const fragment = doc.createDocumentFragment();
    for (const [month, monthItems] of rows) {
      const total = monthItems.reduce((sum, item) => sum + Number(item.monto), 0);
      const expenses = monthItems.filter((item) => !isTaxOrInterest(item)).reduce((sum, item) => sum + Number(item.monto), 0);
      const taxes = monthItems.filter(isTaxOrInterest).reduce((sum, item) => sum + Number(item.monto), 0);
      const closing = monthItems.find((item) => item.cierre)?.cierre;
      const due = monthItems[0]?.fecha;

      const detail = element('div', { className: 'grp-det hide' });
      detail.appendChild(element('div', { className: 'det-row', textContent: `${closing ? `📅 Cierre ${formatDMY(closing)} · ` : ''}⏰ Vence ${formatDMY(due)}` }));
      detail.appendChild(element('div', { className: 'det-row', textContent: `🛒 Gastos ${fmt(expenses)} · 🏦 Imp/int ${fmt(taxes)}` }));
      for (const transaction of [...monthItems].sort((a, b) => Number(b.monto) - Number(a.monto))) {
        const row = element('div', { className: 'det-row' });
        const label = element('span', { textContent: transaction.beneficiario || transaction.categoria || '(sin dato)' });
        const installment = installmentOf(transaction.descripcion);
        if (installment) label.appendChild(pill(`cuota ${installment}`));
        row.append(label, element('span', { className: 'nowrap', textContent: `${currency} ${fmt(transaction.monto)}` }));
        detail.appendChild(row);
      }
      const header = makeAnalysisHeader(`💳 Resumen ${month}`, monthItems.length, total, currency);
      makeCollapsible(header, detail);
      fragment.append(header, detail);
    }
    container.replaceChildren(fragment);
  }

  function renderAnalysisState(state) {
    if (state.status === 'loading' && state.data === null) {
      get('aTotal').textContent = '—';
      replaceWithMessage(get('aGrupos'), 'Cargando…');
      return;
    }
    if (state.status === 'error') {
      get('aTotal').textContent = '—';
      replaceWithMessage(get('aGrupos'), `No pude cargar: ${errorMessage(state.error, 'error inesperado')}`);
      return;
    }
    if (state.status === 'ready') {
      renderAnalysisData(state.data);
      return;
    }
    get('aTotal').textContent = '—';
    replaceWithMessage(get('aGrupos'), 'Abrí Análisis para cargar los movimientos');
  }

  const analysisLoader = createAnalysisLoader({
    fetchTransactions: () => api('/tx?limit=500'),
    onStateChange: renderAnalysisState,
  });

  function setAnalysisGroup(group) {
    analysisGroup = group;
    doc.querySelectorAll('.grp').forEach((button) => button.classList.toggle('on', button.dataset.g === group));
    analysisLoader.render();
  }

  async function loadCards() {
    replaceWithMessage(get('tjGrupos'), 'Cargando…');
    try {
      const response = await api('/tx?cuenta=tarjeta_credito&limit=500');
      cardsData = Array.isArray(response) ? response : [];
      renderCards();
    } catch (error) {
      replaceWithMessage(get('tjGrupos'), `No pude cargar: ${errorMessage(error, 'error inesperado')}`);
    }
  }

  async function saveNote(id, value) {
    try {
      const result = await api(`/tx/${encodeURIComponent(text(id))}`, {
        method: 'PATCH',
        body: JSON.stringify({ nota: value }),
      });
      if (result?.status !== 'ok') throw new ApiError('error', 'La nota no fue guardada', { payload: result });
      toast('Nota guardada ✓');
    } catch (error) {
      toast(`No pude guardar la nota: ${errorMessage(error, 'error inesperado')}`);
    }
  }

  async function deleteCardItem(id) {
    if (!win.confirm('¿Borrar este consumo?')) return;
    try {
      const result = await api(`/tx/${encodeURIComponent(text(id))}`, { method: 'DELETE' });
      if (result?.status !== 'ok' || Number(result.borrados ?? 1) < 1) {
        throw new ApiError('rejected', 'El consumo no existe o ya fue borrado', { payload: result });
      }
      analysisLoader.invalidate({ notify: false });
      await loadCards();
      loadDashboard().catch(() => {});
    } catch (error) {
      toast(`No pude borrar: ${errorMessage(error, 'error inesperado')}`);
    }
  }

  function renderCards() {
    const container = get('tjGrupos');
    if (!cardsData.length) {
      const card = element('div', { className: 'card' });
      card.appendChild(muted('Sin consumos de tarjeta todavía. Subí un resumen PDF por Telegram y aparecen acá.'));
      container.replaceChildren(card);
      return;
    }
    const groups = groupByMap(cardsData, (item) => text(item.fecha).slice(0, 7));
    const fragment = doc.createDocumentFragment();
    for (const [month, monthItems] of [...groups.entries()].sort((left, right) => right[0].localeCompare(left[0]))) {
      const sum = (predicate) => monthItems.filter(predicate).reduce((total, item) => total + Number(item.monto), 0);
      const ars = sum((item) => item.moneda === 'ARS');
      const usd = sum((item) => item.moneda === 'USD');
      const expenses = sum((item) => item.moneda === 'ARS' && !isTaxOrInterest(item));
      const taxes = sum((item) => item.moneda === 'ARS' && isTaxOrInterest(item));
      const closing = monthItems.find((item) => item.cierre)?.cierre;
      const due = monthItems[0]?.fecha;

      const card = element('div', { className: 'card' });
      const header = element('div', { className: 'grp-row' });
      header.appendChild(element('div', { className: 'grp-name', textContent: `💳 Resumen ${month}` }));
      const metadata = element('div', { className: 'grp-meta' });
      metadata.appendChild(element('strong', { textContent: `ARS ${fmt(ars)}${usd ? ` · USD ${fmt(usd)}` : ''}` }));
      header.appendChild(metadata);

      const detail = element('div', { className: 'hide' });
      const dates = element('div', {
        className: 'atotal',
        textContent: `${closing ? `📅 Cierre ${formatDMY(closing)} · ` : ''}⏰ Vence ${formatDMY(due)}`,
      });
      dates.style.fontSize = '12px';
      dates.style.marginTop = '8px';
      dates.style.color = 'var(--mut)';
      const totals = element('div', {
        className: 'atotal',
        textContent: `🛒 Gastos: ARS ${fmt(expenses)} · 🏦 Impuestos/intereses: ARS ${fmt(taxes)}`,
      });
      totals.style.fontSize = '13px';
      detail.append(dates, totals);

      for (const transaction of [...monthItems].sort((a, b) => Number(b.monto) - Number(a.monto))) {
        const row = element('div', { className: 'det-row' });
        const description = element('span', { className: 'grow-min', textContent: transaction.beneficiario || transaction.categoria || '(sin dato)' });
        const installment = installmentOf(transaction.descripcion);
        if (installment) description.appendChild(pill(`cuota ${installment}`));
        const note = element('input', { className: 'nota' });
        note.value = text(transaction.nota);
        note.placeholder = '¿qué fue?';
        note.addEventListener('change', () => saveNote(transaction.id, note.value));
        description.appendChild(note);

        const amount = element('span', { className: 'nowrap', textContent: `${transaction.moneda || ''} ${fmt(transaction.monto)} ` });
        amount.appendChild(makeDeleteButton('Borrar consumo', () => deleteCardItem(transaction.id)));
        row.append(description, amount);
        detail.appendChild(row);
      }
      makeCollapsible(header, detail);
      card.append(header, detail);
      fragment.appendChild(card);
    }
    container.replaceChildren(fragment);
  }

  const isTaxOrInterest = (item) => item.categoria === 'impuestos' || item.categoria === 'intereses';

  function installmentOf(description) {
    const match = /cuota\s+(\d{1,2}\/\d{1,2})/i.exec(description || '');
    return match ? match[1] : '';
  }

  function formatDMY(date) {
    if (!date) return '';
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(text(date));
    return match ? `${match[3]}/${match[2]}/${match[1].slice(2)}` : text(date);
  }

  function drawCard(items) {
    const groups = new Map();
    for (const transaction of (items || []).filter((item) => item.moneda === selectedCurrency)) {
      const month = text(transaction.fecha).slice(0, 7);
      if (!groups.has(month)) groups.set(month, { expenses: 0, taxes: 0 });
      const bucket = groups.get(month);
      if (isTaxOrInterest(transaction)) bucket.taxes += Number(transaction.monto);
      else bucket.expenses += Number(transaction.monto);
    }
    const months = [...groups.keys()].sort().slice(-6);
    if (chartCard) chartCard.destroy();
    if (!ChartCtor) return;
    chartCard = new ChartCtor(get('chartTarjeta'), {
      type: 'bar',
      data: {
        labels: months,
        datasets: [
          { label: 'Gastos', data: months.map((month) => groups.get(month).expenses), backgroundColor: '#ff6b19' },
          { label: 'Impuestos/intereses', data: months.map((month) => groups.get(month).taxes), backgroundColor: '#d9d9d4' },
        ],
      },
      options: {
        plugins: { legend: { position: 'bottom', labels: { color: '#747471', font: { size: 11 } } } },
        scales: {
          x: { stacked: true, ticks: { color: '#747471', font: { size: 10 } }, grid: { display: false } },
          y: { stacked: true, ticks: { color: '#747471', font: { size: 10 } }, grid: { color: 'rgba(116,116,113,.2)' } },
        },
      },
    });
  }

  function drawCardDetail(items) {
    const rows = (items || []).filter((item) => item.moneda === selectedCurrency);
    if (chartCardDetail) chartCardDetail.destroy();
    if (!rows.length || !ChartCtor) return;
    const latest = [...new Set(rows.map((item) => text(item.fecha).slice(0, 7)))].sort().pop();
    get('lblTjDona').textContent = `Tarjeta — desglose por comercio (resumen ${latest})`;
    const totals = new Map();
    for (const transaction of rows.filter((item) => text(item.fecha).slice(0, 7) === latest)) {
      const key = text(transaction.beneficiario || transaction.categoria || '(sin detalle)');
      totals.set(key, (totals.get(key) || 0) + Number(transaction.monto));
    }
    let data = [...totals.entries()].sort((left, right) => right[1] - left[1]);
    if (data.length > 9) {
      const top = data.slice(0, 8);
      top.push(['otros', data.slice(8).reduce((sum, entry) => sum + entry[1], 0)]);
      data = top;
    }
    chartCardDetail = new ChartCtor(get('chartTjDona'), {
      type: 'doughnut',
      data: {
        labels: data.map((entry) => entry[0]),
        datasets: [{
          data: data.map((entry) => entry[1]),
          backgroundColor: ['#ff6b19', '#d9d9d4', '#a9a9a4', '#8e8e89', '#6d6d69', '#4d4d4a', '#ff625c', '#c1c1bc', '#343432', '#747471'],
        }],
      },
      options: { plugins: { legend: { position: 'bottom', labels: { color: '#747471', font: { size: 11 } } } }, cutout: '62%' },
    });
  }

  function drawCategory(labels, data) {
    if (chartCategory) chartCategory.destroy();
    if (!ChartCtor) return;
    chartCategory = new ChartCtor(get('chartCat'), {
      type: 'doughnut',
      data: {
        labels,
        datasets: [{
          data,
          backgroundColor: ['#ff6b19', '#d9d9d4', '#a9a9a4', '#8e8e89', '#6d6d69', '#4d4d4a', '#ff625c', '#c1c1bc', '#343432', '#747471'],
        }],
      },
      options: { plugins: { legend: { position: 'bottom', labels: { color: '#747471', font: { size: 11 } } } }, cutout: '62%' },
    });
  }

  function drawAccount(labels, data) {
    if (chartAccount) chartAccount.destroy();
    if (!ChartCtor) return;
    chartAccount = new ChartCtor(get('chartCuenta'), {
      type: 'bar',
      data: { labels, datasets: [{ data, backgroundColor: data.map((value) => (value >= 0 ? '#d9d9d4' : '#ff625c')) }] },
      options: {
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: '#747471', font: { size: 10 } }, grid: { display: false } },
          y: { ticks: { color: '#747471', font: { size: 10 } }, grid: { color: 'rgba(116,116,113,.2)' } },
        },
      },
    });
  }

  function pulseMoney(value, currency = '$') {
    return `${currency} ${Number(value || 0).toLocaleString('es-AR', { maximumFractionDigits: 2 })}`;
  }

  function pulseQuote(value) {
    return Number(value) > 0 ? pulseMoney(value) : '—';
  }

  function pulseDate(value, { includeTime = false } = {}) {
    const parsed = new Date(value);
    if (!value || Number.isNaN(parsed.getTime())) return 'Sin fecha';
    return parsed.toLocaleString('es-AR', includeTime
      ? { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }
      : { day: '2-digit', month: 'short' });
  }

  function pulsePeriod(value) {
    const raw = text(value);
    return /^\d{6}$/.test(raw) ? `${raw.slice(4)}/${raw.slice(0, 4)}` : (raw || '—');
  }

  function indicatorInfoKey(name) {
    const normalized = text(name).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    if (normalized.includes('reserva')) return 'indicator.reservas';
    if (normalized.includes('tasa') || normalized.includes('politica')) return 'indicator.tasa';
    if (normalized.includes('uva')) return 'indicator.uva';
    if (normalized.includes('cer')) return 'indicator.cer';
    if (normalized.includes('tamar')) return 'indicator.tamar';
    if (normalized.includes('base monetaria')) return 'indicator.base';
    return 'indicator.overview';
  }

  function bondKey(item) {
    return `${text(item?.symbol)}|${text(item?.currency)}|${text(item?.settlement)}`;
  }

  function readBondFavorites() {
    let raw;
    try {
      raw = win.localStorage.getItem('tf_bond_favorites');
      if (raw === null) return null;
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) throw new TypeError('formato inválido');
      return [...new Set(parsed.filter((key) => (
        typeof key === 'string'
        && key.length <= 50
        && /^[A-Z0-9]{2,20}\|(ARS|USD|OTRA)\|[^|]{1,12}$/.test(key)
      )))].slice(0, 4);
    } catch {
      try { win.localStorage.removeItem('tf_bond_favorites'); } catch { /* sin storage */ }
      return null;
    }
  }

  function saveBondFavorites() {
    bondFavoritesCustomized = true;
    try {
      win.localStorage.setItem('tf_bond_favorites', JSON.stringify(favoriteBondKeys));
    } catch {
      toast('La selección funciona ahora, pero el navegador no pudo guardarla.');
    }
  }

  function ensureDefaultBondFavorites() {
    if (bondFavoritesCustomized || favoriteBondKeys.length || !bondsLoaded) return;
    const score = (item) => (
      (item.currency === 'ARS' ? 4 : 0)
      + (item.settlement === '24 h' ? 2 : item.settlement === 'CI' ? 1 : 0)
      + (Number(item.last) > 0 ? 8 : 0)
    );
    favoriteBondKeys = ['AL30', 'GD30', 'AL35', 'AE38'].flatMap((symbol) => {
      const match = bondsData
        .filter((item) => item.symbol === symbol && Number(item.last) > 0)
        .sort((left, right) => score(right) - score(left))[0];
      return match ? [bondKey(match)] : [];
    });
  }

  function selectedBondQuotes() {
    const byKey = new Map(bondsData.map((item) => [bondKey(item), item]));
    return favoriteBondKeys.map((key) => byKey.get(key)).filter(Boolean);
  }

  function toggleBondFavorite(item) {
    const key = bondKey(item);
    const index = favoriteBondKeys.indexOf(key);
    if (index >= 0) {
      favoriteBondKeys.splice(index, 1);
    } else {
      if (!Number.isFinite(Number(item.last)) || Number(item.last) <= 0) {
        toast('Ese bono todavía no tiene un precio para mostrar arriba.');
        return;
      }
      if (favoriteBondKeys.length >= 4) {
        toast('Podés fijar hasta cuatro bonos. Sacá una estrella para elegir otro.');
        return;
      }
      favoriteBondKeys.push(key);
    }
    saveBondFavorites();
    renderBondExplorer();
    if (latestMarketsSection) renderMarkets(latestMarketsSection);
  }

  function bondMarketItem(item) {
    return {
      symbol: item.symbol,
      name: `Bono ${item.symbol}`,
      group: 'Bono',
      value: item.last,
      unit: item.currency === 'OTRA' ? '' : item.currency,
      change_percent: item.change_percent,
      bid: item.bid,
      ask: item.ask,
      settlement: item.settlement,
      delayed: true,
      bond: item,
    };
  }

  function marketValue(item) {
    const raw = Number(item.value || 0);
    if (item.unit === 'puntos' && raw >= 1_000_000) {
      return `${(raw / 1_000_000).toLocaleString('es-AR', { maximumFractionDigits: 2 })} M pts`;
    }
    const value = raw.toLocaleString('es-AR', { maximumFractionDigits: 2 });
    if (item.unit === 'ARS') return `$ ${value}`;
    if (item.unit === 'USD') return `US$ ${value}`;
    return `${value} ${text(item.unit)}`.trim();
  }

  function renderMarkets(section) {
    latestMarketsSection = section;
    setPulseMeta('pulseMarketsMeta', section);
    const container = get('pulseMarkets');
    const sourceItems = Array.isArray(section?.items) ? section.items : [];
    const items = bondsLoaded
      ? [
          ...sourceItems.filter((item) => item.group !== 'Bono'),
          ...selectedBondQuotes().map(bondMarketItem),
        ]
      : sourceItems;
    if (!items.length) {
      replaceWithMessage(container, section?.warning || 'No hay referencias de mercado disponibles.');
      return;
    }
    const fragment = doc.createDocumentFragment();
    for (const item of items) {
      const card = element('article', { className: 'market-card' });
      if (item.symbol === 'MERVAL' || item.symbol === 'RIESGO_PAIS') card.classList.add('is-highlight');
      const head = element('div', { className: 'market-card-head' });
      const label = element('div', { className: 'market-card-label' });
      label.append(
        element('small', { textContent: item.symbol }),
        element('strong', { textContent: item.name }),
      );
      const infoKey = PULSE_INFO[`market.${item.symbol}`]
        ? `market.${item.symbol}`
        : (item.group === 'Bono' ? 'bond.quote' : 'market.overview');
      head.append(label, infoButton(infoKey, `Qué significa ${item.name}`));
      if (item.group === 'Bono' && item.bond) {
        const bond = item.bond;
        const unpin = element('button', {
          className: 'market-unpin',
          textContent: '✕',
          title: 'Quitar de la rueda',
        });
        unpin.type = 'button';
        unpin.setAttribute('aria-label', `Quitar ${bond.symbol} ${bond.currency} ${bond.settlement} de la rueda`);
        unpin.addEventListener('click', (event) => {
          event.stopPropagation();
          toggleBondFavorite(bond);
        });
        head.appendChild(unpin);
        card.classList.add('is-clickable');
        card.setAttribute('role', 'button');
        card.tabIndex = 0;
        card.setAttribute('aria-label', `Ver evolución de ${bond.symbol} ${bond.currency} ${bond.settlement}`);
        card.addEventListener('click', (event) => {
          if (event.target.closest('button')) return;
          openBondDetail(bond);
        });
        card.addEventListener('keydown', (event) => {
          if (event.key !== 'Enter' && event.key !== ' ') return;
          event.preventDefault();
          openBondDetail(bond);
        });
      }

      const footer = element('footer');
      const rawChange = Number(item.change_percent);
      if (item.change_percent !== null && Number.isFinite(rawChange)) {
        const change = element('span', {
          className: `market-change ${rawChange >= 0 ? 'positive' : 'negative'}`,
          textContent: `${rawChange >= 0 ? '↑' : '↓'} ${Math.abs(rawChange).toLocaleString('es-AR', { maximumFractionDigits: 2 })}%`,
        });
        footer.appendChild(change);
      } else {
        footer.appendChild(element('span', { textContent: item.date ? `Dato ${item.date}` : 'Sin variación' }));
      }
      footer.appendChild(element('span', {
        textContent: item.settlement ? `${item.group} · ${item.settlement}` : item.group,
      }));
      card.append(
        head,
        element('strong', { className: 'market-card-value', textContent: marketValue(item) }),
        footer,
      );
      fragment.appendChild(card);
    }
    container.replaceChildren(fragment);
  }

  function bondPrice(value, currency) {
    const number = Number(value);
    if (!Number.isFinite(number) || number <= 0) return '—';
    const formatted = number.toLocaleString('es-AR', { maximumFractionDigits: 3 });
    if (currency === 'ARS') return `$ ${formatted}`;
    if (currency === 'USD') return `US$ ${formatted}`;
    return formatted;
  }

  function bondVolume(value) {
    const number = Number(value);
    return Number.isFinite(number) && number >= 0
      ? number.toLocaleString('es-AR', { maximumFractionDigits: 0 })
      : '—';
  }

  function filteredBonds() {
    const query = text(get('bondSearch').value).trim().toUpperCase();
    const currency = get('bondCurrency').value;
    const settlement = get('bondSettlement').value;
    const onlyWithPrice = get('bondWithPrice').checked;
    const filtered = bondsData.filter((item) => (
      (!query || text(item.symbol).toUpperCase().includes(query))
      && (!currency || item.currency === currency)
      && (!settlement || item.settlement === settlement)
      && (!onlyWithPrice || (Number.isFinite(Number(item.last)) && Number(item.last) > 0))
    ));
    const { key, direction } = bondSort;
    filtered.sort((left, right) => {
      const a = left?.[key];
      const b = right?.[key];
      const aMissing = a === null || a === undefined || a === '' || (key !== 'symbol' && !Number.isFinite(Number(a)));
      const bMissing = b === null || b === undefined || b === '' || (key !== 'symbol' && !Number.isFinite(Number(b)));
      if (aMissing !== bMissing) return aMissing ? 1 : -1;
      if (aMissing) return text(left.symbol).localeCompare(text(right.symbol), 'es', { numeric: true });
      if (key === 'symbol') return text(a).localeCompare(text(b), 'es', { numeric: true }) * direction;
      const difference = (Number(a) - Number(b)) * direction;
      return difference || text(left.symbol).localeCompare(text(right.symbol), 'es', { numeric: true });
    });
    return filtered;
  }

  function updateBondSortHeaders() {
    doc.querySelectorAll('[data-sort-column]').forEach((header) => {
      const active = header.dataset.sortColumn === bondSort.key;
      header.setAttribute('aria-sort', active
        ? (bondSort.direction === 1 ? 'ascending' : 'descending')
        : 'none');
      const icon = header.querySelector('[data-bond-sort] span');
      if (icon) icon.textContent = active ? (bondSort.direction === 1 ? '↑' : '↓') : '↕';
    });
  }

  function renderBondExplorer({ resetLimit = false } = {}) {
    if (!bondsLoaded) return;
    const items = filteredBonds();
    if (resetLimit) bondRenderLimit = 120;
    const visibleItems = items.slice(0, bondRenderLimit);
    const rows = doc.createDocumentFragment();
    for (const item of visibleItems) {
      const row = element('tr');
      const pinCell = element('td', { className: 'bond-pin-cell' });
      const pinned = favoriteBondKeys.includes(bondKey(item));
      const pin = element('button', {
        className: `bond-pin-button${pinned ? ' is-pinned' : ''}`,
        textContent: pinned ? '★' : '☆',
        title: pinned ? 'Quitar de la rueda' : 'Fijar en la rueda',
      });
      pin.type = 'button';
      pin.setAttribute('aria-label', `${pinned ? 'Quitar' : 'Fijar'} ${item.symbol} ${item.currency} ${item.settlement} ${pinned ? 'de' : 'en'} la rueda`);
      pin.setAttribute('aria-pressed', String(pinned));
      pin.disabled = !pinned && (!Number.isFinite(Number(item.last)) || Number(item.last) <= 0);
      pin.addEventListener('click', () => toggleBondFavorite(item));
      pinCell.appendChild(pin);
      const symbol = element('th', { textContent: item.symbol });
      symbol.scope = 'row';
      const currency = element('td', { textContent: item.currency === 'OTRA' ? 'Otra' : item.currency });
      const settlement = element('td', { textContent: item.settlement });
      const last = element('td', { className: 'bond-number', textContent: bondPrice(item.last, item.currency) });
      const changeCell = element('td', { className: 'bond-number' });
      const change = Number(item.change_percent);
      if (item.change_percent !== null && Number.isFinite(change)) {
        changeCell.appendChild(element('span', {
          className: `bond-change ${change >= 0 ? 'positive' : 'negative'}`,
          textContent: `${change >= 0 ? '↑' : '↓'} ${Math.abs(change).toLocaleString('es-AR', { maximumFractionDigits: 2 })}%`,
        }));
      } else {
        changeCell.textContent = '—';
      }
      const bid = element('td', { className: 'bond-number', textContent: bondPrice(item.bid, item.currency) });
      const ask = element('td', { className: 'bond-number', textContent: bondPrice(item.ask, item.currency) });
      const volume = element('td', { className: 'bond-number', textContent: bondVolume(item.volume) });
      row.append(pinCell, symbol, currency, settlement, last, changeCell, bid, ask, volume);
      row.classList.add('bond-row');
      row.tabIndex = 0;
      row.setAttribute('aria-label', `Ver evolución de ${item.symbol} ${item.currency} ${item.settlement}`);
      row.addEventListener('click', (event) => {
        if (event.target.closest('button')) return;
        openBondDetail(item);
      });
      row.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter') return;
        event.preventDefault();
        openBondDetail(item);
      });
      rows.appendChild(row);
    }
    if (!items.length) {
      const row = element('tr');
      const cell = element('td', { textContent: 'No hay bonos que coincidan con estos filtros.' });
      cell.colSpan = 9;
      row.appendChild(cell);
      rows.appendChild(row);
    }
    if (visibleItems.length < items.length) {
      const row = element('tr', { className: 'bond-more-row' });
      const cell = element('td');
      cell.colSpan = 9;
      const remaining = items.length - visibleItems.length;
      const button = element('button', {
        className: 'bond-more-button',
        textContent: `Mostrar ${Math.min(120, remaining).toLocaleString('es-AR')} más · ${remaining.toLocaleString('es-AR')} pendientes ↓`,
      });
      button.type = 'button';
      button.addEventListener('click', () => {
        bondRenderLimit += 120;
        renderBondExplorer();
      });
      cell.appendChild(button);
      row.appendChild(cell);
      rows.appendChild(row);
    }
    get('bondRows').replaceChildren(rows);

    const loadedCount = bondsData.length;
    const totalAvailable = Number(bondBoardMeta?.total_available);
    const totalLabel = Number.isFinite(totalAvailable) && totalAvailable > loadedCount
      ? ` de ${totalAvailable.toLocaleString('es-AR')} registros informados por BYMA`
      : '';
    const warning = bondBoardMeta?.warning ? ` · ${text(bondBoardMeta.warning)}` : '';
    const renderedLabel = visibleItems.length < items.length
      ? ` · ${visibleItems.length.toLocaleString('es-AR')} en tabla`
      : '';
    get('bondTableMeta').textContent = `${items.length.toLocaleString('es-AR')} coincidencias${renderedLabel} · ${loadedCount.toLocaleString('es-AR')} variantes cargadas${totalLabel}${warning}`;
    get('bondExplorerSummary').textContent = `${loadedCount.toLocaleString('es-AR')} variantes disponibles`;
    updateBondSortHeaders();
  }

  async function loadBonds({ refresh = false } = {}) {
    if (bondInFlight) return bondInFlight;
    if (bondsLoaded && !refresh) {
      renderBondExplorer();
      return bondsData;
    }
    const refreshButton = get('btnRefreshBonds');
    const toggleButton = get('btnToggleBonds');
    refreshButton.disabled = true;
    toggleButton.classList.add('is-loading');
    get('bondTableMeta').textContent = 'Consultando todas las páginas de BYMA…';
    const loadingRow = element('tr');
    const loadingCell = element('td', { textContent: 'Armando el panorama completo de bonos…' });
    loadingCell.colSpan = 9;
    loadingRow.appendChild(loadingCell);
    get('bondRows').replaceChildren(loadingRow);

    bondInFlight = (async () => {
      try {
        const payload = await api(refresh ? '/pulso/bonos?refresh=true' : '/pulso/bonos');
        if (!Array.isArray(payload?.items)) throw new ApiError('error', 'BYMA devolvió una lista inválida');
        bondsData = payload.items;
        bondBoardMeta = payload;
        bondsLoaded = true;
        ensureDefaultBondFavorites();
        renderBondExplorer({ resetLimit: true });
        if (latestMarketsSection) renderMarkets(latestMarketsSection);
        return bondsData;
      } catch (error) {
        const message = errorMessage(error, 'No pude cargar las cotizaciones de bonos');
        if (bondsLoaded) {
          renderBondExplorer();
          toast(`${message}. Conservamos la última lectura.`);
          return bondsData;
        }
        get('bondTableMeta').textContent = 'La fuente no está disponible. Podés reintentar sin cerrar el explorador.';
        get('bondExplorerSummary').textContent = 'No disponible · reintentar';
        const errorRow = element('tr');
        const errorCell = element('td', { textContent: message });
        errorCell.colSpan = 9;
        errorRow.appendChild(errorCell);
        get('bondRows').replaceChildren(errorRow);
        return [];
      } finally {
        bondInFlight = null;
        refreshButton.disabled = false;
        toggleButton.classList.remove('is-loading');
      }
    })();
    return bondInFlight;
  }

  function toggleBondExplorer() {
    const panel = get('bondExplorer');
    const button = get('btnToggleBonds');
    const opening = panel.classList.contains('hide');
    panel.classList.toggle('hide', !opening);
    button.setAttribute('aria-expanded', String(opening));
    if (opening) loadBonds().catch(() => {});
  }

  function describeBondVariant(item) {
    const currency = item.currency === 'OTRA' ? 'Otra moneda' : item.currency;
    return `${text(item.symbol)} · ${currency} · ${text(item.settlement)}`;
  }

  function bondDetailKey() {
    return bondDetailCurrent
      ? `${bondDetailCurrent.symbol}|${bondDetailCurrent.settlement}|${bondDetailRange}`
      : '';
  }

  function openBondDetail(item) {
    bondDetailCurrent = {
      symbol: item.symbol,
      settlement: item.settlement,
      currency: item.currency,
    };
    const explorer = get('bondExplorer');
    if (explorer.classList.contains('hide')) toggleBondExplorer();
    const panel = get('bondDetail');
    panel.classList.remove('hide');
    get('bondDetailTitle').textContent = describeBondVariant(item);
    panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    loadBondHistory();
  }

  function closeBondDetail() {
    bondDetailCurrent = null;
    get('bondDetail').classList.add('hide');
    if (chartBondHistory) chartBondHistory.destroy();
    chartBondHistory = null;
  }

  function setBondRange(range) {
    if (!['1m', '3m', '6m', '1a'].includes(range) || range === bondDetailRange) return;
    bondDetailRange = range;
    doc.querySelectorAll('[data-bond-range]').forEach((button) => {
      button.classList.toggle('on', button.dataset.bondRange === range);
    });
    if (bondDetailCurrent) loadBondHistory();
  }

  function renderBondHistoryChart(points) {
    if (chartBondHistory) chartBondHistory.destroy();
    chartBondHistory = null;
    get('btnBondZoomReset').classList.add('hide');
    if (!ChartCtor || !Array.isArray(points) || !points.length) return;
    const positive = points.length < 2
      || Number(points[points.length - 1].close) >= Number(points[0].close);
    const color = positive ? '#83c883' : '#ff5d5d';
    chartBondHistory = new ChartCtor(get('chartBondHistory'), {
      type: 'line',
      data: {
        labels: points.map((point) => text(point.date).slice(5)),
        datasets: [{
          data: points.map((point) => Number(point.close || 0)),
          borderColor: color,
          backgroundColor: 'rgba(131,200,131,.08)',
          borderWidth: 2,
          pointRadius: 0,
          pointHitRadius: 8,
          fill: positive,
          tension: .25,
        }],
      },
      options: {
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: '#747471', font: { size: 8 }, maxRotation: 0, autoSkipPadding: 18 }, grid: { display: false } },
          y: { ticks: { color: '#747471', font: { size: 8 } }, grid: { color: 'rgba(116,116,113,.17)' } },
        },
      },
    });
  }

  async function loadBondHistory() {
    if (!bondDetailCurrent) return;
    const requestKey = bondDetailKey();
    const { symbol, settlement, currency } = bondDetailCurrent;
    const status = get('bondDetailStatus');
    status.textContent = 'Consultando la serie histórica de BYMA…';
    const params = new URLSearchParams({ symbol, settlement, rango: bondDetailRange });
    try {
      const payload = await api(`/pulso/bonos/historial?${params.toString()}`);
      if (bondDetailKey() !== requestKey) return;
      const points = Array.isArray(payload?.points) ? payload.points : [];
      renderBondHistoryChart(points);
      if (!points.length) {
        status.textContent = text(payload?.warning || 'Sin datos para el rango elegido.');
        return;
      }
      const change = Number(payload?.change_percent);
      const changeLabel = Number.isFinite(change)
        ? ` · ${change >= 0 ? '↑' : '↓'} ${Math.abs(change).toLocaleString('es-AR', { maximumFractionDigits: 2 })}% en el rango`
        : '';
      const unit = currency === 'USD' ? 'US$' : (currency === 'ARS' ? '$' : '');
      const lastClose = Number(points[points.length - 1].close);
      status.textContent = `${points.length} ruedas · cierre ${unit} ${lastClose.toLocaleString('es-AR', { maximumFractionDigits: 3 })}${changeLabel}${payload?.stale ? ' · última lectura' : ''}`;
    } catch (error) {
      if (bondDetailKey() !== requestKey) return;
      renderBondHistoryChart([]);
      status.textContent = errorMessage(error, 'No pude cargar la serie del bono');
    }
  }

  function sortBonds(key) {
    bondSort = bondSort.key === key
      ? { key, direction: bondSort.direction * -1 }
      : { key, direction: key === 'symbol' ? 1 : -1 };
    renderBondExplorer({ resetLimit: true });
  }

  function handleBondTableScroll() {
    if (bondScrollQueued || !bondsLoaded) return;
    bondScrollQueued = true;
    win.requestAnimationFrame(() => {
      bondScrollQueued = false;
      const scroller = get('bondTableScroll');
      if (scroller.scrollTop + scroller.clientHeight < scroller.scrollHeight - 100) return;
      const total = filteredBonds().length;
      if (bondRenderLimit >= total) return;
      bondRenderLimit += 120;
      renderBondExplorer();
    });
  }

  function setPulseMeta(id, section) {
    const node = get(id);
    if (section?.status !== 'ok') {
      node.textContent = 'Fuente no disponible';
      node.title = text(section?.message || section?.warning || '');
      return;
    }
    const sourceNames = Array.isArray(section.sources)
      ? section.sources.filter((source) => source?.ok !== false).map((source) => text(source?.name)).filter(Boolean)
      : [];
    const sourceName = text(section.source?.name || sourceNames.join(' + ') || 'Fuente externa');
    const state = section.stale
      ? ' · última lectura'
      : (section.delayed ? ' · con demora' : (section.cached ? ' · caché' : ' · en vivo'));
    node.textContent = `${sourceName}${state}`;
    node.title = text(section.warning || sourceName);
  }

  function renderDollars(section) {
    setPulseMeta('pulseDollarMeta', section);
    const container = get('pulseDollars');
    const items = Array.isArray(section?.items) ? section.items : [];
    converterQuotes = items;
    populateConverterQuotes(items);
    if (!items.length) {
      replaceWithMessage(container, section?.warning || 'No hay cotizaciones disponibles.');
      return;
    }
    const fragment = doc.createDocumentFragment();
    items.forEach((quote, index) => {
      const card = element('article', { className: 'dollar-card' });
      const head = element('div', { className: 'dollar-card-head' });
      const tools = element('div', { className: 'dollar-card-tools' });
      tools.append(
        infoButton(`dollar.${quote.code}`, `Qué significa dólar ${quote.name}`),
        element('small', { textContent: String(index + 1).padStart(2, '0') }),
      );
      head.append(element('strong', { textContent: quote.name }), tools);
      const values = element('div', { className: 'dollar-values' });
      const buy = element('span', { textContent: 'Compra' });
      buy.appendChild(element('strong', { textContent: pulseQuote(quote.buy) }));
      const sell = element('span', { textContent: 'Venta' });
      sell.appendChild(element('strong', { textContent: pulseQuote(quote.sell) }));
      values.append(buy, sell);
      card.title = quote.updated_at ? `Actualizado ${pulseDate(quote.updated_at, { includeTime: true })}` : '';
      card.append(head, values);
      fragment.appendChild(card);
    });
    container.replaceChildren(fragment);
  }

  function populateConverterQuotes(quotes) {
    const select = get('convQuote');
    const previous = select.value;
    const usable = quotes.filter((quote) => (
      Number(quote.buy) > 0 || Number(quote.sell) > 0
    ));
    select.replaceChildren(...usable.map((quote) => {
      const option = doc.createElement('option');
      option.value = quote.code;
      option.textContent = quote.name;
      return option;
    }));
    const stored = win.localStorage.getItem('tf_conv_quote');
    const preferred = [previous, stored, 'blue', 'bolsa'].find((code) => (
      code && usable.some((quote) => quote.code === code)
    ));
    if (preferred) select.value = preferred;
    renderConversion();
  }

  function renderConversion() {
    const toUsd = converterDirection === 'ARS_USD';
    get('convFromLabel').textContent = toUsd ? 'TENGO (ARS)' : 'TENGO (USD)';
    get('convToLabel').textContent = toUsd ? 'EQUIVALE A (USD)' : 'EQUIVALE A (ARS)';
    const quote = converterQuotes.find((item) => item.code === get('convQuote').value);
    const conversion = convertCurrency(get('convAmount').value, quote, converterDirection);
    const resultNode = get('convResult');
    if (!conversion) {
      resultNode.textContent = '—';
      get('convDetail').textContent = quote
        ? 'Escribí un monto para convertir.'
        : 'Esperando cotizaciones…';
      return;
    }
    const symbol = toUsd ? 'US$' : '$';
    resultNode.textContent = `${symbol} ${conversion.result.toLocaleString('es-AR', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
    get('convDetail').textContent = `${text(quote.name)} · ${conversion.side} $ ${fmt(conversion.rate)}`;
  }

  function swapConverterDirection() {
    converterDirection = converterDirection === 'ARS_USD' ? 'USD_ARS' : 'ARS_USD';
    renderConversion();
  }

  function onConverterQuoteChange() {
    try {
      win.localStorage.setItem('tf_conv_quote', get('convQuote').value);
    } catch { /* sin storage */ }
    renderConversion();
  }

  // Zoom por arrastre reutilizable para gráficos de línea con eje de categorías.
  // Mapea píxeles a índices de label y fija scales.x.min/max. Sin librerías
  // externas (mouse + touch vía Pointer Events), compatible con la CSP.
  function bindDragZoom({ canvasId, boxId, resetBtnId, getChart }) {
    const canvas = get(canvasId);
    const box = get(boxId);
    const resetBtn = get(resetBtnId);
    let dragging = false;
    let startPx = 0;
    const clampX = (px, area) => Math.min(Math.max(px, area.left), area.right);

    canvas.addEventListener('pointerdown', (event) => {
      const chart = getChart();
      if (!chart || !chart.chartArea) return;
      const area = chart.chartArea;
      if (event.offsetX < area.left || event.offsetX > area.right) return;
      dragging = true;
      startPx = clampX(event.offsetX, area);
      box.style.top = `${area.top}px`;
      box.style.height = `${area.bottom - area.top}px`;
      box.style.left = `${startPx}px`;
      box.style.width = '0px';
      box.classList.remove('hide');
      try { canvas.setPointerCapture(event.pointerId); } catch { /* sin captura */ }
    });

    canvas.addEventListener('pointermove', (event) => {
      if (!dragging) return;
      const chart = getChart();
      if (!chart) return;
      const current = clampX(event.offsetX, chart.chartArea);
      box.style.left = `${Math.min(startPx, current)}px`;
      box.style.width = `${Math.abs(current - startPx)}px`;
    });

    const finish = (event) => {
      if (!dragging) return;
      dragging = false;
      box.classList.add('hide');
      const chart = getChart();
      if (!chart) return;
      const endPx = clampX(event.offsetX, chart.chartArea);
      if (Math.abs(endPx - startPx) < 12) return; // fue un toque, no un arrastre
      const scale = chart.scales.x;
      const total = chart.data.labels.length;
      const clampIdx = (value) => Math.min(Math.max(Math.round(value), 0), total - 1);
      const a = clampIdx(scale.getValueForPixel(startPx));
      const b = clampIdx(scale.getValueForPixel(endPx));
      if (a === b) return;
      chart.options.scales.x.min = Math.min(a, b);
      chart.options.scales.x.max = Math.max(a, b);
      chart.update('none');
      resetBtn.classList.remove('hide');
    };

    canvas.addEventListener('pointerup', finish);
    canvas.addEventListener('pointercancel', () => {
      dragging = false;
      box.classList.add('hide');
    });
    const reset = () => {
      const chart = getChart();
      if (!chart) return;
      chart.options.scales.x.min = undefined;
      chart.options.scales.x.max = undefined;
      chart.update('none');
      resetBtn.classList.add('hide');
    };
    canvas.addEventListener('dblclick', reset);
    resetBtn.addEventListener('click', reset);
  }

  const DOLLAR_HISTORY_COLORS = {
    oficial: '#5aa9ff',
    blue: '#b07cff',
    bolsa: '#3ddc84',
    contadoconliqui: '#ffb020',
  };

  function toggleDollarHistory() {
    const panel = get('dollarHistory');
    const button = get('btnToggleDollarHistory');
    const opening = panel.classList.contains('hide');
    panel.classList.toggle('hide', !opening);
    button.setAttribute('aria-expanded', String(opening));
    if (opening) loadDollarHistory().catch(() => {});
  }

  async function loadDollarHistory({ refresh = false } = {}) {
    if (dollarHistoryInFlight) return dollarHistoryInFlight;
    if (dollarHistorySeries && !refresh) {
      renderDollarHistory();
      return dollarHistorySeries;
    }
    get('dollarHistoryStatus').textContent = 'Consultando el histórico del dólar…';
    dollarHistoryInFlight = (async () => {
      try {
        const payload = await api(refresh ? '/pulso/dolares/historial?refresh=true' : '/pulso/dolares/historial');
        dollarHistorySeries = Array.isArray(payload?.series) ? payload.series : [];
        renderDollarHistory(payload?.warning);
        return dollarHistorySeries;
      } catch (error) {
        get('dollarHistoryStatus').textContent = errorMessage(error, 'No pude cargar el histórico del dólar');
        return null;
      } finally {
        dollarHistoryInFlight = null;
      }
    })();
    return dollarHistoryInFlight;
  }

  function setDollarHistoryRange(range) {
    if (!(range in DOLLAR_HISTORY_RANGES) || range === dollarHistoryRange) return;
    dollarHistoryRange = range;
    doc.querySelectorAll('[data-dollar-range]').forEach((button) => {
      button.classList.toggle('on', button.dataset.dollarRange === range);
    });
    renderDollarHistory();
  }

  function renderDollarHistory(warning) {
    if (chartDollarHistory) chartDollarHistory.destroy();
    chartDollarHistory = null;
    get('btnDollarZoomReset').classList.add('hide');
    const series = Array.isArray(dollarHistorySeries) ? dollarHistorySeries : [];
    if (!ChartCtor || !series.length) {
      get('dollarHistoryStatus').textContent = warning || 'No hay datos para mostrar.';
      return;
    }
    // Eje X compartido: unión ordenada de todas las fechas del rango.
    const perSeries = series.map((line) => ({
      line,
      points: sliceSeriesByRange(line.points, dollarHistoryRange),
    }));
    const labelSet = new Set();
    for (const { points } of perSeries) {
      for (const point of points) labelSet.add(point.date);
    }
    const labels = [...labelSet].sort();
    const datasets = perSeries.map(({ line, points }) => {
      const byDate = new Map(points.map((point) => [point.date, point.value]));
      const color = DOLLAR_HISTORY_COLORS[line.code] || '#9a9a95';
      return {
        label: line.name,
        data: labels.map((date) => (byDate.has(date) ? byDate.get(date) : null)),
        borderColor: color,
        backgroundColor: color,
        borderWidth: 2,
        pointRadius: 0,
        pointHitRadius: 6,
        spanGaps: true,
        tension: .2,
      };
    });
    chartDollarHistory = new ChartCtor(get('chartDollarHistory'), {
      type: 'line',
      data: { labels, datasets },
      options: {
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { position: 'top', labels: { color: '#9a9a95', font: { size: 10 }, boxWidth: 12, usePointStyle: true } },
          tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: $ ${Number(ctx.parsed.y).toLocaleString('es-AR', { maximumFractionDigits: 2 })}` } },
        },
        scales: {
          x: { ticks: { color: '#747471', font: { size: 8 }, maxRotation: 0, autoSkipPadding: 24 }, grid: { display: false } },
          y: { ticks: { color: '#747471', font: { size: 8 }, callback: (value) => `$ ${Number(value).toLocaleString('es-AR', { maximumFractionDigits: 0 })}` }, grid: { color: 'rgba(116,116,113,.17)' } },
        },
      },
    });
    get('dollarHistoryStatus').textContent = `${series.length} referencias · ${labels.length} fechas${warning ? ` · ${warning}` : ''}`;
  }

  function indicatorValue(item) {
    const unit = text(item.unit).toLowerCase();
    const value = Number(item.value || 0).toLocaleString('es-AR', { maximumFractionDigits: 2 });
    if (unit.includes('%') || unit.includes('porcentaje')) return `${value} %`;
    if (unit.includes('millones') && unit.includes('usd')) return `US$ ${value} M`;
    if (unit.includes('pesos')) return `$ ${value}`;
    return value;
  }

  function renderIndicators(section) {
    setPulseMeta('pulseIndicatorsMeta', section);
    const container = get('pulseIndicators');
    const items = Array.isArray(section?.items) ? section.items : [];
    if (!items.length) {
      replaceWithMessage(container, section?.warning || 'El BCRA no devolvió indicadores.');
      return;
    }
    const fragment = doc.createDocumentFragment();
    for (const item of items) {
      const row = element('div', { className: 'indicator-row' });
      const copy = element('div', { className: 'indicator-copy' });
      const name = element('div', { className: 'indicator-name-row' });
      name.append(
        element('strong', { textContent: item.name }),
        infoButton(indicatorInfoKey(item.name), `Qué significa ${item.name}`),
      );
      copy.append(
        name,
        element('small', { textContent: item.date ? `Dato al ${item.date}` : 'Fecha no informada' }),
      );
      const value = element('div', { className: 'indicator-value', textContent: indicatorValue(item) });
      value.appendChild(element('small', { textContent: item.unit }));
      row.append(copy, value);
      fragment.appendChild(row);
    }
    container.replaceChildren(fragment);
  }

  function renderNews(section) {
    setPulseMeta('pulseNewsMeta', section);
    const container = get('pulseNews');
    const items = Array.isArray(section?.items) ? section.items : [];
    if (!items.length) {
      replaceWithMessage(container, section?.warning || 'No hay titulares disponibles.');
      return;
    }
    const fragment = doc.createDocumentFragment();
    items.forEach((item, index) => {
      const card = element('a', { className: 'news-card' });
      card.href = item.url;
      card.target = '_blank';
      card.rel = 'noopener noreferrer';
      card.appendChild(element('span', {
        className: 'news-card-index',
        textContent: `${String(index + 1).padStart(2, '0')} / ${text(item.source).toUpperCase()}`,
      }));
      card.appendChild(element('h3', { textContent: item.title }));
      const footer = element('footer');
      footer.append(
        element('span', { textContent: item.source }),
        element('span', { textContent: pulseDate(item.published_at) }),
      );
      card.appendChild(footer);
      fragment.appendChild(card);
    });
    container.replaceChildren(fragment);
  }

  function renderPulse(data) {
    renderDollars(data?.dollars);
    renderMarkets(data?.markets);
    renderIndicators(data?.indicators);
    renderNews(data?.news);
  }

  async function loadPulse({ refresh = false } = {}) {
    if (pulseInFlight) return pulseInFlight;
    const button = get('btnPulseRefresh');
    button.disabled = true;
    loadBcraSituation().catch(() => {});
    pulseInFlight = (async () => {
      try {
        const payload = await api(refresh ? '/pulso?refresh=true' : '/pulso');
        renderPulse(payload);
        if (bondFavoritesCustomized) loadBonds().catch(() => {});
      } catch (error) {
        const message = errorMessage(error, 'No pude actualizar el pulso financiero');
        replaceWithMessage(get('pulseDollars'), message);
        replaceWithMessage(get('pulseMarkets'), message);
        replaceWithMessage(get('pulseIndicators'), message);
        replaceWithMessage(get('pulseNews'), message);
      } finally {
        pulseInFlight = null;
        button.disabled = false;
      }
    })();
    return pulseInFlight;
  }

  // ─── Ahorro ───────────────────────────────────────────────────────────────
  const AHORRO_TIPOS = {
    usd: { label: 'Dólares', icon: '💵', cantidad: 'CANTIDAD (USD)' },
    plazo_fijo: { label: 'Plazo fijo', icon: '🏦', cantidad: null },
    bono: { label: 'Bono', icon: '📈', cantidad: 'NOMINALES' },
    fondo: { label: 'Fondo', icon: '🪙', cantidad: null },
    otro: { label: 'Otro', icon: '📦', cantidad: null },
  };

  function updateAhorroForm() {
    const tipo = get('ahTipo').value;
    const spec = AHORRO_TIPOS[tipo] || AHORRO_TIPOS.otro;
    get('ahCantidadField').classList.toggle('hide', !spec.cantidad);
    if (spec.cantidad) get('ahCantidadLabel').textContent = spec.cantidad;
    get('ahSimboloField').classList.toggle('hide', tipo !== 'bono');
    // La tasa vale para todo menos bonos: un plazo fijo la exige (TNA), un FCI
    // como Cocos Pesos Plus informa TEA, y unos USD remunerados también rinden.
    get('ahTasaField').classList.toggle('hide', tipo === 'bono');
    get('ahTasaLabel').textContent = tipo === 'plazo_fijo' ? 'TASA ANUAL %' : 'TASA ANUAL % (OPCIONAL)';
    get('ahTasaTipo').value = tipo === 'plazo_fijo' ? 'TNA' : (tipo === 'fondo' ? 'TEA' : get('ahTasaTipo').value);
    get('ahValorField').classList.toggle('hide', tipo !== 'fondo' && tipo !== 'otro');
    get('ahVencField').classList.toggle('hide', tipo !== 'plazo_fijo');
  }

  async function loadAhorro({ refresh = false } = {}) {
    if (ahorroInFlight) return ahorroInFlight;
    if (ahorroResumen && !refresh) {
      renderAhorro();
      return ahorroResumen;
    }
    ahorroInFlight = (async () => {
      try {
        const payload = await api(`/ahorros/resumen?dolar=${dolarType}`);
        ahorroResumen = payload;
        renderAhorro();
        return payload;
      } catch (error) {
        replaceWithMessage(get('ahorroList'), errorMessage(error, 'No pude cargar tus ahorros'));
        return null;
      } finally {
        ahorroInFlight = null;
      }
    })();
    return ahorroInFlight;
  }

  function ahorroMoney(value) {
    return `$ ${fmt(value)}`;
  }

  function renderAhorro() {
    const totals = ahorroResumen?.totales || {};
    get('ahTotalAporte').textContent = ahorroMoney(totals.aportado_ars);
    get('ahTotalValor').textContent = ahorroMoney(totals.valor_ars);
    const performanceNode = get('ahTotalRend');
    const performance = Number(totals.rendimiento_ars || 0);
    performanceNode.textContent = `${performance >= 0 ? '+' : ''}${ahorroMoney(performance)}`;
    performanceNode.className = performance >= 0 ? 'pos' : 'neg';
    const pct = Number(totals.rendimiento_pct);
    get('ahTotalRendPct').textContent = Number.isFinite(pct)
      ? `${pct >= 0 ? '+' : ''}${pct.toLocaleString('es-AR', { maximumFractionDigits: 2 })}%`
      : '';
    const rate = Number(ahorroResumen?.dolar?.valor);
    const pending = Number(totals.sin_valorizar || 0);
    const metaParts = [];
    if (Number.isFinite(rate) && rate > 0) {
      metaParts.push(`USD valorizado al ${text(ahorroResumen.dolar.tipo).toUpperCase()} compra: $ ${fmt(rate)}`);
    }
    if (pending > 0) metaParts.push(`${pending} posición(es) sin valorizar`);
    get('ahMeta').textContent = metaParts.join(' · ');

    renderAhorroChart();
    renderAhorroList();
  }

  function renderAhorroChart() {
    if (chartAhorro) chartAhorro.destroy();
    chartAhorro = null;
    const positions = Array.isArray(ahorroResumen?.posiciones) ? ahorroResumen.posiciones : [];
    if (!ChartCtor || !positions.length) return;
    const totals = new Map();
    for (const position of positions) {
      const label = AHORRO_TIPOS[position.tipo_activo]?.label || position.tipo_activo;
      const value = Number(position.valor_actual ?? position.aporte_ars ?? 0);
      if (value > 0) totals.set(label, (totals.get(label) || 0) + value);
    }
    if (!totals.size) return;
    chartAhorro = new ChartCtor(get('chartAhorro'), {
      type: 'doughnut',
      data: {
        labels: [...totals.keys()],
        datasets: [{
          data: [...totals.values()],
          backgroundColor: ['#ff6b19', '#d9d9d4', '#a9a9a4', '#8e8e89', '#6d6d69'],
        }],
      },
      options: { plugins: { legend: { position: 'bottom', labels: { color: '#747471', font: { size: 11 } } } }, cutout: '62%' },
    });
  }

  function renderAhorroList() {
    const container = get('ahorroList');
    const positions = Array.isArray(ahorroResumen?.posiciones) ? ahorroResumen.posiciones : [];
    if (!positions.length) {
      replaceWithMessage(container, 'Todavía no registraste ahorros. Cargá tu primera posición abajo.');
      return;
    }
    const fragment = doc.createDocumentFragment();
    for (const position of positions) {
      const spec = AHORRO_TIPOS[position.tipo_activo] || AHORRO_TIPOS.otro;
      const row = element('div', { className: 'savings-row' });

      const info = element('div', { className: 'savings-row-info' });
      const title = element('strong');
      title.textContent = `${spec.icon} ${position.descripcion}`;
      const subtitleParts = [spec.label];
      if (position.simbolo) subtitleParts.push(position.simbolo);
      if (position.fecha_aporte) subtitleParts.push(`desde ${position.fecha_aporte}`);
      if (position.detalle) subtitleParts.push(position.detalle);
      info.append(title, element('small', { textContent: subtitleParts.join(' · ') }));

      const numbers = element('div', { className: 'savings-row-numbers' });
      numbers.appendChild(element('span', { textContent: `Aporte $ ${fmt(position.aporte_ars ?? position.monto_aporte)}` }));
      if (position.valorizado) {
        numbers.appendChild(element('strong', { textContent: `Hoy $ ${fmt(position.valor_actual)}` }));
        const performance = Number(position.rendimiento || 0);
        const pct = Number(position.rendimiento_pct);
        numbers.appendChild(element('span', {
          className: `savings-performance ${performance >= 0 ? 'positive' : 'negative'}`,
          textContent: `${performance >= 0 ? '↑' : '↓'} $ ${fmt(Math.abs(performance))}${Number.isFinite(pct) ? ` (${pct >= 0 ? '+' : ''}${pct.toLocaleString('es-AR', { maximumFractionDigits: 2 })}%)` : ''}`,
        }));
      } else {
        numbers.appendChild(element('span', { className: 'savings-unvalued', textContent: 'Sin valorizar' }));
      }

      const actions = element('div', { className: 'savings-row-actions' });
      if (position.tipo_activo === 'fondo' || position.tipo_activo === 'otro') {
        const valueInput = doc.createElement('input');
        valueInput.type = 'number';
        valueInput.inputMode = 'decimal';
        valueInput.placeholder = 'Valor hoy';
        if (position.valor_manual != null) valueInput.value = String(position.valor_manual);
        const saveValue = element('button', { className: 'text-button', textContent: 'Actualizar' });
        saveValue.type = 'button';
        saveValue.addEventListener('click', () => {
          const amount = Number(valueInput.value);
          if (!Number.isFinite(amount) || amount < 0) {
            toast('Poné un valor válido.');
            return;
          }
          patchAhorro(position.id, { valor_manual: amount.toFixed(2) });
        });
        actions.append(valueInput, saveValue);
      }
      const close = element('button', { className: 'text-button', textContent: 'Cerrar posición', title: 'Marcar como cerrada (deja de sumar)' });
      close.type = 'button';
      close.addEventListener('click', () => patchAhorro(position.id, { cerrado: true }));
      actions.appendChild(close);
      actions.appendChild(makeDeleteButton('Borrar esta posición', () => deleteAhorro(position.id)));

      row.append(info, numbers, actions);
      fragment.appendChild(row);
    }
    container.replaceChildren(fragment);
  }

  async function patchAhorro(id, changes) {
    try {
      await api(`/ahorros/${id}`, { method: 'PATCH', body: JSON.stringify(changes) });
      toast('Posición actualizada ✔');
      await loadAhorro({ refresh: true });
    } catch (error) {
      toast(errorMessage(error, 'No pude actualizar la posición'));
    }
  }

  async function deleteAhorro(id) {
    try {
      await api(`/ahorros/${id}`, { method: 'DELETE' });
      toast('Posición borrada.');
      await loadAhorro({ refresh: true });
    } catch (error) {
      toast(errorMessage(error, 'No pude borrar la posición'));
    }
  }

  async function createAhorro() {
    const tipo = get('ahTipo').value;
    const body = {
      tipo_activo: tipo,
      descripcion: get('ahDesc').value.trim(),
      moneda_aporte: get('ahMoneda').value,
    };
    const monto = Number(get('ahMonto').value);
    if (!body.descripcion || !Number.isFinite(monto) || monto <= 0) {
      toast('Completá descripción y aporte.');
      return;
    }
    body.monto_aporte = monto.toFixed(2);
    const cantidad = Number(get('ahCantidad').value);
    if (Number.isFinite(cantidad) && cantidad > 0 && (tipo === 'usd' || tipo === 'bono')) {
      body.cantidad = String(cantidad);
    }
    if (tipo === 'bono') body.simbolo = get('ahSimbolo').value.trim().toUpperCase();
    if (tipo !== 'bono') {
      const tasa = Number(get('ahTasa').value);
      if (get('ahTasa').value !== '' && Number.isFinite(tasa) && tasa >= 0) {
        body.tasa = String(tasa);
        body.tasa_tipo = get('ahTasaTipo').value;
      }
    }
    if (tipo === 'plazo_fijo') {
      const vencimiento = get('ahVenc').value;
      if (vencimiento) body.vencimiento = vencimiento;
    }
    if (tipo === 'fondo' || tipo === 'otro') {
      const manual = Number(get('ahValor').value);
      if (Number.isFinite(manual) && manual >= 0) body.valor_manual = manual.toFixed(2);
    }
    const fecha = get('ahFecha').value;
    if (fecha) body.fecha_aporte = fecha;

    const button = get('btnAhorroCrear');
    button.disabled = true;
    try {
      await api('/ahorros', { method: 'POST', body: JSON.stringify(body) });
      get('ahMsg').textContent = 'Posición registrada.';
      get('ahDesc').value = '';
      get('ahMonto').value = '';
      get('ahCantidad').value = '';
      get('ahSimbolo').value = '';
      get('ahTasa').value = '';
      get('ahValor').value = '';
      get('ahVenc').value = '';
      toast('Ahorro registrado ✔');
      await loadAhorro({ refresh: true });
    } catch (error) {
      toast(errorMessage(error, 'No pude registrar el ahorro'));
    } finally {
      button.disabled = false;
    }
  }

  function showBcraSetup() {
    get('bcraSetup').classList.remove('hide');
    get('bcraResult').classList.add('hide');
  }

  function showBcraResult() {
    get('bcraSetup').classList.add('hide');
    get('bcraResult').classList.remove('hide');
  }

  function renderBcraHistory(history) {
    if (chartBcraHistory) chartBcraHistory.destroy();
    chartBcraHistory = null;
    if (!ChartCtor || !Array.isArray(history) || !history.length) return;
    const ordered = history.slice().sort((left, right) =>
      text(left.period).localeCompare(text(right.period)));
    chartBcraHistory = new ChartCtor(get('chartBcraHistory'), {
      type: 'line',
      data: {
        labels: ordered.map((item) => pulsePeriod(item.period)),
        datasets: [{
          data: ordered.map((item) => Number(item.total_amount || 0)),
          borderColor: '#ff6b19',
          backgroundColor: 'rgba(255,107,25,.10)',
          borderWidth: 2,
          pointRadius: 2,
          pointBackgroundColor: '#ff6b19',
          fill: true,
          tension: .32,
        }],
      },
      options: {
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: '#747471', font: { size: 8 }, maxRotation: 0 }, grid: { display: false } },
          y: { ticks: { color: '#747471', font: { size: 8 } }, grid: { color: 'rgba(116,116,113,.17)' } },
        },
      },
    });
  }

  function renderBcraEntities(items, available) {
    const container = get('bcraEntities');
    if (!Array.isArray(items) || !items.length) {
      replaceWithMessage(container, available === false
        ? 'No pudimos leer las entidades en este momento.'
        : 'No hay entidades informadas en el último período.');
      return;
    }
    const fragment = doc.createDocumentFragment();
    for (const item of items) {
      const row = element('div', { className: 'bcra-entity' });
      const name = element('div', { className: 'bcra-entity-name' });
      const details = [item.situation_label];
      if (Number(item.days_overdue) > 0) details.push(`${item.days_overdue} días de atraso`);
      if (Array.isArray(item.flags) && item.flags.length) details.push(item.flags.join(' · '));
      name.append(
        element('strong', { textContent: item.entity }),
        element('small', { textContent: details.filter(Boolean).join(' · ') }),
      );
      const amount = element('div', { className: 'bcra-entity-amount' });
      amount.append(
        element('strong', { textContent: pulseMoney(item.amount, 'ARS') }),
        element('small', { textContent: `Situación ${item.situation || '—'}` }),
      );
      row.append(name, amount);
      fragment.appendChild(row);
    }
    container.replaceChildren(fragment);
  }

  function renderBcra(data) {
    if (!data?.configured) {
      showBcraSetup();
      return;
    }
    showBcraResult();
    const current = data.current || {};
    const available = data.available !== false;
    const risk = Number(data.max_situation ?? current.max_situation ?? 0);
    get('bcraMaskedId').textContent = data.profile?.identification_masked || '—';
    get('bcraDenomination').textContent = data.name || 'Perfil BCRA vinculado';
    const badge = get('bcraSituationBadge');
    for (let value = 1; value <= 5; value += 1) badge.classList.remove(`risk-${value}`);
    if (risk >= 1 && risk <= 5) badge.classList.add(`risk-${risk}`);
    badge.textContent = available
      ? (risk ? `Situación ${risk} · ${data.situation_label || current.situation_label}` : 'Sin registros informados')
      : 'BCRA sin conexión';
    get('bcraTotal').textContent = available ? pulseMoney(current.total_amount, 'ARS') : '—';
    get('bcraEntityCount').textContent = available ? text(current.entities_count || 0) : '—';
    get('bcraPeriod').textContent = pulsePeriod(current.period);
    get('bcraFetchedAt').textContent = data.fetched_at
      ? `Lectura ${pulseDate(data.fetched_at, { includeTime: true })}${data.stale ? ' · desactualizada' : ''}`
      : 'Todavía sin lectura';

    const warnings = Array.isArray(data.partial_warnings) ? data.partial_warnings.filter(Boolean) : [];
    const warningNode = get('bcraWarnings');
    if (warnings.length) {
      warningNode.textContent = warnings.join(' ');
      warningNode.classList.remove('hide');
    } else {
      warningNode.classList.add('hide');
      warningNode.textContent = '';
    }

    renderBcraEntities(current.entities, available);
    renderBcraHistory(data.history);
    const checksSummary = data.rejected_checks || {};
    const checks = Array.isArray(checksSummary.items) ? checksSummary.items : [];
    const checksCount = Number(checksSummary.count ?? checks.length);
    const checksNode = get('bcraChecks');
    if (checksCount > 0) {
      const total = Number(checksSummary.total_amount
        ?? checks.reduce((sum, item) => sum + Number(item.amount || 0), 0));
      checksNode.replaceChildren(element('div', {
        className: 'bcra-check-alert',
        textContent: `${checksCount} cheque${checksCount === 1 ? '' : 's'} rechazado${checksCount === 1 ? '' : 's'} · ${pulseMoney(total, 'ARS')}`,
      }));
    } else {
      checksNode.replaceChildren(element('span', { textContent: 'Sin cheques rechazados informados.' }));
    }
  }

  async function loadBcraSituation({ refresh = false } = {}) {
    if (bcraInFlight) return bcraInFlight;
    const button = get('btnRefreshBcra');
    button.disabled = true;
    bcraInFlight = (async () => {
      try {
        const data = await api(refresh ? '/pulso/bcra/actualizar' : '/pulso/bcra/situacion', refresh ? { method: 'POST' } : {});
        renderBcra(data);
      } catch (error) {
        toast(errorMessage(error, 'No pude leer la situación BCRA'));
      } finally {
        bcraInFlight = null;
        button.disabled = false;
      }
    })();
    return bcraInFlight;
  }

  async function saveBcraProfile() {
    const identification = get('bcraId').value.trim();
    if (!identification || !get('bcraConsent').checked) {
      toast('Completá el identificador y confirmá la autorización');
      return;
    }
    const button = get('btnSaveBcra');
    button.disabled = true;
    try {
      await api('/pulso/bcra/perfil', {
        method: 'PUT',
        body: JSON.stringify({ identification, consent: true }),
      });
      get('bcraId').value = '';
      get('bcraConsent').checked = false;
      showBcraResult();
      await loadBcraSituation();
    } catch (error) {
      toast(errorMessage(error, 'No pude vincular el perfil BCRA'));
    } finally {
      button.disabled = false;
    }
  }

  async function deleteBcraProfile() {
    if (!win.confirm('¿Eliminar el identificador y la lectura BCRA guardada?')) return;
    const button = get('btnDeleteBcra');
    button.disabled = true;
    try {
      await api('/pulso/bcra/perfil', { method: 'DELETE' });
      if (chartBcraHistory) chartBcraHistory.destroy();
      chartBcraHistory = null;
      get('bcraId').value = '';
      get('bcraConsent').checked = false;
      showBcraSetup();
      toast('Perfil BCRA eliminado');
    } catch (error) {
      toast(errorMessage(error, 'No pude eliminar el perfil BCRA'));
    } finally {
      button.disabled = false;
    }
  }

  function showLogin() {
    get('app').classList.add('hide');
    get('login').classList.remove('hide');
    get('cfgUrl').value = config.url || `${win.location.origin}/api`;
  }

  async function authenticateWithKey(apiKey) {
    const result = await api('/session', {
      method: 'POST',
      body: JSON.stringify({ api_key: apiKey }),
    });
    if (result?.authenticated !== true) {
      throw new ApiError('error', 'La API no confirmó la sesión', { payload: result });
    }
  }

  async function migrateLegacyKey() {
    const legacyKey = win.localStorage.getItem('tf_key') || '';
    if (!legacyKey) return false;
    try {
      await authenticateWithKey(legacyKey);
      win.localStorage.removeItem('tf_key');
      return true;
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        win.localStorage.removeItem('tf_key');
      }
      return false;
    }
  }

  async function saveConfig() {
    const url = get('cfgUrl').value.trim();
    const key = get('cfgKey').value.trim();
    if (!url || !key) {
      toast('Completá URL y key');
      return;
    }
    config = { url };
    const button = get('btnLogin');
    button.disabled = true;
    try {
      await authenticateWithKey(key);
      win.localStorage.setItem('tf_url', config.url);
      win.localStorage.removeItem('tf_key');
      get('cfgKey').value = '';
      boot();
    } catch (error) {
      toast(errorMessage(error, 'No se pudo iniciar sesión'));
    } finally {
      button.disabled = false;
    }
  }

  async function logout(event) {
    event?.preventDefault();
    try {
      await api('/session', { method: 'DELETE' });
    } finally {
      win.localStorage.removeItem('tf_key');
      win.location.reload();
    }
  }

  function bindEvents() {
    doc.addEventListener('click', handleInfoClick);
    doc.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') closeInfo();
    });
    win.addEventListener('resize', closeInfo);
    win.addEventListener('scroll', closeInfo, true);
    get('btnLogin').addEventListener('click', saveConfig);
    get('cfgKey').addEventListener('keydown', (event) => {
      if (event.key === 'Enter') saveConfig();
    });
    get('btnLogout').addEventListener('click', logout);
    get('themeToggle').addEventListener('click', toggleTheme);
    doc.querySelectorAll('[data-tab]').forEach((button) => button.addEventListener('click', () => setTab(button.dataset.tab)));
    doc.querySelectorAll('[data-moneda]').forEach((button) => button.addEventListener('click', () => setCurrency(button.dataset.moneda)));
    doc.querySelectorAll('[data-tipo]').forEach((button) => button.addEventListener('click', () => setTransactionType(button.dataset.tipo)));
    doc.querySelectorAll('.grp').forEach((button) => button.addEventListener('click', () => setAnalysisGroup(button.dataset.g)));
    get('aMon').addEventListener('change', () => analysisLoader.render());
    get('aTipo').addEventListener('change', () => analysisLoader.render());
    get('fBenef').addEventListener('change', autocompleteBeneficiary);
    get('btnEnviar').addEventListener('click', submitTransaction);
    get('btnImportar').addEventListener('click', importBatch);
    get('btnBudgetAdd').addEventListener('click', () => addBudgetEditorRow());
    get('btnBudgetSave').addEventListener('click', saveBudgets);
    get('btnCsv').addEventListener('click', exportAnalysisCsv);
    doc.querySelectorAll('[data-dolar]').forEach((button) => {
      button.addEventListener('click', () => setDolarType(button.dataset.dolar));
    });
    get('btnPulseRefresh').addEventListener('click', () => loadPulse({ refresh: true }));
    get('btnConvSwap').addEventListener('click', swapConverterDirection);
    get('convAmount').addEventListener('input', renderConversion);
    get('convQuote').addEventListener('change', onConverterQuoteChange);
    get('btnToggleDollarHistory').addEventListener('click', toggleDollarHistory);
    doc.querySelectorAll('[data-dollar-range]').forEach((button) => {
      button.addEventListener('click', () => setDollarHistoryRange(button.dataset.dollarRange));
    });
    bindDragZoom({
      canvasId: 'chartDollarHistory',
      boxId: 'dollarZoomBox',
      resetBtnId: 'btnDollarZoomReset',
      getChart: () => chartDollarHistory,
    });
    bindDragZoom({
      canvasId: 'chartBondHistory',
      boxId: 'bondZoomBox',
      resetBtnId: 'btnBondZoomReset',
      getChart: () => chartBondHistory,
    });
    get('btnToggleBonds').addEventListener('click', toggleBondExplorer);
    get('btnRefreshBonds').addEventListener('click', () => loadBonds({ refresh: true }));
    get('bondSearch').addEventListener('input', () => renderBondExplorer({ resetLimit: true }));
    get('bondCurrency').addEventListener('change', () => renderBondExplorer({ resetLimit: true }));
    get('bondSettlement').addEventListener('change', () => renderBondExplorer({ resetLimit: true }));
    get('bondWithPrice').addEventListener('change', () => renderBondExplorer({ resetLimit: true }));
    get('bondTableScroll').addEventListener('scroll', handleBondTableScroll);
    doc.querySelectorAll('[data-bond-sort]').forEach((button) => {
      button.addEventListener('click', () => sortBonds(button.dataset.bondSort));
    });
    get('btnCloseBondDetail').addEventListener('click', closeBondDetail);
    doc.querySelectorAll('[data-bond-range]').forEach((button) => {
      button.addEventListener('click', () => setBondRange(button.dataset.bondRange));
    });
    get('btnAhorroRefresh').addEventListener('click', () => loadAhorro({ refresh: true }));
    get('btnAhorroCrear').addEventListener('click', createAhorro);
    get('ahTipo').addEventListener('change', updateAhorroForm);
    get('btnSaveBcra').addEventListener('click', saveBcraProfile);
    get('btnRefreshBcra').addEventListener('click', () => loadBcraSituation({ refresh: true }));
    get('btnDeleteBcra').addEventListener('click', deleteBcraProfile);
  }

  function boot() {
    get('login').classList.add('hide');
    get('app').classList.remove('hide');
    get('hoyLbl').textContent = businessDateLabel();
    setBusinessDateDefault();
    loadDashboard().catch(() => toast('No pude conectar con la API'));
    loadBeneficiaries();
  }

  async function start() {
    setTheme(win.localStorage.getItem('tf_theme') === 'light' ? 'light' : 'dark');
    bindEvents();
    config.url = config.url || `${win.location.origin}/api`;
    get('cfgUrl').value = config.url;
    try {
      const session = await api('/session');
      if (session?.authenticated === true) {
        win.localStorage.removeItem('tf_key');
        boot();
        return;
      }
      if (await migrateLegacyKey()) {
        boot();
        return;
      }
    } catch (error) {
      toast(errorMessage(error, 'No se pudo conectar con la API'));
    }
    showLogin();
  }

  return { start };
}

if (typeof window !== 'undefined' && typeof document !== 'undefined') {
  createApp().start().catch(() => {});
}
