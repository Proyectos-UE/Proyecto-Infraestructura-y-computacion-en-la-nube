const $ = id => document.getElementById(id);
const fmt = value => new Intl.NumberFormat('es-ES', { maximumFractionDigits: 1 }).format(value);
const setText = (id, value) => { $(id).textContent = value; };
const datasetNames = {
  demo: 'Demostración · datos sintéticos',
  real: 'CSV local · declarado real',
  external: 'Fuente externa · procedencia no verificada',
  unknown: 'Base existente · procedencia no registrada'
};

async function get(path, signal) {
  const response = await fetch(path, { signal, headers: { Accept: 'application/json' } });
  let data;
  try { data = await response.json(); } catch { throw new Error(`Respuesta inesperada (HTTP ${response.status})`); }
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : `Error HTTP ${response.status}`;
    throw new Error(detail);
  }
  return data;
}

// All dataset values are assigned via textContent, never interpreted as HTML.
function node(tag, className = '', value = '') {
  const item = document.createElement(tag);
  if (className) item.className = className;
  item.textContent = value;
  return item;
}
function metric(label, value, note = '', icon = '', word = false) {
  const box = node('div', 'metric');
  const head = node('div', 'metric-label', label);
  if (icon) { const mark = node('span', 'metric-icon', icon); mark.setAttribute('aria-hidden', 'true'); head.append(mark); }
  box.append(head, node('strong', word ? 'word' : '', typeof value === 'number' ? fmt(value) : (value ?? '—')));
  if (note) box.append(node('small', '', note));
  return box;
}
function message(id, value, error = false) {
  const item = $(id);
  item.replaceChildren(node('p', error ? 'error-text' : 'hint', value));
}
function barChart(id, values, labelKey) {
  const target = $(id);
  target.replaceChildren();
  if (!values.length) { message(id, 'No hay registros para mostrar.'); return; }
  const max = Math.max(1, ...values.map(x => x.count));
  for (const value of values) {
    const row = node('div', 'bar-row');
    const track = node('div', 'bar-track');
    const fill = node('div', 'bar-fill');
    fill.style.width = `${Math.max(0, Math.min(100, 100 * value.count / max))}%`;
    track.setAttribute('aria-hidden', 'true');
    track.append(fill);
    row.append(node('span', 'bar-label', value[labelKey]), track, node('span', 'bar-number', fmt(value.count)));
    target.append(row);
  }
}

let offset = 0;
let listRequest;
let lastPage = null;
let currentDetail = null;
let specificRequest;
let predictionRequest;
let detailRequest;

function currentLimit() { return Number($('pageSize').value); }
function setListLoading(loading) {
  $('filters').querySelector('[type=submit]').disabled = loading;
  $('rows').setAttribute('aria-busy', String(loading));
  $('prev').disabled = loading || !lastPage || offset === 0;
  $('next').disabled = loading || !lastPage || offset + currentLimit() >= lastPage.total;
}
function emptyRows(text) {
  const tr = node('tr'); const td = node('td', 'empty-cell', text);
  td.colSpan = 7; tr.append(td); $('rows').replaceChildren(tr);
}

async function list() {
  listRequest?.abort();
  const request = new AbortController(); listRequest = request;
  const q = new URLSearchParams(new FormData($('filters')));
  for (const [key, value] of [...q]) if (!value.trim()) q.delete(key);
  q.set('offset', offset); q.set('limit', currentLimit());
  setListLoading(true); setText('status', 'Consultando SQLite…');
  $('status').classList.remove('error-text');
  try {
    const d = await get('/injuries?' + q, request.signal);
    if (listRequest !== request) return;
    lastPage = d;
    // A previous page can disappear after a concurrent deletion.
    if (!d.items.length && d.total > 0 && offset > 0) {
      offset = Math.floor((d.total - 1) / currentLimit()) * currentLimit();
      return list();
    }
    $('rows').replaceChildren();
    for (const item of d.items) {
      const tr = node('tr');
      const player = node('td'); const playerBox = node('div', 'player-cell');
      const initials = item.player_name.split(/\s+/).slice(0, 2).map(s => s[0] || '').join('').toUpperCase();
      const playerInfo = node('div'); playerInfo.append(node('strong', '', item.player_name), node('small', '', `#${item.id} · ${item.player_age} años`));
      playerBox.append(node('span', 'avatar', initials), playerInfo); player.append(playerBox); tr.append(player);
      tr.append(node('td', '', item.club));
      const injury = node('td'); injury.append(node('span', 'injury-label', item.Injury)); tr.append(injury);
      tr.append(node('td', '', item.Season), node('td', 'number' + (item.Days >= 30 ? ' days-long' : ''), fmt(item.Days)), node('td', 'number', fmt(item['Games missed'])));
      const action = node('td'); const button = node('button', 'secondary detail-button', 'Ver ficha');
      button.type = 'button'; button.setAttribute('aria-label', `Ver lesión ${item.id} de ${item.player_name}`);
      button.addEventListener('click', () => showDetail(item.id)); action.append(button); tr.append(action);
      $('rows').append(tr);
    }
    if (!d.items.length) emptyRows('No se encontraron lesiones con estos filtros.');
    const from = d.total ? offset + 1 : 0;
    setText('status', `${fmt(d.total)} resultados · ${fmt(from)}–${fmt(Math.min(offset + currentLimit(), d.total))}`);
    setText('pageInfo', `Página ${Math.floor(offset / currentLimit()) + 1} de ${Math.max(1, Math.ceil(d.total / currentLimit()))}`);
  } catch (error) {
    if (error.name === 'AbortError') return;
    if (listRequest !== request) return;
    lastPage = null; emptyRows('No se ha podido cargar la tabla. Vuelve a buscar.');
    setText('status', error.message); $('status').classList.add('error-text'); setText('pageInfo', 'Sin datos');
  } finally { if (listRequest === request) setListLoading(false); }
}

