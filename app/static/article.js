// Article page: player, synced transcript, and the action buttons.
(() => {
  const SELF = document.currentScript?.src;
  const data = JSON.parse(document.getElementById('data').textContent);
  const audio = document.getElementById('audio');
  const seek = document.getElementById('seek');
  const playBtn = document.getElementById('play');
  const cur = document.getElementById('cur');
  const speedBtn = document.getElementById('speed');
  const follow = document.getElementById('follow');
  const SPEEDS = [0.8, 1, 1.15, 1.3, 1.5, 1.75, 2];
  const store = (k, v) => { try { v === undefined ? null : localStorage.setItem(k, v); return localStorage.getItem(k); } catch { return null; } };

  // ----- map each sentence on the page to its time in the audio -----
  const spans = [];
  data.segments.forEach((seg, i) => {
    const el = seg.p < 0
      ? document.querySelector('.transcript .intro .s')
      : document.querySelector(`.s[data-p="${seg.p}"][data-s="${seg.s}"]`);
    if (el) { el.dataset.start = seg.start; spans.push({ el, start: seg.start, end: seg.end }); }
  });

  const fmt = (t) => {
    t = Math.max(0, Math.floor(t || 0));
    const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), s = String(t % 60).padStart(2, '0');
    return h ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`;
  };

  // ----- playback -----
  // Your place is kept on the server, so another device carries on from it.
  // Share-link visitors aren't signed in, so their place stays in their browser.
  const FINISHED = 10; // seconds from the end that count as "listened to"
  const posKey = `pos:${data.id}`;
  const saved = data.public ? Number(store(posKey) || 0) : Number(data.position || 0);
  let resumed = false;
  const onMeta = () => {
    document.getElementById('total').textContent = fmt(audio.duration);
    if (!resumed && saved > 5 && saved < audio.duration - FINISHED) {
      audio.currentTime = saved;
      seek.value = saved; cur.textContent = fmt(saved);
      if (!data.public) toast(`Carrying on from ${fmt(saved)}`);
    }
    resumed = true;
  };
  // Metadata may already be loaded (cached) before this script runs
  if (audio.readyState >= 1) onMeta(); else audio.addEventListener('loadedmetadata', onMeta, { once: true });

  let speedIdx = SPEEDS.indexOf(Number(store('speed') || 1));
  if (speedIdx < 0) speedIdx = 1;
  const applySpeed = () => { audio.playbackRate = SPEEDS[speedIdx]; speedBtn.textContent = `${SPEEDS[speedIdx]}×`; };
  applySpeed();
  speedBtn.onclick = () => { speedIdx = (speedIdx + 1) % SPEEDS.length; store('speed', SPEEDS[speedIdx]); applySpeed(); };

  playBtn.onclick = () => (audio.paused ? audio.play() : audio.pause());
  document.getElementById('back').onclick = () => { audio.currentTime = Math.max(0, audio.currentTime - 15); };
  document.getElementById('fwd').onclick = () => { audio.currentTime = Math.min(audio.duration || 1e9, audio.currentTime + 30); };
  audio.addEventListener('play', () => { playBtn.textContent = '❚❚'; playBtn.setAttribute('aria-label', 'Pause'); });
  audio.addEventListener('pause', () => { playBtn.textContent = '▶'; playBtn.setAttribute('aria-label', 'Play'); });

  let dragging = false;
  seek.addEventListener('input', () => { dragging = true; cur.textContent = fmt(seek.value); });
  seek.addEventListener('change', () => { audio.currentTime = Number(seek.value); dragging = false; });

  // Saved every 10 seconds of listening, and on pause, jump, finish and close.
  // Nothing is saved until you've pressed play, so opening a page never moves your place.
  let played = false, lastSave = -1;
  audio.addEventListener('play', () => { played = true; });
  function savePosition(at = audio.currentTime, beacon = false) {
    if (!played || !resumed || !Number.isFinite(at)) return;
    if (Math.abs(at - lastSave) < 1) return;
    lastSave = at;
    if (data.public) { store(posKey, at >= audio.duration - FINISHED ? '0' : at.toFixed(1)); return; }
    const url = `/a/${data.id}/position`, body = JSON.stringify({ at });
    if (beacon && navigator.sendBeacon) navigator.sendBeacon(url, body);
    else fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body, keepalive: true }).catch(() => {});
  }

  // ----- highlight the sentence being read -----
  let active = null, lastUserScroll = 0;
  addEventListener('touchmove', () => { lastUserScroll = Date.now(); }, { passive: true });
  addEventListener('wheel', () => { lastUserScroll = Date.now(); }, { passive: true });

  function findSpan(t) {
    let lo = 0, hi = spans.length - 1, found = null;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (spans[mid].start <= t) { found = spans[mid]; lo = mid + 1; } else hi = mid - 1;
    }
    return found;
  }

  audio.addEventListener('timeupdate', () => {
    const t = audio.currentTime;
    if (!dragging) { seek.value = t; cur.textContent = fmt(t); }
    const s = findSpan(t);
    if (s && s !== active) {
      active?.el.classList.remove('now');
      s.el.classList.add('now');
      active = s;
      if (follow.checked && !audio.paused && Date.now() - lastUserScroll > 4000) {
        s.el.scrollIntoView({ block: 'center', behavior: 'smooth' });
      }
    }
    if (!audio.paused && Math.abs(t - lastSave) >= 10) savePosition();
  });
  audio.addEventListener('pause', () => savePosition());
  audio.addEventListener('seeked', () => { if (played) savePosition(); });
  audio.addEventListener('ended', () => { savePosition(audio.duration); playNext(); });

  // ----- autoplay: carry on with the next article in the list -----
  // The next page is swapped in here rather than opened, so it keeps playing
  // with the phone locked (a page load there wouldn't be allowed to start sound).
  let moving = false;
  async function playNext() {
    if (!data.autoplay || moving) return;
    moving = true;
    try {
      let ctx = '';
      try { ctx = sessionStorage.getItem('playlist') || ''; } catch {}
      const next = await (await fetch(`/a/${data.id}/next?${ctx}`, { headers: { accept: 'application/json' } })).json();
      if (!next.id) { toast("That's the end of this list"); return; }
      const doc = new DOMParser().parseFromString(await (await fetch(`/a/${next.id}`)).text(), 'text/html');
      const main = doc.querySelector('main');
      if (!main?.querySelector('#data') || !SELF) { location.href = `/a/${next.id}`; return; }
      document.querySelector('main').replaceWith(main);
      document.title = doc.title;
      history.pushState(null, '', `/a/${next.id}`);
      scrollTo(0, 0);
      window.earmarkAutoplay = true;
      const s = document.createElement('script');
      s.src = SELF;
      document.body.appendChild(s);
      toast(`Up next: ${next.title}`);
    } catch {
      moving = false;
    }
  }
  addEventListener('popstate', () => location.reload());

  // Arrived by autoplay: start straight away (from your saved place, if any)
  if (window.earmarkAutoplay) {
    window.earmarkAutoplay = false;
    const go = () => audio.play().catch(() => toast('Tap play to carry on'));
    if (audio.readyState >= 1) go(); else audio.addEventListener('loadedmetadata', go, { once: true });
  }
  // Closing the page or switching apps: a beacon still arrives after the page has gone
  addEventListener('pagehide', () => savePosition(undefined, true));
  document.addEventListener('visibilitychange', () => { if (document.hidden) savePosition(undefined, true); });

  // Tap a summary sentence to hear it in place
  document.querySelector('.summary')?.addEventListener('click', (e) => {
    const b = e.target.closest('.sum-s');
    const el = b && document.querySelector(`.transcript .s[data-p="${b.dataset.p}"][data-s="${b.dataset.s}"]`);
    if (!el?.dataset.start) return;
    audio.currentTime = Number(el.dataset.start);
    if (audio.paused) audio.play();
    el.scrollIntoView({ block: 'center', behavior: 'smooth' });
  });

  // Tap a sentence to jump to it
  document.getElementById('transcript').addEventListener('click', (e) => {
    const el = e.target.closest('.s');
    if (el?.dataset.start) { audio.currentTime = Number(el.dataset.start); if (audio.paused) audio.play(); }
  });

  // Lock screen / headphone controls
  if ('mediaSession' in navigator) {
    navigator.mediaSession.metadata = new MediaMetadata({
      title: data.title || 'Article', artist: data.site || '', album: document.title.split(' · ').pop(),
      artwork: [{ src: '/static/icons/icon-512.png', sizes: '512x512', type: 'image/png' }],
    });
    const ms = navigator.mediaSession;
    ms.setActionHandler('play', () => audio.play());
    ms.setActionHandler('pause', () => audio.pause());
    ms.setActionHandler('seekbackward', () => { audio.currentTime -= 15; });
    ms.setActionHandler('seekforward', () => { audio.currentTime += 30; });
    try { ms.setActionHandler('seekto', (d) => { audio.currentTime = d.seekTime; }); } catch {}
    try { ms.setActionHandler('nexttrack', data.autoplay ? () => { savePosition(); playNext(); } : null); } catch {}
  }

  // ----- actions -----
  // Your notes travel with the text, so Claude sees what you thought and where.
  const notesText = () => (data.notes || []).length
    ? '\n\n---\n\nMy notes while listening:\n\n' + data.notes.map((n) =>
        `[${fmt(n.at)}] ${n.text}${n.quote ? `\n  (at: "${n.quote}")` : ''}`).join('\n\n')
    : '';
  const articleText = () => {
    const head = [data.title, data.site ? `Source: ${data.site}` : null, `Link: ${data.url}`].filter(Boolean).join('\n');
    return `${head}\n\n${data.paragraphs.map((p) => p.join(' ')).join('\n\n')}${notesText()}`;
  };

  document.getElementById('copyBtn').onclick = () =>
    copyText(articleText(), (data.notes || []).length ? 'Article and notes copied' : 'Article text copied');

  // Hands the text to whichever Claude app is on *this* device. No account
  // or key from the server is involved, so a shared link never uses yours.
  document.getElementById('discussBtn').onclick = async () => {
    const text = `${data.prompt}\n\n---\n\n${articleText()}`;
    if (navigator.share) {
      try { await navigator.share({ title: data.title, text }); return; }
      catch (e) { if (e.name === 'AbortError') return; }
    }
    await copyText(text, 'Copied. Paste it into Claude.');
    window.open('https://claude.ai/new', '_blank', 'noopener');
  };


  if (data.public) return;

  // ----- timestamped notes -----
  const sheet = document.getElementById('noteSheet');
  const noteText = document.getElementById('noteText');
  const noteList = document.getElementById('noteList');
  const notesBox = document.getElementById('notes');
  let draft = null; // { at, wasPlaying, editId }

  const sentenceAt = (t) => {
    const s = findSpan(t + 0.05);
    return s && !s.el.closest('.intro') ? s : null;
  };

  function renderNotes() {
    data.notes.sort((a, b) => a.at - b.at || a.id - b.id);
    notesBox.hidden = data.notes.length === 0;
    document.getElementById('noteCount').textContent = data.notes.length;
    noteList.replaceChildren(...data.notes.map((n) => {
      const li = document.createElement('li');
      li.className = 'note'; li.id = `note-${n.id}`;
      li.innerHTML = `<button type="button" class="note-time"></button>
        <div class="note-body"><p class="note-text"></p><p class="note-quote"></p></div>
        <div class="note-tools"><button type="button" class="link edit">Edit</button><button type="button" class="link del">Delete</button></div>`;
      li.querySelector('.note-time').textContent = fmt(n.at);
      li.querySelector('.note-time').setAttribute('aria-label', `Play from ${fmt(n.at)}`);
      li.querySelector('.note-text').textContent = n.text;
      const q = li.querySelector('.note-quote');
      if (n.quote) q.textContent = `“${n.quote}”`; else q.remove();
      li.querySelector('.note-time').onclick = () => { audio.currentTime = n.at; audio.play(); };
      li.querySelector('.edit').onclick = () => openSheet({ at: n.at, editId: n.id, text: n.text });
      li.querySelector('.del').onclick = () => deleteNote(n);
      return li;
    }));
    // Pins in the transcript, after the sentence each note was made on
    document.querySelectorAll('.transcript .pin').forEach((p) => p.remove());
    data.notes.forEach((n) => {
      const s = sentenceAt(n.at);
      if (!s) return;
      const pin = document.createElement('button');
      pin.type = 'button'; pin.className = 'pin'; pin.textContent = '✎';
      pin.setAttribute('aria-label', `Your note: ${n.text}`);
      pin.onclick = () => {
        const li = document.getElementById(`note-${n.id}`);
        li.scrollIntoView({ block: 'center', behavior: 'smooth' });
        li.classList.remove('flash'); void li.offsetWidth; li.classList.add('flash');
      };
      s.el.after(pin);
    });
  }

  function openSheet({ at, editId = null, text = '' }) {
    draft = { at, editId, wasPlaying: !audio.paused };
    audio.pause();
    document.getElementById('noteAt').textContent = fmt(at);
    const s = sentenceAt(at);
    const quote = document.getElementById('noteQuote');
    quote.textContent = s ? `“${s.el.textContent}”` : '';
    quote.hidden = !s;
    document.getElementById('noteSave').textContent = editId ? 'Save' : 'Save and keep listening';
    noteText.value = text;
    sheet.showModal();
    noteText.focus();
  }

  function closeSheet(resume) {
    const d = draft;
    draft = null;
    if (sheet.open) sheet.close();
    if (resume && d?.wasPlaying) audio.play();
  }

  document.getElementById('noteBtn').onclick = () => openSheet({ at: audio.currentTime });
  document.getElementById('noteCancel').onclick = () => closeSheet(true);
  // Back button / Escape closes the sheet: treat it as cancel
  sheet.addEventListener('close', () => { if (draft) closeSheet(true); });

  document.getElementById('noteForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!draft) return;
    const text = noteText.value.trim();
    if (!text) return closeSheet(true); // nothing typed: same as cancel
    const saveBtn = document.getElementById('noteSave');
    saveBtn.disabled = true;
    try {
      if (draft.editId) {
        await postJSON(`/a/${data.id}/notes/${draft.editId}`, { text });
        data.notes.find((n) => n.id === draft.editId).text = text;
        toast('Note updated');
      } else {
        const note = await postJSON(`/a/${data.id}/notes`, { at: draft.at, text });
        if (!note) return;
        data.notes.push(note);
        toast(`Note saved at ${fmt(note.at)}`);
      }
      renderNotes();
      closeSheet(true);
    } catch {
      toast("Couldn't save. Check your connection and try again."); // text stays in the box
    } finally {
      saveBtn.disabled = false;
    }
  });

  async function deleteNote(n) {
    if (!confirm('Delete this note?')) return;
    try {
      await postJSON(`/a/${data.id}/notes/${n.id}/delete`);
      data.notes = data.notes.filter((x) => x.id !== n.id);
      renderNotes();
      toast('Note deleted');
    } catch { toast("Couldn't delete. Try again."); }
  }

  renderNotes();

  const favBtn = document.getElementById('favBtn');
  favBtn.onclick = async () => {
    const r = await postJSON(`/a/${data.id}/favourite`);
    if (!r) return;
    favBtn.classList.toggle('on', r.favourite);
    favBtn.setAttribute('aria-pressed', String(r.favourite));
    toast(r.favourite ? 'Added to favourites' : 'Removed from favourites');
  };

  // Keywords
  const chips = document.getElementById('chips');
  const kwForm = document.getElementById('kwForm');
  const kwInput = document.getElementById('kwInput');
  const currentKeywords = () => [...chips.querySelectorAll('.chip[data-k]')].map((c) => c.dataset.k);
  async function saveKeywords(list) {
    const r = await postJSON(`/a/${data.id}/keywords`, { keywords: list });
    if (!r) return;
    chips.querySelectorAll('.chip[data-k]').forEach((c) => c.remove());
    r.keywords.forEach((k) => {
      const c = document.createElement('span');
      c.className = 'chip'; c.dataset.k = k;
      c.innerHTML = `<a></a><button type="button">×</button>`;
      c.querySelector('a').textContent = k;
      c.querySelector('a').href = `/library?kw=${encodeURIComponent(k)}`;
      c.querySelector('button').setAttribute('aria-label', `Remove ${k}`);
      chips.insertBefore(c, kwForm);
    });
  }
  chips.addEventListener('click', (e) => {
    const btn = e.target.closest('button');
    if (!btn) return;
    const k = btn.parentElement.dataset.k;
    saveKeywords(currentKeywords().filter((x) => x !== k));
  });
  kwForm.addEventListener('submit', (e) => {
    e.preventDefault();
    const k = kwInput.value.trim().toLowerCase();
    if (!k) return;
    kwInput.value = '';
    saveKeywords([...currentKeywords(), k]);
  });

  // Sharing a single article
  const box = document.getElementById('sharebox');
  const shareUrl = document.getElementById('shareUrl');
  const shareBtn = document.getElementById('shareBtn');
  async function send(url) {
    if (navigator.share) {
      try { await navigator.share({ title: data.title, url }); return; } catch (e) { if (e.name === 'AbortError') return; }
    }
    copyText(url, 'Share link copied');
  }
  shareBtn.onclick = async () => {
    let url = shareUrl.value;
    if (!url) {
      const r = await postJSON(`/a/${data.id}/share`);
      if (!r) return;
      url = r.url; shareUrl.value = url; shareBtn.textContent = 'Shared link';
    }
    box.hidden = false;
    send(url);
  };
  document.getElementById('shareSend').onclick = () => send(shareUrl.value);
  document.getElementById('unshareBtn').onclick = async () => {
    await postJSON(`/a/${data.id}/unshare`);
    shareUrl.value = ''; box.hidden = true; shareBtn.textContent = 'Share';
    toast('Link turned off. Anyone who had it can no longer open it.');
  };
})();
