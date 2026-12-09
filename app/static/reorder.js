// Library: drag cards by their grip to set your own order (kept on the server).
// Only the grip starts a drag, so swiping elsewhere on a card still scrolls.
(() => {
  const list = document.querySelector('.list.sortable');
  if (!list) return;
  const cards = () => [...list.querySelectorAll('.item[data-id]')];

  async function save() {
    try {
      const r = await fetch('/library/order', {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ ids: cards().map((c) => c.dataset.id) }),
      });
      if (!r.ok) throw new Error();
    } catch { toast("Couldn't save the new order. Check your connection."); }
  }

  let drag = null; // { card, grip, y, moved }
  let scroller = 0;

  // Move the card past any neighbour whose middle the finger has crossed
  function place(y) {
    const { card } = drag;
    for (;;) {
      const prev = card.previousElementSibling, next = card.nextElementSibling;
      if (prev?.matches('.item') && y < prev.getBoundingClientRect().top + prev.offsetHeight / 2) { list.insertBefore(card, prev); drag.moved = true; continue; }
      if (next?.matches('.item') && y > next.getBoundingClientRect().top + next.offsetHeight / 2) { list.insertBefore(next, card); drag.moved = true; continue; }
      break;
    }
  }

  // Near the top or bottom of the screen, scroll so cards can travel further
  function edgeScroll() {
    if (!drag) return;
    const zone = 70, speed = 12;
    if (drag.y < zone) scrollBy(0, -speed);
    else if (drag.y > innerHeight - zone) scrollBy(0, speed);
    place(drag.y);
    scroller = requestAnimationFrame(edgeScroll);
  }

  list.addEventListener('pointerdown', (e) => {
    const grip = e.target.closest('.grip');
    if (!grip || (e.pointerType === 'mouse' && e.button !== 0)) return;
    e.preventDefault();
    const card = grip.closest('.item');
    drag = { card, grip, y: e.clientY, moved: false };
    grip.setPointerCapture(e.pointerId);
    card.classList.add('dragging');
    list.classList.add('is-dragging');
    scroller = requestAnimationFrame(edgeScroll);
  });
  list.addEventListener('pointermove', (e) => {
    if (!drag) return;
    drag.y = e.clientY;
    place(e.clientY);
  });
  const end = () => {
    if (!drag) return;
    cancelAnimationFrame(scroller);
    drag.card.classList.remove('dragging');
    list.classList.remove('is-dragging');
    if (drag.moved) save();
    drag = null;
  };
  list.addEventListener('pointerup', end);
  list.addEventListener('pointercancel', end);

  // The grip sits inside the card's link: never open the article from it
  list.addEventListener('click', (e) => { if (e.target.closest('.grip')) e.preventDefault(); });
  list.addEventListener('contextmenu', (e) => { if (e.target.closest('.grip')) e.preventDefault(); });

  // Keyboard: arrow keys move the focused card up or down
  list.addEventListener('keydown', (e) => {
    const grip = e.target.closest('.grip');
    if (!grip || !['ArrowUp', 'ArrowDown'].includes(e.key)) return;
    e.preventDefault();
    const card = grip.closest('.item');
    const other = e.key === 'ArrowUp' ? card.previousElementSibling : card.nextElementSibling;
    if (!other?.matches('.item')) return;
    if (e.key === 'ArrowUp') list.insertBefore(card, other); else list.insertBefore(other, card);
    grip.focus();
    save();
  });
})();
