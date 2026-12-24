export const tones = {
  clean: '#aab5c5',
  noisy: '#ff8575',
  lms: '#bd9dfa',
  nlms: '#5af3c8',
  actual: '#d5deeb',
};
export const names = { clean: 'Clean', noisy: 'Noisy', lms: 'LMS', nlms: 'NLMS', actual: 'True path' };
export const tracks = ['clean', 'noisy', 'lms', 'nlms'];
const $ = (id) => document.getElementById(id);

function surface(canvas) {
  const { width: w, height: h } = canvas.getBoundingClientRect();
  const scale = window.devicePixelRatio || 1;
  canvas.width = Math.round(w * scale);
  canvas.height = Math.round(h * scale);
  const ctx = canvas.getContext('2d');
  ctx.scale(scale, scale);
  return { ctx, w, h };
}

export function drawWaves(result) {
  const lanes = result.graphs.envelopes;
  const peak = Math.max(...tracks.map((k) => Math.max(...lanes[k].flat().map(Math.abs))));
  const steps = Math.min(6, Math.max(2, Math.floor($('wave-clean').clientWidth / 68)));
  for (const key of tracks) {
    const { ctx, w, h } = surface($('wave-' + key));
    ctx.strokeStyle = '#424d59';
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    for (let i = 0; i <= steps; i++) {
      const x = 0.5 + Math.round((i * (w - 1)) / steps);
      ctx.moveTo(x, 0);
      ctx.lineTo(x, h);
    }
    ctx.stroke();
    const data = lanes[key];
    const scale = (h * 0.43) / peak;
    ctx.fillStyle = tones[key];
    ctx.globalAlpha = 0.55;
    ctx.fillRect(0, h / 2, w, 1);
    ctx.globalAlpha = 1;
    // Retain local extrema even if many buckets map to one display pixel.
    for (let i = 0; i < data.length; i++) {
      const [lo, hi] = data[i];
      ctx.fillRect(
        (i * w) / data.length,
        h / 2 - hi * scale,
        Math.max(1, w / data.length),
        Math.max(1, (hi - lo) * scale),
      );
    }
  }
  $('axis').replaceChildren();
  for (let i = 0; i <= steps; i++) {
    const tick = document.createElement('span');
    tick.style.left = (100 * i) / steps + '%';
    tick.textContent =
      ((i * result.duration_seconds) / steps).toFixed(result.duration_seconds < 1 ? 2 : 1) + ' s';
    $('axis').append(tick);
  }
}

function heatmap(ctx, image, x, y, w, h) {
  const tmp = document.createElement('canvas');
  tmp.width = image.width;
  tmp.height = image.height;
  const context = tmp.getContext('2d');
  const pixels = context.createImageData(tmp.width, tmp.height);
  const values = atob(image.data);
  const colors = [
    [13, 17, 24],
    [44, 39, 85],
    [52, 98, 152],
    [68, 213, 178],
    [255, 244, 170],
  ];
  for (let i = 0; i < values.length; i++) {
    const v = (values.charCodeAt(i) * 4) / 255,
      k = Math.min(3, Math.floor(v));
    for (let j = 0; j < 3; j++)
      pixels.data[4 * i + j] = colors[k][j] + (v - k) * (colors[k + 1][j] - colors[k][j]);
    pixels.data[4 * i + 3] = 255;
  }
  context.putImageData(pixels, 0, 0);
  ctx.drawImage(tmp, x, y, w, h);
}

const captions = {
  convergence:
    'Residual MSE in dB over time (s) · trailing 256 samples, floor −120 dB. Lower is better.',
  spectrum: 'Welch power spectral density (dB/Hz) vs frequency (kHz) · 2,048-point FFT.',
  spectrogram:
    'Frequency (kHz) vs time (s) · 16 ms Hann window. Dark to yellow spans −100 to 0 dB relative to unit power.',
  coefficients:
    'Final coefficient vs tap index · the true path has eight taps. Missing coefficients are shown as zero.',
};

