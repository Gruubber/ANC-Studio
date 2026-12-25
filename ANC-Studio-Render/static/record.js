// Convert browser-specific recording containers (WebM, MP4, Ogg) to mono PCM WAV.
export async function toWave(blob) {
  const context = new AudioContext();
  try {
    const audio = await context.decodeAudioData(await blob.arrayBuffer());
    const n = Math.min(audio.length, 30 * audio.sampleRate);
    const bytes = new ArrayBuffer(44 + 2 * n),
      view = new DataView(bytes);
    const text = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
    const u32 = (at, v) => view.setUint32(at, v, true);
    const u16 = (at, v) => view.setUint16(at, v, true);
    text(0, 'RIFF');
    u32(4, 36 + 2 * n);
    text(8, 'WAVEfmt ');
    u32(16, 16);
    u16(20, 1);
    u16(22, 1);
    u32(24, audio.sampleRate);
    u32(28, 2 * audio.sampleRate);
    u16(32, 2);
    u16(34, 16);
    text(36, 'data');
    u32(40, 2 * n);
    const channels = Array.from({ length: audio.numberOfChannels }, (_, i) =>
      audio.getChannelData(i),
    );
    for (let i = 0; i < n; i++) {
      let value = 0;
      for (const channel of channels) value += channel[i] / channels.length;
      view.setInt16(44 + 2 * i, Math.round(Math.max(-1, Math.min(1, value)) * 32767), true);
    }
    return new File([bytes], 'Recording.wav', { type: 'audio/wav' });
  } finally {
    await context.close();
  }
}

export async function capture(onReady, onTime, ambient = false) {
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
    throw new Error('Recording requires localhost or HTTPS and a browser with microphone support.');
  // Ask the browser to preserve ambient sound for the noise reference.
  const audio = ambient
    ? { noiseSuppression: false, echoCancellation: false, autoGainControl: false }
    : true;
  const stream = await navigator.mediaDevices.getUserMedia({ audio });
  const release = () => stream.getTracks().forEach((track) => track.stop());
  let timer;
  try {
    const recorder = new MediaRecorder(stream),
      chunks = [];
    const stop = () => {
      if (recorder.state === 'recording') recorder.stop();
    };
    const done = new Promise((resolve, reject) => {
      recorder.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      recorder.onstop = () => resolve(new Blob(chunks, { type: recorder.mimeType }));
      recorder.onerror = () =>
        reject(new Error('Recording stopped unexpectedly. Try uploading a WAV file.'));
    });
    recorder.start();
    const start = performance.now();
    onReady(stop);
    timer = setInterval(() => {
      const seconds = Math.floor((performance.now() - start) / 1000);
      if (seconds >= 30) stop();
      else onTime(seconds);
    }, 250);
    return await done;
  } finally {
    clearInterval(timer);
    release();
  }
}
