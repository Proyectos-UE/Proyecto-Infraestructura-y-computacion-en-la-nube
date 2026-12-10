const $ = id => document.getElementById(id);

async function get(path) {
  const r = await fetch(path);
  const data = await r.json();
  if (!r.ok) {
    throw Error(typeof data.detail === 'string' ? data.detail : `Error HTTP ${r.status}`);
  }
  return data;
}

let offset = 0;
const limit = 10;

function text(id, value) {
  $(id).textContent = value;
}

async function list() {
  try {
    const q = new URLSearchParams(new FormData($('filters')));
    q.set('offset', offset);
    q.set('limit', limit);
    const d = await get('/injuries?' + q);
    $('rows').replaceChildren();

    for (const item of d.items) {
      const tr = document.createElement('tr');
      for (const key of ['id', 'player_name', 'club', 'Injury', 'Days', 'Games missed']) {
        const td = document.createElement('td');
        if (key === 'id') {
          const b = document.createElement('button');
          b.textContent = item.id;
          b.onclick = async () => {
            try {
              const x = await get('/injuries/' + item.id);
              text('detail', `${x.player_name} · ${x.player_age} años · ${x.player_position} · ${x.league} · ${x.injury_from_parsed} → ${x.injury_until_parsed}`);
            } catch (e) {
              text('detail', e.message);
            }
          };
          td.append(b);
        } else {
          td.textContent = item[key];
        }
        tr.append(td);
      }
      $('rows').append(tr);
    }

    text('status', `${d.total} resultados · página ${Math.floor(offset / limit) + 1}`);
    $('prev').disabled = offset === 0;
    $('next').disabled = offset + limit >= d.total;
  } catch (e) {
    text('status', e.message);
  }
}

$('filters').onsubmit = e => {
  e.preventDefault();
  offset = 0;
  list();
};

$('prev').onclick = () => {
  offset = Math.max(0, offset - limit);
  list();
};

$('next').onclick = () => {
  offset += limit;
  list();
};

$('specific').onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    const d = await get('/stats/' + f.get('group') + '/' + encodeURIComponent(f.get('value')));
    text('specificResult', JSON.stringify(d, null, 2));
  } catch (e) {
    text('specificResult', e.message);
  }
};

$('predict').onsubmit = async e => {
  e.preventDefault();
  try {
    const d = await get('/predictions/recovery?' + new URLSearchParams(new FormData(e.target)));
    text('prediction', `${d.estimated_days} días estimados · rango observado ${d.historical_min}–${d.historical_max} días · ${d.neighbours} casos similares. Estimación académica, no clínica.`);
  } catch (e) {
    text('prediction', e.message);
  }
};

(async () => {
  try {
    const d = await get('/stats');
    for (const [key, label] of Object.entries({
      total_injuries: 'Lesiones',
      total_days_lost: 'Días de baja',
      total_games_missed: 'Partidos perdidos',
      most_common_injury: 'Lesión frecuente'
    })) {
      const box = document.createElement('div');
      box.className = 'metric';
      const n = document.createElement('strong');
      n.textContent = d[key] ?? '—';
      box.append(n, document.createTextNode(label));
      $('stats').append(box);
    }

    const top = await get('/stats/injuries/top');
    for (const x of top) {
      const p = document.createElement('p');
      p.textContent = `${x.injury}: ${x.count}`;
      $('top').append(p);
    }
  } catch (e) {
    text('stats', e.message);
  }
  list();
})();