$('filters').addEventListener('submit', event => { event.preventDefault(); offset = 0; list(); });
$('filters').addEventListener('reset', () => { offset = 0; setTimeout(list, 0); });
$('pageSize').addEventListener('change', () => { offset = 0; list(); });
$('prev').addEventListener('click', () => { offset = Math.max(0, offset - currentLimit()); list(); });
$('next').addEventListener('click', () => { offset += currentLimit(); list(); });

async function showDetail(id) {
  detailRequest?.abort();
  const request = new AbortController(); detailRequest = request;
  const dialog = $('detailDialog');
  currentDetail = null; $('useScenario').disabled = true;
  setText('detailTitle', 'Detalle de lesión'); setText('detail', 'Cargando ficha…');
  if (!dialog.open) dialog.showModal();
  try {
    const d = await get('/injuries/' + id, request.signal);
    if (detailRequest !== request) return;
    currentDetail = d; setText('detailTitle', d.player_name);
    const fields = [['ID', d.id], ['Lesión', d.Injury], ['Edad registrada', d.player_age], ['Posición', d.player_position], ['Club', d.club], ['Liga', d.league], ['Temporada', d.Season], ['Días de baja', d.Days], ['Partidos perdidos', d['Games missed']], ['Inicio', d.injury_from_parsed], ['Fin', d.injury_until_parsed]];
    const grid = node('dl', 'details-grid');
    for (const [label, value] of fields) { const item = node('div'); item.append(node('dt', '', label), node('dd', '', value)); grid.append(item); }
    $('detail').replaceChildren(grid); $('useScenario').disabled = d.player_age < 16 || d.player_age > 60;
  } catch (error) { if (error.name !== 'AbortError' && detailRequest === request) message('detail', error.message, true); }
}
$('detailDialog').querySelector('.close-dialog').addEventListener('click', () => $('detailDialog').close());
$('detailDialog').addEventListener('close', () => { detailRequest?.abort(); });
$('useScenario').addEventListener('click', () => {
  if (!currentDetail) return;
  const f = $('predict').elements;
  f.injury.value = currentDetail.Injury; f.age.value = currentDetail.player_age; f.position.value = currentDetail.player_position; f.start_date.value = '';
  $('detailDialog').close(); $('predictor').scrollIntoView(); f.injury.focus({ preventScroll: true });
});

$('specific').elements.group.addEventListener('change', event => {
  const input = $('specific').elements.value;
  input.value = '';
  if (event.target.value === 'player') input.removeAttribute('list');
  else input.setAttribute('list', event.target.value === 'club' ? 'clubs' : 'seasons');
});
$('specific').addEventListener('submit', async event => {
  event.preventDefault(); specificRequest?.abort();
  const request = new AbortController(); specificRequest = request;
  const f = new FormData(event.target);
  setText('specificResult', 'Consultando estadísticas…');
  try {
    const d = await get('/stats/' + f.get('group') + '/' + encodeURIComponent(f.get('value').trim()), request.signal);
    if (specificRequest !== request) return;
    const grid = node('div', 'specific-metrics');
    grid.append(metric('Lesiones registradas', d.total_injuries), metric('Días de baja', d.total_days_lost), metric('Partidos perdidos', d.total_games_missed));
    $('specificResult').replaceChildren(node('strong', '', d[f.get('group')]), grid);
  } catch (error) { if (error.name !== 'AbortError' && specificRequest === request) message('specificResult', error.message, true); }
});

