// Shared helpers used on every page.
function toast(msg) {
  const el = document.getElementById('toast');
  if (!el) return;
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.remove('show'), 2600);
}

async function copyText(text, msg = 'Copied') {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    // Older browsers / non-secure contexts
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    ta.remove();
  }
  toast(msg);
}

async function postJSON(url, body) {
  const r = await fetch(url, {
    method: 'POST',
    headers: { 'content-type': 'application/json', accept: 'application/json' },
    body: body ? JSON.stringify(body) : null,
  });
  if (r.status === 401) { location.href = '/login?next=' + encodeURIComponent(location.pathname); return null; }
  if (!r.ok) throw new Error('Request failed');
  return r.json();
}

// Delete button on library and home cards: asks first, then removes the
// article and its audio, and folds the card away.
(() => {
  const del = async (btn) => {
    const card = btn.closest('.item');
    if (!card || !confirm(`Delete “${btn.dataset.title}” and its audio? This can't be undone.`)) return;
    try {
      const r = await fetch(`/a/${card.dataset.id}/delete`, { method: 'POST', headers: { accept: 'application/json' } });
      if (r.status === 401) { location.href = '/login?next=' + encodeURIComponent(location.pathname); return; }
      if (!r.ok) throw new Error();
    } catch { toast("Couldn't delete. Try again."); return; }
    const gone = () => { card.remove(); toast('Deleted'); };
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return gone();
    card.style.height = card.offsetHeight + 'px';
    card.offsetHeight; // start the fold from the card's real height
    card.classList.add('removing');
    card.addEventListener('transitionend', (e) => { if (e.propertyName === 'height') gone(); });
    setTimeout(() => card.isConnected && gone(), 600);
  };
  document.addEventListener('click', (e) => {
    const btn = e.target.closest('.item-del');
    if (!btn) return;
    e.preventDefault(); e.stopPropagation();
    del(btn);
  }, true);
  document.addEventListener('keydown', (e) => {
    const btn = e.target.closest?.('.item-del');
    if (!btn || (e.key !== 'Enter' && e.key !== ' ')) return;
    e.preventDefault(); e.stopPropagation();
    del(btn);
  }, true);
})();

// Rename button on library and home cards: a small sheet with the title to edit.
(() => {
  let sheet = null;
  const open = (btn) => {
    const card = btn.closest('.item');
    if (!card) return;
    const titleEl = card.querySelector('.item-title');
    const star = titleEl.querySelector('.star');
    const current = [...titleEl.childNodes].filter((n) => n !== star).map((n) => n.textContent).join('').trim();
    if (!sheet) {
      sheet = document.createElement('dialog');
      sheet.className = 'sheet rename-sheet';
      sheet.setAttribute('aria-labelledby', 'renameTitle');
      sheet.innerHTML = `<form method="dialog">
        <div class="sheet-head"><h2 id="renameTitle">Rename</h2><button type="button" class="link" data-cancel>Cancel</button></div>
        <label class="sr" for="renameText">Title</label>
        <textarea id="renameText" rows="2" maxlength="300" required></textarea>
        <button type="submit" class="btn primary wide">Save title</button>
      </form>`;
      document.body.append(sheet);
      sheet.querySelector('[data-cancel]').onclick = () => sheet.close();
      sheet.querySelector('textarea').addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sheet.querySelector('form').requestSubmit(); }
      });
    }
    const box = sheet.querySelector('textarea');
    box.value = current;
    sheet.querySelector('form').onsubmit = async (e) => {
      e.preventDefault();
      const title = box.value.replace(/\s+/g, ' ').trim();
      if (!title) { box.focus(); return; }
      if (title === current) { sheet.close(); return; }
      try {
        const r = await postJSON(`/a/${card.dataset.id}/title`, { title });
        if (!r) return;
        titleEl.replaceChildren(...(star ? [star, document.createTextNode(' ')] : []), document.createTextNode(r.title));
        card.querySelector('.item-del')?.setAttribute('data-title', r.title);
        card.querySelector('.item-del')?.setAttribute('aria-label', `Delete ${r.title}`);
        btn.setAttribute('aria-label', `Rename ${r.title}`);
        sheet.close();
        toast('Renamed');
      } catch { toast("Couldn't rename. Try again."); }
    };
    sheet.onclose = () => btn.focus();
    sheet.showModal();
    box.focus();
    box.select();
  };
  document.addEventListener('click', (e) => {
    const btn = e.target.closest('.item-edit');
    if (!btn) return;
    e.preventDefault(); e.stopPropagation();
    open(btn);
  }, true);
  document.addEventListener('keydown', (e) => {
    const btn = e.target.closest?.('.item-edit');
    if (!btn || (e.key !== 'Enter' && e.key !== ' ')) return;
    e.preventDefault(); e.stopPropagation();
    open(btn);
  }, true);
})();

// Refresh icon by "AI voice" on a card: makes the audio again with Speechify,
// replacing the old recording when it's done. Asks first, saying how much of
// the month's allowance it would use.
(() => {
  const ask = async (url, body) => {
    const r = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json', accept: 'application/json' }, body: JSON.stringify(body) });
    if (r.status === 401) { location.href = '/login?next=' + encodeURIComponent(location.pathname); return null; }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || "Couldn't start. Try again.");
    return data;
  };
  const go = async (btn) => {
    const card = btn.closest('.item');
    if (!card || btn.classList.contains('busy')) return;
    const url = `/a/${card.dataset.id}/revoice`;
    btn.classList.add('busy');
    try {
      const c = await ask(url, { check: true });
      if (!c) return;
      const n = (x) => x.toLocaleString('en-GB');
      if (!confirm(`Voice “${btn.dataset.title}” again with ${c.voice} (Speechify)? The new recording replaces this one when it's ready. It uses about ${n(c.chars)} of the ${n(c.left)} characters left this month.`)) return;
      if (await ask(url, {})) { toast('Voicing again'); setTimeout(() => location.reload(), 700); }
    } catch (err) { toast(err.message); }
    finally { btn.classList.remove('busy'); }
  };
  document.addEventListener('click', (e) => {
    const btn = e.target.closest('.item-revoice');
    if (!btn) return;
    e.preventDefault(); e.stopPropagation();
    go(btn);
  }, true);
  document.addEventListener('keydown', (e) => {
    const btn = e.target.closest?.('.item-revoice');
    if (!btn || (e.key !== 'Enter' && e.key !== ' ')) return;
    e.preventDefault(); e.stopPropagation();
    go(btn);
  }, true);
})();
