import { drawWaves, configurePlot, tones, tracks, names } from './plots.js';
import { capture, toWave } from './record.js';

const $ = (id) => document.getElementById(id);
const symbols = {
  sliders:
    'M2 5h3m4 0h13M2 12h12m4 0h4M2 19h6m4 0h10 M9 5a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M18 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M12 19a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  clock: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
  book: 'M12 6Q8 3 2 4v15q6-1 10 2 4-3 10-2V4q-6-1-10 2v15',
  download: 'M12 2v13m-5-5 5 5 5-5M3 15v6h18v-6',
  upload: 'M12 16V3m-5 5 5-5 5 5M3 15v6h18v-6',
  audio: 'M2 10v4m5-8v12m5-16v20m5-16v12m5-8v4',
  reset: 'M3 11A9 9 0 1 1 6 19M3 5v6h6',
  record: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  chevron: 'M9 5l7 7-7 7',
  play: 'M6 3l14 9-14 9z',
  pause: 'M8 5v14M16 5v14',
  pulse: 'M1 12h5l4-9 5 18 3-9h5',
  bars: 'M3 21h18M5 17v-5m5 5V7m5 10V3m5 14V9',
  curve: 'M2 20h20M2 16C7-7 9 22 22 5',
  spectrum: 'M2 18v-4m4 4V8m4 10V3m4 15v-6m4 6V6m4 12v-5',
  grid: 'M3 3h18v18H3zM9 3v18m6-18v18M3 9h18M3 15h18',
  close: 'M5 5l14 14M19 5 5 19',
};
function icon(key) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  for (const [name, value] of Object.entries({
    width: 19,
    height: 19,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': 1.8,
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
    'aria-hidden': true,
  }))
    svg.setAttribute(name, value);
  const path = document.createElementNS(svg.namespaceURI, 'path');
  path.setAttribute('d', symbols[key]);
  svg.append(path);
  return svg;
}
document.querySelectorAll('[data-icon]').forEach((el) => el.prepend(icon(el.dataset.icon)));
const form = $('settings');
let result,
  selectedFile,
  previewURL,
  redraw,
  busy = false,
  recording = false;
let view = 'performance';
const state = (text, style = 'ok') => {
  $('status').textContent = text;
  $('status').className = style;
};
function message(text = '', error = false) {
  $('message').hidden = !text;
  $('message').textContent = text;
  $('message').className = error ? 'error' : '';
}
function toggleField(id, active) {
  $(id).disabled = !active;
  $(id).parentElement.hidden = !active;
}
function updateFields() {
  const type = $('noise').value;
  toggleField('frequency', type === 'Sinusoidal');
  toggleField('hum', type === 'Electrical Hum');
  toggleField('mu', $('mode').value === 'Manual');
  $('seed').disabled = ['Sinusoidal', 'Electrical Hum'].includes(type);
  $('db').value = $('snr').value + ' dB';
  $('snr').style.setProperty('--pct', (+$('snr').value + 10) * 2 + '%');
}
function changed() {
  updateFields();
  if (result) message('Settings changed. Run the experiment to update the displayed results.');
}
form.oninput = changed;
$('upload').onclick = () => $('uploadFile').click();
$('uploadFile').onchange = (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (file) chooseFile(file);
};
function chooseFile(file) {
  if (file.size > 20 * 1024 ** 2) return message('Choose a file up to 20 MiB.', true);
  if (previewURL) URL.revokeObjectURL(previewURL);
  selectedFile = file;
  previewURL = URL.createObjectURL(file);
  $('source').options.length = 1;
  $('source').add(new Option(file.name, 'custom', false, true));
  $('source').onchange();
}
$('source').onchange = () => {
  $('preview').pause();
  $('preview').hidden = $('source').value === 'demo';
  if (!$('preview').hidden) $('preview').src = previewURL;
  changed();
};
$('preview').onplay = () => pauseAll();
$('resetSettings').onclick = () => {
  form.reset();
  $('source').value = 'demo';
  $('source').onchange();
  $('advanced').open = false;
};
function lock(value) {
  $('controls').disabled = value;
  $('history').disabled = value;
}
$('record').onclick = async () => {
  if (busy || recording) return;
  recording = true;
  pauseAll();
  $('preview').pause();
  const button = $('record');
  const others = [...form.querySelectorAll('button, input, select')].filter(
    (el) => el !== button && !el.disabled,
  );
  others.push($('history'));
  others.forEach((el) => (el.disabled = true));
  button.disabled = true;
  button.classList.add('recording');
  const start = button.onclick;
  button.textContent = 'Requesting microphone…';
  try {
    const blob = await capture(
      (stop) => {
        button.disabled = false;
        button.onclick = stop;
        button.textContent = 'Stop recording · 0 s';
        button.focus();
      },
      (seconds) => (button.textContent = 'Stop recording · ' + seconds + ' s'),
    );
    button.disabled = true;
    button.textContent = 'Preparing audio…';
    chooseFile(await toWave(blob));
  } catch (e) {
    message(
      e.name === 'NotAllowedError'
        ? 'Microphone access was denied. Enable it or upload a file.'
        : e.message,
      true,
    );
  } finally {
    others.forEach((el) => (el.disabled = false));
    button.disabled = false;
    button.classList.remove('recording');
    button.onclick = start;
    button.replaceChildren(icon('record'), 'Record');
    recording = false;
  }
};

