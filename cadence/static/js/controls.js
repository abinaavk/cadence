const $ = id => document.getElementById(id);

// Keep the action visible and prevent duplicate taps while a save is running.
export async function withButton(button, fn, onError) {
  if (button?.disabled) return;
  const content = button ? [...button.childNodes] : [];
  const minWidth = button?.style.minWidth;
  if (button) button.style.minWidth = button.getBoundingClientRect().width+'px';
  if (button) { button.disabled = true; button.setAttribute('aria-busy','true'); button.textContent = 'Working…'; }
  try { return await fn(); }
  catch (err) { onError(err); }
  finally { if (button) { button.disabled = false; button.removeAttribute('aria-busy'); button.replaceChildren(...content); button.style.minWidth = minWidth; } }
}

export function startSettings() {
  const tabs = [...document.querySelectorAll('.settings-tabs [role=tab]')];
  function select(tab, focus = false) {
    for (const item of tabs) {
      const active = item === tab;
      item.setAttribute('aria-selected',String(active)); item.tabIndex = active ? 0 : -1;
      $(item.getAttribute('aria-controls')).hidden = !active;
    }
    history.replaceState(null,'','#'+tab.id.replace('tab-',''));
    if (focus) tab.focus({preventScroll:true});
  }
  for (const [i, tab] of tabs.entries()) {
    tab.addEventListener('click',()=>select(tab));
    tab.addEventListener('keydown',e=>{
      const n = {ArrowRight:(i+1)%tabs.length,ArrowLeft:(i+tabs.length-1)%tabs.length,Home:0,End:tabs.length-1}[e.key];
      if (n !== undefined) { e.preventDefault(); select(tabs[n],true); }
    });
  }
  if (tabs.length) select(tabs.find(tab=>tab.id==='tab-'+location.hash.slice(1)) || tabs[0]);
}
