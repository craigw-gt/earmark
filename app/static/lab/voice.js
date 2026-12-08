// Lab prototype: hands-free voice notes. Throwaway code, kept apart from the
// main app. Uses the browser's Web Speech API for listening and speaking.
(() => {
  const $ = (id) => document.getElementById(id);
  const data = JSON.parse($('data').textContent);
  const audio = $('audio'), playBtn = $('play'), seek = $('seek'), cur = $('cur'), micBtn = $('micBtn');
  const stateEl = $('labState'), hearingEl = $('labHearing'), logEl = $('labLog');

  const AUTO_OFF = 5 * 60 * 1000;  // mic turns itself off after 5 minutes paused
  const GIVE_UP = 8000;            // no note started this long after the prompt: resume
  const WAKE = {
    // pause: how long "Earmark" must be followed by silence. alone: nothing else may be said with it.
    strict: { words: ['earmark'], pause: 900, alone: true },
    normal: { words: ['earmark', 'ear mark'], pause: 600, alone: false },
    loose: { words: ['earmark', 'ear mark', 'earmarks', 'earmarked', 'air mark', 'airmark', 'here mark', 'ear marked', 'yeah mark'], pause: 400, alone: false },
  };

  // ---------- settings (kept in this browser) ----------
  const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
  const save = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} };
  const cfg = Object.assign({ silence: 2, strict: 'normal', interim: false }, load('lab.voice.cfg', {}));
  $('labSilence').value = cfg.silence; $('labSilenceOut').textContent = Number(cfg.silence).toFixed(1);
  $('labStrict').value = cfg.strict; $('labInterim').checked = cfg.interim;
  $('labSilence').oninput = (e) => { cfg.silence = Number(e.target.value); $('labSilenceOut').textContent = cfg.silence.toFixed(1); save('lab.voice.cfg', cfg); };
  $('labStrict').onchange = (e) => { cfg.strict = e.target.value; save('lab.voice.cfg', cfg); log('setting', `Wake word strictness: ${cfg.strict}`); };
  $('labInterim').onchange = (e) => { cfg.interim = e.target.checked; save('lab.voice.cfg', cfg); };

  // ---------- log ----------
  const clock = () => new Date().toLocaleTimeString('en-GB');
  function log(kind, text) {
    const li = document.createElement('li');
    li.dataset.kind = kind;
    li.innerHTML = '<span class="t"></span> <span class="k"></span> <span class="x"></span>';
    li.querySelector('.t').textContent = clock();
    li.querySelector('.k').textContent = kind;
    li.querySelector('.x').textContent = text;
    logEl.prepend(li);
    while (logEl.children.length > 300) logEl.lastChild.remove();
  }
  $('labClearLog').onclick = () => { logEl.innerHTML = ''; };

  // ---------- player and read-along ----------
  const fmt = (t) => { t = Math.max(0, Math.floor(t || 0)); return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`; };
  const spans = [];
  data.segments.forEach((seg) => {
    const el = seg.p < 0 ? document.querySelector('.transcript .intro .s') : document.querySelector(`.s[data-p="${seg.p}"][data-s="${seg.s}"]`);
    if (el) spans.push({ el, start: seg.start, end: seg.end, text: el.textContent });
  });
  let nowIdx = -1;
  function indexAt(t) {
    let i = -1;
    for (let n = 0; n < spans.length && spans[n].start <= t + 0.05; n++) i = n;
    return i;
  }
  function highlight() {
    const i = indexAt(audio.currentTime);
    if (i === nowIdx) return;
    spans[nowIdx]?.el.classList.remove('now');
    nowIdx = i;
    const s = spans[i];
    if (!s) return;
    s.el.classList.add('now');
    const r = s.el.getBoundingClientRect();
    if (!audio.paused && (r.top < 80 || r.bottom > innerHeight - 220)) s.el.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }
  spans.forEach((s) => s.el.addEventListener('click', () => { audio.currentTime = s.start; highlight(); }));
  audio.addEventListener('loadedmetadata', () => { $('total').textContent = fmt(audio.duration); });
  if (audio.readyState >= 1) $('total').textContent = fmt(audio.duration);
  audio.addEventListener('timeupdate', () => { cur.textContent = fmt(audio.currentTime); seek.value = audio.currentTime; highlight(); });
  seek.addEventListener('input', () => { audio.currentTime = Number(seek.value); });
  playBtn.onclick = () => (audio.paused ? audio.play() : audio.pause());
  $('back').onclick = () => { audio.currentTime = Math.max(0, audio.currentTime - 15); };
  $('fwd').onclick = () => { audio.currentTime = Math.min(audio.duration || 1e9, audio.currentTime + 30); };
  let pausedByUs = false, pausedSince = Date.now();
  audio.addEventListener('play', () => { playBtn.textContent = '❚❚'; playBtn.setAttribute('aria-label', 'Pause'); pausedSince = null; });
  audio.addEventListener('pause', () => {
    playBtn.textContent = '▶'; playBtn.setAttribute('aria-label', 'Play');
    if (!pausedByUs) pausedSince = Date.now();
  });

  // ---------- scratch notes ----------
  const notes = load('lab.voice.notes', []);
  function renderNotes() {
    const mine = notes.filter((n) => n.article === data.id).sort((a, b) => a.at - b.at);
    $('labNoteCount').textContent = mine.length;
    const ol = $('labNotes'); ol.innerHTML = '';
    mine.forEach((n) => {
      const li = document.createElement('li');
      li.innerHTML = '<button type="button" class="link at"></button> <span class="x"></span>';
      li.querySelector('.at').textContent = fmt(n.at);
      li.querySelector('.at').onclick = () => { audio.currentTime = n.at; };
      li.querySelector('.x').textContent = n.text;
      ol.append(li);
    });
  }
  renderNotes();
  $('labClearNotes').onclick = () => {
    if (!confirm('Clear the scratch notes for this article?')) return;
    for (let i = notes.length - 1; i >= 0; i--) if (notes[i].article === data.id) notes.splice(i, 1);
    save('lab.voice.notes', notes); renderNotes();
  };

  // ---------- text helpers ----------
  const norm = (t) => ` ${String(t).toLowerCase().replace(/[^a-z0-9' ]+/g, ' ').replace(/\s+/g, ' ').trim()} `;
  const words = (t) => norm(t).trim().split(' ').filter(Boolean);

  // Does this match the sentence being read (or its neighbours, as timings drift)?
  function matchesReading(text) {
    const w = words(text);
    if (w.length < 2 || nowIdx < 0) return false;
    const near = new Set(words([spans[nowIdx - 1], spans[nowIdx], spans[nowIdx + 1]].map((s) => s?.text || '').join(' ')));
    const hits = w.filter((x) => near.has(x)).length;
    return hits / w.length >= 0.6;
  }

  // Should this be ignored as the article itself, heard through the speaker?
  // Text with the wake word at the end only counts as the article if the
  // sentence being read contains the wake word too.
  function isEcho(text) {
    if (!matchesReading(text)) return false;
    if (wakeIn(text) === null) return true;
    const near = norm([spans[nowIdx - 1], spans[nowIdx], spans[nowIdx + 1]].map((s) => s?.text || '').join(' '));
    return WAKE[cfg.strict].words.some((ww) => near.includes(` ${ww} `));
  }

  // "Earmark" at the end of what was heard? Returns what came before it, or null.
  function wakeIn(text) {
    const rule = WAKE[cfg.strict];
    const t = norm(text);
    for (const ww of rule.words) {
      if (t.endsWith(` ${ww} `)) {
        const before = t.slice(0, t.length - ww.length - 2).trim();
        if (rule.alone && before) return null;
        return before;
      }
    }
    return null;
  }

  // ---------- listening ----------
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { $('labSupport').hidden = false; micBtn.disabled = true; log('error', 'Speech recognition is not supported in this browser'); return; }

  let micOn = false, state = 'off', rec = null, wakeTimer = null, silenceTimer = null, giveUpTimer = null;
  let note = { at: 0, sentence: '', finals: '', interim: '', wasPlaying: false };
  const LABELS = { off: 'Mic off', listening: 'Listening for "Earmark"', prompt: 'Asking for your note', dictating: 'Taking your note', saving: 'Saving' };
  function setState(s) {
    state = s;
    stateEl.dataset.state = s; stateEl.textContent = LABELS[s];
    micBtn.textContent = micOn ? 'Mic on' : 'Mic off';
    micBtn.setAttribute('aria-pressed', String(micOn));
    micBtn.classList.toggle('on', micOn);
  }

  function startRec() {
    if (rec) return;
    rec = new SR();
    rec.lang = 'en-GB'; rec.continuous = true; rec.interimResults = true;
    rec.onresult = onResult;
    rec.onerror = (e) => {
      if (e.error === 'no-speech' || e.error === 'aborted') return;
      log('error', `Recognition error: ${e.error}`);
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') micOff('the microphone was blocked');
    };
    rec.onend = () => {
      rec = null;
      if (micOn && (state === 'listening' || state === 'dictating')) setTimeout(() => { if (micOn && !rec && state !== 'prompt') startRec(); }, 250);
    };
    try { rec.start(); } catch (e) { rec = null; log('error', `Couldn't start listening: ${e.message}`); }
  }
  function stopRec() { if (rec) { const r = rec; rec = null; r.onend = null; try { r.abort(); } catch {} } }

  function onResult(e) {
    let interim = '';
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i], text = r[0].transcript.trim();
      if (!text) continue;
      if (r.isFinal) heardFinal(text, r[0].confidence);
      else interim += ' ' + text;
    }
    interim = interim.trim();
    hearingEl.textContent = interim || '…';
    if (interim) heardInterim(interim);
  }

  function heardInterim(text) {
    if (cfg.interim) log('partial', text);
    if (state === 'listening') {
      clearTimeout(wakeTimer);
      if (wakeIn(text) !== null && !isEcho(text)) {
        // "Earmark" is the last thing heard: wait for the pause after it
        wakeTimer = setTimeout(() => wake(text, 'followed by a pause'), WAKE[cfg.strict].pause);
      }
    } else if (state === 'dictating') {
      note.interim = text;
      armSilence();
    }
  }

  function heardFinal(text, conf) {
    log('heard', `"${text}"${conf ? ` (${Math.round(conf * 100)}% sure)` : ''}`);
    clearTimeout(wakeTimer);
    if (state === 'listening') {
      if (isEcho(text)) return log('ignored', 'Matches the sentence being read');
      const before = wakeIn(text);
      if (before === null) {
        if (/\b(ear ?mark)\b/.test(norm(text))) log('ignored', 'Heard "Earmark" but more speech followed it, or strict mode wants it alone');
        else log('ignored', 'No wake word');
        return;
      }
      wake(text, 'end of phrase');
    } else if (state === 'dictating') {
      note.finals = `${note.finals} ${text}`.trim();
      note.interim = '';
      armSilence();
    } else {
      log('ignored', `Heard while ${state}`);
    }
  }

  // ---------- wake word, prompt, dictation ----------
  function wake(text, why) {
    if (state !== 'listening') return;
    clearTimeout(wakeTimer);
    note = { at: audio.currentTime, sentence: spans[nowIdx]?.text || '', finals: '', interim: '', wasPlaying: !audio.paused };
    log('wake', `Wake word in "${text}" (${why}) at ${fmt(note.at)}. Pausing.`);
    pausedByUs = true; audio.pause();
    setState('prompt');
    stopRec();  // so we don't hear our own prompt
    speak("What's your note?", () => {
      if (!micOn) return;
      setState('dictating');
      log('system', 'Dictating. Stop talking to save, or say "cancel".');
      startRec();
      giveUpTimer = setTimeout(() => { if (state === 'dictating' && !note.finals && !note.interim) { log('decision', 'Nothing heard, carrying on'); finish(); } }, GIVE_UP);
    });
  }

  function armSilence() {
    clearTimeout(silenceTimer); clearTimeout(giveUpTimer);
    silenceTimer = setTimeout(endNote, cfg.silence * 1000);
  }

  function endNote() {
    if (state !== 'dictating') return;
    const text = `${note.finals} ${note.interim}`.trim();
    if (!text) return;
    setState('saving');
    const w = words(text);
    if (w[w.length - 1] === 'cancel') {
      log('decision', `Cancelled. Discarded "${text}"`);
      toast('Note discarded');
    } else {
      notes.push({ article: data.id, at: Math.round(note.at * 10) / 10, text, sentence: note.sentence, saved: Date.now() });
      save('lab.voice.notes', notes); renderNotes();
      log('decision', `Saved note at ${fmt(note.at)} after ${cfg.silence}s of silence: "${text}"`);
      toast('Note saved');
    }
    finish();
  }

  function finish() {
    clearTimeout(silenceTimer); clearTimeout(giveUpTimer);
    stopRec();
    hearingEl.textContent = '…';
    if (!micOn) return;
    setState('listening');
    if (note.wasPlaying) audio.play().then(() => log('system', 'Resumed playback')).catch(() => log('error', 'Couldn\'t resume playback, press play'));
    pausedByUs = false;
    if (!note.wasPlaying) pausedSince = Date.now();
    startRec();
  }

  function speak(text, then) {
    let done = false;
    const next = () => { if (!done) { done = true; then(); } };
    if (!('speechSynthesis' in window)) { toast(text); return setTimeout(next, 600); }
    const u = new SpeechSynthesisUtterance(text);
    u.lang = 'en-GB';
    const v = speechSynthesis.getVoices().find((x) => x.lang === 'en-GB');
    if (v) u.voice = v;
    u.onend = next; u.onerror = next;
    speechSynthesis.cancel(); speechSynthesis.speak(u);
    toast(text);
    setTimeout(next, 4000);  // some browsers never fire onend
  }

  // ---------- mic toggle, screen wake lock, auto-off ----------
  let lock = null;
  async function keepAwake() {
    if (!('wakeLock' in navigator)) return log('system', 'This browser can\'t keep the screen awake');
    try { lock = await navigator.wakeLock.request('screen'); log('system', 'Keeping the screen awake'); lock.onrelease = () => { lock = null; }; }
    catch (e) { log('error', `Couldn't keep the screen awake: ${e.message}`); }
  }
  document.addEventListener('visibilitychange', () => { if (micOn && document.visibilityState === 'visible' && !lock) keepAwake(); });

  function micOnNow() {
    micOn = true;
    if (audio.paused) pausedSince = Date.now();
    setState('listening');
    log('system', `Mic on. Strictness ${cfg.strict}, save after ${cfg.silence}s of silence.`);
    keepAwake();
    startRec();
  }
  function micOff(why) {
    micOn = false;
    clearTimeout(wakeTimer); clearTimeout(silenceTimer); clearTimeout(giveUpTimer);
    stopRec();
    if ('speechSynthesis' in window) speechSynthesis.cancel();
    if (lock) { lock.release().catch(() => {}); lock = null; }
    if (state === 'prompt' || state === 'dictating' || state === 'saving') { pausedByUs = false; pausedSince = Date.now(); }
    setState('off');
    hearingEl.textContent = '…';
    log('system', `Mic off${why ? ` (${why})` : ''}`);
  }
  micBtn.onclick = () => (micOn ? micOff('you turned it off') : micOnNow());

  setInterval(() => {
    if (micOn && state === 'listening' && audio.paused && pausedSince && Date.now() - pausedSince > AUTO_OFF) {
      micOff('paused for 5 minutes');
      toast('Mic turned off after 5 minutes paused');
    }
  }, 5000);

  setState('off');
  log('system', 'Ready. Turn the mic on, then press play.');
})();
