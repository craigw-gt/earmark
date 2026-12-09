// Library: drag cards by their grip to set your own order (kept on the server).
// Only the grip starts a drag, so swiping elsewhere on a card still scrolls.
// While dragging, the card follows your finger and the others glide aside to
// make room; on release it eases into its gap, and only then is the list
// reordered. Cards move with the CSS `translate` property, which adds to each
// card's own tilt rather than replacing it.
(() => {
  const list = document.querySelector('.list.sortable');
  if (!list) return;
  const cards = () => [...list.querySelectorAll('.item[data-id]')];
  const calm = matchMedia('(prefers-reduced-motion: reduce)');

  async function save() {
    try {
      const r = await fetch('/library/order', {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ ids: cards().map((c) => c.dataset.id) }),
      });
      if (!r.ok) throw new Error();
    } catch { toast("Couldn't save the new order. Check your connection."); }
  }

  let drag = null;
  let frame = 0;

  // Where the dragged card would land, and how far each other card moves aside
  function layout() {
    const { all, from, tops, heights, gap, dy } = drag;
    const centre = tops[from] + heights[from] / 2 + dy;
    let to = 0;
    all.forEach((c, j) => { if (j !== from && tops[j] + heights[j] / 2 < centre) to++; });
    const room = heights[from] + gap;
    all.forEach((c, j) => {
      if (j === from) return;
      const shift = from < j && j <= to ? -room : to <= j && j < from ? room : 0;
      c.style.translate = shift ? `0 ${shift}px` : '';
    });
    drag.to = to;
  }

  function follow() {
    if (!drag) return;
    // Near the top or bottom of the screen, scroll so the card can travel further
    const zone = 80, edge = drag.y < zone ? drag.y - zone : drag.y > innerHeight - zone ? drag.y - (innerHeight - zone) : 0;
    if (edge) scrollBy(0, Math.max(-14, Math.min(14, edge / 4)));
    drag.dy = drag.y - drag.startY + (scrollY - drag.startScroll);
    drag.card.style.translate = `0 ${drag.dy}px`;
    layout();
    frame = requestAnimationFrame(follow);
  }

  list.addEventListener('pointerdown', (e) => {
    const grip = e.target.closest('.grip');
    if (!grip || drag || (e.pointerType === 'mouse' && e.button !== 0)) return;
    e.preventDefault();
    const all = cards(), card = grip.closest('.item');
    drag = {
      all, card, from: all.indexOf(card), to: all.indexOf(card),
      tops: all.map((c) => c.offsetTop), heights: all.map((c) => c.offsetHeight),
      gap: parseFloat(getComputedStyle(list).rowGap) || 0,
      y: e.clientY, startY: e.clientY, startScroll: scrollY, dy: 0,
    };
    try { grip.setPointerCapture(e.pointerId); } catch {}
    list.classList.add('is-dragging');
    card.classList.add('dragging');
    frame = requestAnimationFrame(follow);
  });
  list.addEventListener('pointermove', (e) => { if (drag) drag.y = e.clientY; });

  function drop() {
    if (!drag) return;
    cancelAnimationFrame(frame);
    const d = drag;
    drag = null;
    const { all, card, from, to, tops, heights } = d;
    // The gap the other cards opened up
    const landing = to > from ? tops[to] + heights[to] - heights[from] : tops[to];
    card.classList.add('dropping');
    card.classList.remove('dragging'); // the lift settles as it lands
    card.style.translate = `0 ${landing - tops[from]}px`;
    const settle = () => {
      if (!card.classList.contains('dropping')) return;
      // Reorder for real, with every card back at rest and no animation
      list.classList.add('no-anim');
      all.forEach((c) => { c.style.translate = ''; });
      card.classList.remove('dropping', 'dragging');
      if (to !== from) list.insertBefore(card, to > from ? all[to].nextElementSibling : all[to]);
      void list.offsetHeight;
      list.classList.remove('no-anim', 'is-dragging');
      if (to !== from) save();
    };
    if (calm.matches) settle();
    else { card.addEventListener('transitionend', settle, { once: true }); setTimeout(settle, 400); }
  }
  list.addEventListener('pointerup', drop);
  list.addEventListener('pointercancel', drop);

  // The grip sits inside the card's link: never open the article from it
  list.addEventListener('click', (e) => { if (e.target.closest('.grip')) e.preventDefault(); });
  list.addEventListener('contextmenu', (e) => { if (e.target.closest('.grip')) e.preventDefault(); });

  // Keyboard: arrow keys move the focused card up or down
  list.addEventListener('keydown', (e) => {
    const grip = e.target.closest('.grip');
    if (!grip || drag || !['ArrowUp', 'ArrowDown'].includes(e.key)) return;
    e.preventDefault();
    const card = grip.closest('.item');
    const other = e.key === 'ArrowUp' ? card.previousElementSibling : card.nextElementSibling;
    if (!other?.matches('.item')) return;
    if (e.key === 'ArrowUp') list.insertBefore(card, other); else list.insertBefore(other, card);
    grip.focus();
    save();
  });
})();
