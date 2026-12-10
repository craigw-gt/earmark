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
