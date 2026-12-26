/** Satırı yalnız kendi listesinin içinde görünür yapar. `scrollIntoView` telefonda sayfanın kendisini de kaydırırdı. */
export function showIn(list: HTMLElement | null, row: Element | null | undefined, gap = 10) {
  if (!list || !row) return;
  const [a, b] = [row.getBoundingClientRect(), list.getBoundingClientRect()];
  if (a.top < b.top) list.scrollTop += a.top - b.top - gap;
  else if (a.bottom > b.bottom) list.scrollTop += a.bottom - b.bottom + gap;
  if (a.left < b.left) list.scrollLeft += a.left - b.left - gap;
  else if (a.right > b.right) list.scrollLeft += a.right - b.right + gap;
}
