// Control-size probe (ticket 142 D3, from ticket 138): every control a user can
// see must lay out at least MIN_PX x MIN_PX CSS px. A full-width button once
// squeezed an input to 22px, twice; a CSS comment about it did not stop the
// second time, so every `step()` checks instead.
//
// "Visible" is what a person sees: rendered, not `visibility:hidden`, not fully
// transparent, not clipped to nothing, and not lying wholly outside the page.
// There is no allow-list of controls. A control wrapped or named by a <label> is
// measured by the larger of the two, because the label is what gets tapped.
// Layout size is used (offsetWidth/Height), so a transform mid-animation cannot
// fake a pass or a failure.
export const MIN_PX = 24;

export async function controlSizeProblems(page, label) {
  // A sheet that is still sliding in has settled once its animations finish.
  await page
    .evaluate(() => Promise.race([
      Promise.allSettled(document.getAnimations().map((a) => a.finished)),
      new Promise((r) => setTimeout(r, 600)),
    ]))
    .catch(() => {});
  const small = await page.evaluate((min) => {
    const nameOf = (el) => {
      const labelled = (el.getAttribute('aria-labelledby') ?? '')
        .split(/\s+/)
        .map((id) => document.getElementById(id)?.textContent?.trim())
        .filter(Boolean)
        .join(' ');
      const viaLabels = [...(el.labels ?? [])].map((l) => l.textContent.trim()).join(' ');
      const raw =
        el.getAttribute('aria-label') || labelled || viaLabels || el.innerText?.trim() ||
        el.getAttribute('placeholder') || el.getAttribute('title') || el.value || '';
      return raw.replace(/\s+/g, ' ').slice(0, 60) || `<${el.tagName.toLowerCase()}.${el.className || 'no-class'}>`;
    };
    const seen = (el) => {
      if (el.type === 'hidden') return false;
      if (!el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) return false;
      const s = getComputedStyle(el);
      if (/^rect\(\s*0(px)?[ ,]+0(px)?[ ,]+0(px)?[ ,]+0(px)?\s*\)$/.test(s.clip)) return false;
      if (/^inset\((50|100)%/.test(s.clipPath)) return false;
      const r = el.getBoundingClientRect();
      const doc = document.documentElement;
      if (r.width === 0 || r.height === 0) return false;
      return !(r.right <= 0 || r.bottom <= 0 || r.left >= doc.scrollWidth || r.top >= doc.scrollHeight);
    };
    // What a finger can hit: the control, or the label that wraps or names it (a tap on
    // a label activates its checkbox). The larger of the two, never a guess.
    const tapTarget = (el) =>
      [el, ...(el.labels ?? [])].map((t) => ({ w: t.offsetWidth, h: t.offsetHeight }))
        .reduce((a, b) => (b.w * b.h > a.w * a.h ? b : a));
    return [...document.querySelectorAll('input, textarea, select, button')]
      .filter(seen)
      .map((el) => ({
        kind: el.tagName.toLowerCase() + (el.type && el.tagName === 'INPUT' ? `[${el.type}]` : ''),
        name: nameOf(el),
        ...tapTarget(el),
      }))
      .filter((c) => c.w < min || c.h < min);
  }, MIN_PX);
  return small.map(
    (c) => `control-size: ${c.kind} "${c.name}" lays out ${c.w}x${c.h}px, under ${MIN_PX}x${MIN_PX} (step ${label}, ${page.url()})`,
  );
}