function fractionCard(label, count, total) {
  const card = node('div'); const track = node('div', 'bar-track'); const fill = node('div', 'bar-fill');
  fill.style.width = `${100 * count / total}%`; track.append(fill); track.setAttribute('aria-hidden', 'true');
  card.append(node('small', '', label), node('strong', '', `${count} de ${total}`), track);
  return card;
}
$('predict').addEventListener('submit', async event => {
  event.preventDefault(); predictionRequest?.abort();
  const request = new AbortController(); predictionRequest = request;
  const output = $('prediction'); const status = $('modelStatus');
  const button = event.target.querySelector('button'); button.disabled = true;
  output.className = 'result-empty'; setText('prediction', 'Buscando casos históricos…');
  status.className = 'status-pill neutral'; status.textContent = 'Calculando';
  const q = new URLSearchParams(new FormData(event.target));
  for (const [key, value] of [...q]) if (!value.trim()) q.delete(key);
  try {
    const d = await get('/predictions/estimate?' + q, request.signal);
    if (predictionRequest !== request) return;
    output.className = 'pred-result';
    const main = node('div', 'pred-main');
    main.append(metric('Días de baja estimados', d.estimated_days, `Rango observado: ${d.historical_min}–${d.historical_max} días`), metric('Partidos perdidos estimados', d.estimated_games, `Rango observado: ${d.games_min}–${d.games_max}`));
    const extra = node('div', 'pred-extra'); extra.append(fractionCard('Casos de 30 días o más', d.long_absence_cases, d.neighbours), fractionCard('Casos de 5 partidos o más', d.five_games_cases, d.neighbours));
    const dateLine = node('div', 'pred-date'); dateLine.append(node('span', '', 'Fecha final proyectada'), node('strong', '', d.estimated_end_date || 'Sin fecha de inicio'));
    const meta = node('p', 'pred-meta', `${d.neighbours} vecinos de ${fmt(d.eligible_cases)} casos elegibles · ${d.position || 'Todas las posiciones'} · corte histórico ${d.training_cutoff}. ${datasetNames[d.dataset] || datasetNames.unknown}. Las fracciones describen los vecinos, no son probabilidades clínicas.`);
    output.replaceChildren(main, extra, dateLine, meta);
    status.textContent = 'Calculado'; status.className = 'status-pill';
  } catch (error) {
    if (error.name !== 'AbortError' && predictionRequest === request) { status.textContent = 'Sin estimación'; status.className = 'status-pill error'; message('prediction', error.message, true); }
  } finally { if (predictionRequest === request) button.disabled = false; }
});

async function loadMetadata() {
  try {
    const data = await get('/metadata');
    setText('datasetLabel', datasetNames[data.dataset] || datasetNames.unknown);
    setText('datasetInfo', `${fmt(data.total_records)} registros · ${data.last_ingestion ? 'última ingesta ' + new Date(data.last_ingestion).toLocaleDateString('es-ES') : 'sin manifiesto registrado'} · uso académico`);
    await get('/health'); setText('apiStatus', 'API operativa');
  } catch (error) { setText('datasetInfo', error.message); setText('apiStatus', 'Sin conexión'); $('apiStatus').className = 'status-pill error'; }
}
async function loadStats() {
  try {
    const d = await get('/stats');
    $('stats').replaceChildren(metric('Lesiones registradas', d.total_injuries, 'Casos históricos', '▥'), metric('Días de baja', d.total_days_lost, 'Suma del dataset', '◷'), metric('Partidos perdidos', d.total_games_missed, 'Suma del dataset', '▦'), metric('Lesión más frecuente', d.most_common_injury ?? '—', 'Por recuento', '↗', true));
  } catch (error) { message('stats', error.message, true); }
  try { barChart('top', await get('/stats/injuries/top'), 'injury'); } catch (error) { message('top', error.message, true); }
  try { barChart('seasonsChart', await get('/stats/seasons'), 'season'); } catch (error) { message('seasonsChart', error.message, true); }
}
async function loadCatalog() {
  try {
    const catalog = await get('/catalog');
    for (const [key, values] of Object.entries(catalog)) {
      const list = $(key); if (!list) continue;
      list.replaceChildren(...values.map(value => { const option = document.createElement('option'); option.value = value; return option; }));
    }
  } catch (error) { console.warn('Catalogue unavailable; free-text filters remain enabled.'); }
}

loadMetadata(); loadStats(); loadCatalog(); list();