const players = new Map();
let position = 0,
  animation;
function cursor(t) {
  position = t;
  $('tracks').style.setProperty('--progress', 100 * t + '%');
  $('tracks').style.setProperty('--visible', t > 0 ? '1' : '0');
}
function pauseAll() {
  cancelAnimationFrame(animation);
  for (const { player, button, key } of players.values()) {
    player.pause();
    button.classList.remove('playing');
    button.replaceChildren(icon('play'));
    button.setAttribute('aria-label', 'Play ' + names[key]);
  }
}
function loadPlayers() {
  pauseAll();
  cursor(0);
  for (const { player } of players.values()) URL.revokeObjectURL(player.src);
  players.clear();
  $('tracks').replaceChildren();
  for (const key of tracks) {
    const bytes = Uint8Array.from(atob(result.audio[key]), (c) => c.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], { type: 'audio/wav' }));
    const player = new Audio(url);
    const row = document.createElement('div');
    row.className = 'track';
    const button = document.createElement('button');
    button.setAttribute('aria-label', 'Play ' + names[key]);
    button.append(icon('play'));
    const name = document.createElement('span'),
      sub = document.createElement('small');
    sub.textContent = key === 'clean' ? '(source)' : key === 'noisy' ? '(input)' : '(output)';
    name.append(names[key], sub);
    const lane = document.createElement('div');
    lane.className = 'lane';
    const canvas = document.createElement('canvas');
    canvas.id = 'wave-' + key;
    canvas.setAttribute('aria-label', names[key] + ' waveform');
    lane.append(canvas);
    const link = document.createElement('a');
    link.download = key + '.wav';
    link.href = url;
    link.title = 'Download ' + names[key] + ' WAV';
    link.setAttribute('aria-label', link.title);
    link.append(icon('download'));
    row.append(button, name, lane, link);
    $('tracks').append(row);
    players.set(key, { key, button, player });
    const tick = () => {
      if (player.paused) return;
      cursor(player.currentTime / result.duration_seconds);
      animation = requestAnimationFrame(tick);
    };
    player.onended = () => {
      pauseAll();
      cursor(0);
    };
    button.onclick = async () => {
      const wasPlaying = !player.paused;
      pauseAll();
      $('preview').pause();
      if (wasPlaying) return;
      player.currentTime = position * result.duration_seconds;
      button.replaceChildren(icon('pause'));
      button.classList.add('playing');
      button.setAttribute('aria-label', 'Pause ' + names[key]);
      try {
        await player.play();
        tick();
      } catch (e) {
        if (e.name !== 'AbortError') {
          pauseAll();
          message('Playback failed. Try the WAV download.', true);
        }
      }
    };
    lane.onclick = (e) => {
      const rect = lane.getBoundingClientRect();
      cursor(Math.min(0.9999, Math.max(0, (e.clientX - rect.left) / rect.width)));
      for (const item of players.values())
        if (!item.player.paused) item.player.currentTime = position * result.duration_seconds;
    };
  }
}
function rows(metrics) {
  return tracks.slice(1).map((key) => {
    const prefix = key === 'noisy' ? 'input' : key;
    return [
      key === 'noisy' ? 'Noisy input' : names[key],
      key === 'noisy' ? metrics.input_snr_db : metrics[key + '_output_snr_db'],
      key === 'noisy' ? null : metrics[key + '_noise_reduction_db'],
      metrics[prefix + '_mse'],
      metrics[prefix + '_rmse'],
    ];
  });
}
const headings = [...document.querySelectorAll('th')].map((x) => x.textContent);
function renderMetrics() {
  $('metrics').replaceChildren();
  rows(result.metrics).forEach((row, i) => {
    const tr = $('metrics').insertRow();
    row.forEach((v, j) => {
      const cell = tr.insertCell();
      cell.dataset.label = headings[j];
      if (j === 0) {
        const dot = document.createElement('i');
        dot.className = 'dot';
        dot.style.setProperty('--tone', tones[tracks[i + 1]]);
        cell.append(dot, v);
      } else if (v === null) cell.textContent = '—';
      else {
        cell.title = String(v);
        cell.textContent =
          j >= 3
            ? v < 1e-6
              ? v.toExponential(3)
              : v.toFixed(6)
            : (j === 2 && v > 0 ? '+' : '') + (Math.abs(v) < 0.005 ? 0 : v).toFixed(2);
        if (j === 2) cell.className = v >= 0 ? 'positive' : 'negative';
      }
    });
  });
}
function showView(next) {
  view = next;
  document.querySelectorAll('[data-view]').forEach((b) => {
    b.classList.toggle('active', b.dataset.view === view);
    b.setAttribute('aria-pressed', b.dataset.view === view);
  });
  if (result) redraw = configurePlot(result, view);
}
document.querySelectorAll('[data-view]').forEach((b) => (b.onclick = () => showView(b.dataset.view)));
new ResizeObserver(() => {
  if (result) {
    drawWaves(result);
    redraw?.();
  }
}).observe($('tracks'));
function render() {
  const p = result.parameters;
  $('actual').textContent =
    'Last run · LMS μ = ' + p.lms_mu.toPrecision(5) + ' · NLMS ε = ' + p.epsilon.toPrecision(4);
  $('info').textContent = result.duration_seconds.toFixed(2) + ' s  ·  16 kHz  ·  Mono';
  loadPlayers();
  renderMetrics();
  showView(view);
  drawWaves(result);
  $('export').disabled = false;
}
async function run(demo = false) {
  if (busy || recording) return;
  const data = new FormData(form);
  const custom = $('source').value === 'custom';
  if ($('mode').value === 'Auto') data.set('lms_mu', '0');
  if (!data.get('epsilon')) data.delete('epsilon');
  lock(true);
  busy = true;
  message();
  pauseAll();
  $('preview').pause();
  $('run').textContent = 'Processing…';
  state('Processing', '');
  let connected = false;
  try {
    if (!demo) {
      if (custom) data.set('file', selectedFile);
      else {
        const clip = await fetch('/static/demo.wav');
        if (!clip.ok) throw new Error('Bundled demo unavailable. Upload a clip instead.');
        data.set('file', await clip.blob(), 'demo.wav');
      }
    }
    const response = await fetch(
      demo ? '/api/demo' : '/api/process/compare',
      demo ? {} : { method: 'POST', body: data },
    );
    connected = true;
    if (!response.ok) {
      const { detail } = await response.json().catch(() => ({}));
      throw new Error(
        Array.isArray(detail)
          ? detail.map((e) => e.loc.at(-1) + ' — ' + e.msg).join(' · ')
          : detail || 'Processing failed. Check the server and try again.',
      );
    }
    result = await response.json();
    render();
    if (!demo) {
      saveRun(custom);
      if (matchMedia('(max-width: 890px)').matches) $('results').scrollIntoView({ block: 'start' });
    }
  } catch (e) {
    message(
      (connected ? e.message : 'Cannot reach the processing server. Start FastAPI and try again.') +
        (result ? ' Previous results are still displayed.' : ''),
      true,
    );
    if (!result) $('info').textContent = 'No results yet';
  } finally {
    lock(false);
    busy = false;
    $('run').replaceChildren(icon('play'), 'Run experiment');
    if (connected) state('Engine online');
    else state('Engine offline', 'error');
  }
}
form.onsubmit = (e) => {
  e.preventDefault();
  run();
};
const historyKey = 'anc-studio-v2';
function getRuns() {
  try {
    return JSON.parse(localStorage.getItem(historyKey) || '[]');
  } catch {
    return [];
  }
}
function saveRun(custom) {
  const entry = { custom, time: Date.now(), parameters: result.parameters, metrics: result.metrics };
  try {
    localStorage.setItem(historyKey, JSON.stringify([entry, ...getRuns()].slice(0, 30)));
  } catch {
    message('Run complete. History storage is unavailable in this browser.');
  }
}
function restore({ custom, parameters: p }) {
  $('resetSettings').click();
  for (const [key, value] of Object.entries(p)) {
    if (['frequency', 'lms_mu', 'epsilon'].includes(key)) continue;
    const field = form.elements.namedItem(key);
    if (field) field.value = value;
  }
  if (p.noise_type === 'Electrical Hum') $('hum').value = p.frequency;
  if (p.noise_type === 'Sinusoidal') $('frequency').value = p.frequency;
  if (!p.lms_auto) {
    $('mode').value = 'Manual';
    $('mu').value = p.lms_mu;
  }
  if (!p.epsilon_auto) form.elements.epsilon.value = p.epsilon;
  changed();
  $('log').close();
  if (custom) message('Settings restored. Upload the original recording again before running.');
}
function historyList() {
  const runs = getRuns();
  $('runs').replaceChildren();
  $('clear').hidden = !runs.length;
  $('clear').textContent = 'Clear history';
  if (!runs.length) $('runs').textContent = 'No manual runs yet. Run an experiment to save its scores.';
  for (const run of runs) {
    const { parameters: p, metrics: m } = run;
    const item = document.createElement('div'),
      title = document.createElement('div');
    item.className = 'entry';
    const meta = document.createElement('small');
    meta.textContent =
      new Date(run.time).toLocaleString() +
      ' · ' +
      (run.custom ? 'Custom' : 'Demo') +
      ' · Seed ' +
      p.seed;
    const scores = document.createElement('small');
    scores.textContent =
      'Output SNR · LMS ' +
      m.lms_output_snr_db.toFixed(2) +
      ' dB · NLMS ' +
      m.nlms_output_snr_db.toFixed(2) +
      ' dB';
    title.append(p.noise_type + ' · ' + p.target_snr_db + ' dB · ' + p.num_taps + ' taps', meta, scores);
    const button = document.createElement('button');
    button.textContent = 'Restore';
    button.onclick = () => restore(run);
    item.append(title, button);
    $('runs').append(item);
  }
}
$('clear').onclick = () => {
  if ($('clear').textContent === 'Clear history') {
    $('clear').textContent = 'Confirm clear history';
    return;
  }
  localStorage.removeItem(historyKey);
  historyList();
};
$('history').onclick = () => {
  historyList();
  $('log').showModal();
};
$('lab').onclick = () => $('settings').scrollIntoView({ block: 'nearest' });
$('guide').onclick = () => $('help').showModal();
$('export').onclick = () => $('save').showModal();
document
  .querySelectorAll('[data-close]')
  .forEach((b) => (b.onclick = () => b.closest('dialog').close()));
function download(data, ext, type) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([data], { type }));
  link.download = 'anc-results.' + ext;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  $('save').close();
}
$('csv').onclick = () => {
  const params = result.parameters;
  const lines = [
    [...headings, ...Object.keys(params)],
    ...rows(result.metrics).map((row) => [...row, ...Object.values(params)]),
  ];
  download(lines.map((line) => line.join(',')).join('\r\n'), 'csv', 'text/csv');
};
$('json').onclick = () => {
  const { audio, ...report } = result;
  download(JSON.stringify(report), 'json', 'application/json');
};
updateFields();
run(true);