export function configurePlot(result, view) {
  $('performance').hidden = view !== 'performance';
  $('plots').hidden = view === 'performance';
  if (view === 'performance') return;
  $('legend').replaceChildren();
  $('caption').textContent = captions[view];
  const plot = $('plot');
  plot.setAttribute('aria-label', captions[view]);
  const heat = view === 'spectrogram',
    taps = view === 'coefficients';
  const keys = view === 'spectrum' || heat ? tracks : taps ? ['actual', 'lms', 'nlms'] : ['lms', 'nlms'];
  const enabled = new Set(keys);
  const select = document.createElement('select');
  if (heat) {
    select.setAttribute('aria-label', 'Spectrogram track');
    for (const k of keys) select.add(new Option(names[k], k));
    select.value = 'noisy';
    select.onchange = draw;
    $('legend').append(select);
  } else {
    for (const key of keys) {
      const label = document.createElement('label'),
        box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = true;
      box.style.accentColor = tones[key];
      label.style.color = tones[key];
      label.append(box, names[key]);
      box.onchange = () => {
        if (!box.checked && enabled.size === 1) box.checked = true;
        if (box.checked) enabled.add(key);
        else enabled.delete(key);
        draw();
      };
      $('legend').append(label);
    }
  }
  function draw() {
    const { ctx, w, h } = surface(plot);
    const left = 44,
      top = 12,
      width = w - left - 20,
      height = h - top - 29;
    const g = result.graphs;
    const series = {};
    for (const key of keys) {
      if (taps) series[key] = g[key + '_coefficients'];
      else if (view === 'convergence') series[key] = g[key + '_mse'];
      else if (!heat) series[key] = g.spectrum[key];
    }
    const values = Object.values(series).flat();
    const min = heat ? 0 : taps ? Math.min(...values, 0) : Math.floor(Math.min(...values) / 10) * 10;
    const max = heat
      ? 8
      : taps
        ? Math.max(...values, 0)
        : Math.max(min + 10, Math.ceil(Math.max(...values) / 10) * 10);
    const end = taps
      ? Math.max(8, result.parameters.num_taps) - 1
      : view === 'spectrum'
        ? 8
        : result.duration_seconds;
    const y = (v) => top + (height * (max - v)) / (max - min);
    const x = (v) => left + (width * v) / end;
    ctx.font = '11px monospace';
    ctx.fillStyle = '#b6c4d1';
    ctx.textAlign = 'right';
    for (let i = 0; i <= 4; i++) {
      const v = min + ((max - min) * i) / 4;
      ctx.fillText(v.toFixed(taps ? 2 : heat ? 0 : 1), left - 7, y(v) + 4);
      ctx.fillStyle = '#313d49';
      ctx.fillRect(left, y(v), width, 1);
      ctx.fillStyle = '#b6c4d1';
    }
    ctx.textAlign = 'center';
    const ticks = w < 430 ? 4 : 7;
    for (let i = 0; i <= ticks; i++) {
      const v = taps ? Math.round((end * i) / ticks) : (end * i) / ticks;
      ctx.fillText(v.toFixed(taps ? 0 : end < 1 ? 2 : 1), x(v), h - 7);
    }
    if (heat) return heatmap(ctx, g.spectrogram[select.value], left, top, width, height);
    for (const key of enabled) {
      const data = series[key];
      ctx.strokeStyle = ctx.fillStyle = tones[key];
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      const count = taps ? end + 1 : data.length;
      for (let i = 0; i < count; i++) {
        const px = left + (width * i) / (count - 1),
          py = y(data[i] ?? 0);
        ctx.lineTo(px, py);
        if (taps && count <= 64) ctx.fillRect(px - 2, py - 2, 4, 4);
      }
      ctx.stroke();
    }
  }
  draw();
  return draw;
}
