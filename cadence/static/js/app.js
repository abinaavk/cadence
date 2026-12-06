const savedTheme = localStorage.getItem('cadence-theme');
if (savedTheme && savedTheme !== 'system') document.documentElement.dataset.theme = savedTheme;
import {startSettings,withButton} from './controls.js';
import {renderRoutines} from './routines.js';
import {api, all, bootstrap} from './api.js';
import {startExtras,swipeTask} from './extras.js';
import {startPwa,editReminders} from './pwa.js';
import {renderView, rangeFor, offsetDate, dateLabel} from './views.js';

const $ = (id) => document.getElementById(id);
const el = (tag, txt, cls) => {
  const node = document.createElement(tag);
  if (txt !== undefined) node.textContent = txt;
  if (cls) node.className = cls;
  return node;
};
function notice(txt) { $('notice').textContent = txt; }
async function busy(btn, fn, error) {
  const taskId = btn.closest('.task')?.dataset.id;
  const wasCheckbox = btn.matches('.task-title input');
  btn.disabled = true;
  try { await fn(); } catch (err) { if (error) error.textContent = err.message; else notice(err.message); }
  finally { btn.disabled = false; if (taskId && !btn.isConnected) document.querySelector('.task[data-id="' + CSS.escape(taskId) + '"] ' + (wasCheckbox ? '.task-title input' : '.task-more'))?.focus({preventScroll:true}); }
}
document.querySelectorAll('[data-close]').forEach(btn => btn.addEventListener('click', () => $(btn.dataset.close).close()));

// Every visible logout control uses the same guarded API and cache cleanup.
document.querySelectorAll('[data-logout]').forEach(btn => btn.addEventListener('click', e => busy(e.currentTarget, async () => {
  await api('/auth/logout', 'POST', {});
  location.assign('/login');
})));

if ($('login-form')) {
  $('show-password').addEventListener('change', e => { $('password').type = e.target.checked ? 'text' : 'password'; });
  $('login-form').addEventListener('submit', e => {
    e.preventDefault();
    $('login-error').textContent = '';
    busy(e.submitter, async () => {
      const data = Object.fromEntries(new FormData(e.target));
      await api('/auth/login', 'POST', data);
      location.assign('/today');
    }, $('login-error'));
  });
  bootstrap().catch(err => { $('login-error').textContent = err.message; });
}

if ($('tasks')) {
  const view = ['today','week','month','stats','settings','routines'].includes(location.pathname.slice(1)) ? location.pathname.slice(1) : 'today';
  $('planner').dataset.view=view;
  const form = $('task-form');
  const field = name => form.elements.namedItem(name);
  const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  // Estimate server time offline without letting the browser timezone change dates.
  if(navigator.onLine)localStorage.setItem('cadence-clock',JSON.stringify({server:$('planner').dataset.serverTime,client:Date.now()}));
  else {try{const clock=JSON.parse(localStorage.getItem('cadence-clock'));if(clock){const dt=new Date(Date.parse(clock.server)+Math.max(0,Date.now()-clock.client));$('date').value=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(dt);}}catch{}}
  const localToday = $('date').value;
  let selected, task, moving, deleting, cats = [], loading = 0, settings, selectedDay;
  $('view-title').textContent = view==='routines' ? 'Tasks' : view==='settings' ? 'Settings' : view[0].toUpperCase() + view.slice(1);
  $('stats-from').value = offsetDate(localToday, -29);
  $('today-overview').hidden = view !== 'today';
  $('week-strip').hidden = view !== 'today';
  document.querySelector('.workspace-grid').classList.toggle('single-column', view !== 'today');
  $('agenda-title').textContent = {today:'Your schedule',week:'Weekly planner',month:'Monthly overview',stats:'Your progress',routines:'Build your rhythm',settings:'Preferences'}[view];
  if (view === 'today') {
    // Keep auxiliary tools beside the agenda on desktop and after it on mobile.
    $('day-support').append($('countdown-section'), $('quick-section'), $('review-section'));
  }
  if (view === 'routines') document.querySelector('.agenda-column').append($('routine-section'));
  if (view === 'settings') { document.querySelector('.agenda-column').append($('appearance')); startSettings(); }
  document.querySelector('.agenda-heading').hidden = ['routines','settings'].includes(view);
  function weekStrip() {
    if (view !== 'today') return;
    const dt = $('date').value;
    const start = rangeFor('week', dt).from;
    const restoreFocus = $('week-strip').contains(document.activeElement);
    $('week-strip').replaceChildren(...Array.from({length:7}, (_,i) => {
      const date = offsetDate(start,i), d = new Date(date+'T12:00:00Z');
      const b = el('button'); b.type='button';
      b.setAttribute('aria-label',dateLabel(date)); b.setAttribute('aria-pressed',String(date===dt));
      if(date===localToday) b.classList.add('is-today');
      b.append(el('span',d.toLocaleDateString('en-IN',{weekday:'short',timeZone:'UTC'})),el('strong',String(d.getUTCDate())),el('small',date===localToday?'Today':'', 'day-indicator'));
      b.addEventListener('click',()=>{ $('date').value=date; $('date').dispatchEvent(new Event('change')); }); return b;
    }));
    if (restoreFocus) $('week-strip').querySelector('[aria-pressed=true]')?.focus({preventScroll:true});
  }

  document.querySelector('.planner-search').hidden = ['settings','routines','stats'].includes(view);
  $('filters').hidden = ['settings','routines'].includes(view);
  $('range-controls').hidden = !['week', 'month'].includes(view);
  $('stats-controls').hidden = view !== 'stats';
  if (view === 'stats') for (const id of ['date','search','filter-priority','filter-status']) $(id).closest('label').hidden = true;
  $('appearance').hidden = view !== 'settings';
  $('toggle-filters').hidden = ['settings','routines'].includes(view);
  $('toggle-filters').addEventListener('click', e => { const open = e.currentTarget.getAttribute('aria-expanded') !== 'true'; e.currentTarget.setAttribute('aria-expanded',String(open)); $('filters').classList.toggle('filters-open',open); });
  if (view === 'stats') { $('stats-controls').querySelector('.stats-fields').prepend($('filter-category').closest('label')); $('filters').hidden = true; }
  function dayMask() {
    return [...document.querySelectorAll('[data-day][aria-pressed="true"]')].reduce((n, b) => n | (1 << Number(b.dataset.day)), 0);
  }
  function setDays(mask) {
    document.querySelectorAll('[data-day]').forEach(b => b.setAttribute('aria-pressed', String(Boolean(mask & (1 << Number(b.dataset.day))))));
    repeatText();
  }
  function repeatText() {
    const mask = dayMask();
    const labels = days.filter((d, i) => mask & (1 << i));
    $('repeat-summary').textContent = labels.length ? 'Repeats on ' + labels.join(' and ') + ' only.' : 'Select one or more days.';
  }
  function repeatFields() {
    const kind = field('kind').value;
    $('weekday-field').hidden = !['weekdays', 'weekly'].includes(kind);
    $('interval-field').hidden = kind !== 'interval';
    $('month-field').hidden = kind !== 'monthly';
    field('step_days').required = kind === 'interval';
    field('month_day').required = kind === 'monthly';
  }
  document.querySelectorAll('[data-day]').forEach(b => b.addEventListener('click', () => {
    const pressed = b.getAttribute('aria-pressed') === 'true';
    if (field('kind').value === 'weekly') setDays(0);
    b.setAttribute('aria-pressed', String(!pressed));
    repeatText();
  }));
  field('kind').addEventListener('change', () => {
    const kind = field('kind').value;
    field('cadence').value = kind === 'none' ? 'once' : kind === 'weekly' ? 'week' : kind === 'monthly' ? 'month' : 'day';
    repeatFields();
  });
  function scopeFields() {
    const single = Boolean(selected) && field('scope').value === 'occurrence';
    $('series-fields').disabled = single;
    field('cat_id').disabled = single;
    $('new-category').hidden = single;
  }
  field('scope').addEventListener('change', () => { fill(field('scope').value === 'series' ? task : selected); scopeFields(); });
  function fill(row) {
    for (const key of ['title', 'notes', 'priority', 'due_time', 'est_min', 'cat_id']) field(key).value = row?.[key] ?? '';
    field('priority').value ||= 'normal';
    field('cadence').value = task?.cadence || 'once';
    field('missed_policy').value = task?.missed_policy || 'ask';
    const rule = task?.rule;
    for (const [key, def] of Object.entries({kind: 'none', anchor_date: $('date').value, end_date: '', step_days: 2, month_day: Number($('date').value.slice(-2))})) field(key).value = rule?.[key] ?? def;
    field('effective_date').value = rule?.effective_date > localToday ? rule.effective_date : localToday;
    field('effective_date').min = localToday;
    field('subtasks').value = (task?.subtasks || []).map(s => s.title).join('\n');
    setDays(rule?.weekdays || 0);
    repeatFields();
  }
  async function editor(row, series = false) {
    selected = series ? null : row;
    task = row ? (series && !navigator.onLine ? row : (await api('/tasks/' + (series ? row.id : row.tid))).data) : null;
    form.reset();
    $('editor-error').textContent = '';
    $('editor-title').textContent = series || row ? 'Edit task' : 'Add task';
    $('scope-label').hidden = !row || series;
    $('effective-label').hidden = !row;
    field('scope').value = series ? 'series' : 'occurrence';
    fill(series ? task : row);
    if (!row && view === 'routines') { field('kind').value = 'daily'; field('cadence').value = 'day'; repeatFields(); }
    $('task-extra').open = Boolean(row && (row.notes || row.est_min || row.cat_id));
    $('schedule-extra').open = series || Boolean(task && (task.rule?.end_date || task.subtasks?.length || task.missed_policy !== 'ask'));
    scopeFields();
    $('editor').showModal();
    field('title').focus();
  }
  $('add').addEventListener('click', e => busy(e.target, () => editor(null)));
  form.addEventListener('submit', e => {
    e.preventDefault();
    $('editor-error').textContent = '';
    busy(e.submitter, async () => {
      const data = {title: field('title').value, notes: field('notes').value, priority: field('priority').value, due_time: field('due_time').value || null, est_min: field('est_min').value ? Number(field('est_min').value) : null};
      const single = selected && field('scope').value === 'occurrence';
      if (!single) {
        const kind = field('kind').value;
        if (['weekdays', 'weekly'].includes(kind) && !dayMask()) throw new Error('Select at least one day of the week.');
        Object.assign(data, {cat_id: field('cat_id').value || null, cadence: field('cadence').value, missed_policy: field('missed_policy').value, subtasks: field('subtasks').value.split('\n').map(x => x.trim()).filter(Boolean), rule: {kind, anchor_date: field('anchor_date').value, end_date: field('end_date').value || null, weekdays: ['weekdays', 'weekly'].includes(kind) ? dayMask() : null, step_days: kind === 'interval' ? Number(field('step_days').value) : null, month_day: kind === 'monthly' ? Number(field('month_day').value) : null}});
      }
      if (selected || task) {
        data.base_ver = single ? selected.ver : task.ver;
        if (!single) data.effective_date = field('effective_date').value;
        await api((single ? '/occurrences/' + selected.id : '/tasks/' + task.id), 'PATCH', data);
      } else await api('/tasks', 'POST', data);
      $('editor').close();
      notice(navigator.onLine ? 'Task saved.' : 'Saved offline. Future repeats will appear after sync.');
      await load();
    }, $('editor-error'));
  });
  function button(label, fn, bar) {
    const btn = el('button', label);
    btn.type = 'button';
    btn.addEventListener('click', () => busy(btn, fn));
    bar.append(btn);
    return btn;
  }
  function card(row) {
    const box = el('article', undefined, 'task');
    box.dataset.id = row.id;
    box.dataset.status = row.status;
    box.dataset.priority = row.priority;
    if (view === 'week' && row.status === 'pending') {
      box.draggable = true;
      box.addEventListener('dragstart', e => e.dataTransfer.setData('text/plain', JSON.stringify({id: row.id, ver: row.ver})));
    }
    const label = el('label', undefined, 'task-title');
    const check = el('input');
    check.type = 'checkbox';
    check.checked = row.status === 'done';
    check.disabled = row.status === 'skipped';
    const title = el('span', row.title, row.status === 'done' ? 'done' : '');
    check.addEventListener('change', () => busy(check, async () => {
      try {
        await api('/occurrences/' + row.id + '/completion', check.checked ? 'PUT' : 'DELETE', {base_ver: row.ver});
        notice(check.checked ? 'Task completed. Uncheck to undo.' : 'Completion undone.');
        await load();
      } catch (err) { check.checked = row.status === 'done'; throw err; }
    }));
    label.append(check, title);
    box.append(label);
    const time = row.due_time ? new Date('2000-01-01T'+row.due_time).toLocaleTimeString('en-IN',{hour:'numeric',minute:'2-digit'}) : '';
    const meta = [time, row.est_min ? row.est_min + ' min' : '', row.status === 'skipped' ? 'Skipped' : ''].filter(Boolean);
    if (row.plan_date !== row.orig_date) meta.push('Moved from ' + row.orig_date + ' to ' + row.plan_date);
    if (row.plan_date < $('date').value) meta.push('Planned ' + row.plan_date);
    box.append(el('p', meta.join(' · '), 'task-meta'));
    const tags = el('div', undefined, 'tags');
    if (row.cat_name) tags.append(el('span', row.cat_name, 'badge'));
    if (row.priority !== 'normal') tags.append(el('span', row.priority === 'high' ? 'High priority' : 'Low priority', 'badge priority-' + row.priority));
    if (tags.childNodes.length) box.append(tags);
    const detail = el('details', undefined, 'task-detail');
    if (row.notes || row.subtasks.length) { detail.append(el('summary', row.subtasks.length ? 'Checklist · ' + row.subtasks.filter(s => s.done_at).length + '/' + row.subtasks.length + ' done' : 'Notes')); box.append(detail); }
    if (row.notes) detail.append(el('p', row.notes, 'task-notes'));
    for (const sub of row.subtasks) {
      const lab = el('label', undefined, 'inline');
      const cb = el('input'); cb.type = 'checkbox'; cb.checked = Boolean(sub.done_at); cb.disabled = row.status !== 'pending';
      cb.addEventListener('change', () => busy(cb, async () => {
        try { await api('/occurrence-subtasks/' + sub.id + '/completion', cb.checked ? 'PUT' : 'DELETE', {base_ver: sub.ver}); await load(); }
        catch (err) { cb.checked = Boolean(sub.done_at); throw err; }
      }));
      lab.append(cb, el('span', sub.title)); detail.append(lab);
    }
    if (row._pendingNew) { box.append(el('p','Saved offline · Schedule pending validation','task-meta')); check.disabled=true; return box; }
    const primary = el('div', undefined, 'task-primary-actions');
    primary.setAttribute('role','group');
    primary.setAttribute('aria-label','Actions for ' + row.title);
    const edit = button('Edit', () => editor(row), primary);
    edit.prepend(actionIcon('edit'));
    if (row.status === 'pending') {
      const move = button('Move', async () => {
        moving = row; $('move-form').reset(); $('move-error').textContent = '';
        $('move-form').elements.plan_date.value = row.plan_date;
        $('move-form').elements.due_time.value = row.due_time || '';
        $('move-dialog').showModal();
      }, primary);
      move.prepend(actionIcon('move'));
    }
    const more = el('button', '···', 'task-more'); more.type = 'button';
    more.setAttribute('aria-label','More actions for ' + row.title);
    more.setAttribute('aria-haspopup','dialog'); more.setAttribute('aria-controls','task-action-dialog');
    more.addEventListener('click', () => {
      const dlg = $('task-action-dialog'), list = $('task-action-list'); list.replaceChildren();
      $('task-action-title').textContent = row.title;
      $('task-action-meta').textContent = dateLabel(row.plan_date) + (row.due_time ? ' · ' + row.due_time : '') + (row.status === 'pending' ? '' : ' · ' + (row.status === 'done' ? 'Completed' : 'Skipped'));
      const action = (name, hint, icon, fn, danger = false) => {
        const btn = el('button', undefined, 'task-action-item' + (danger ? ' danger-action' : '')); btn.type = 'button';
        const text = el('span'); text.append(el('strong',name), el('small',hint));
        btn.append(actionIcon(icon), text); btn.setAttribute('aria-label',name);
        btn.addEventListener('click', () => { dlg.close(); busy(more,fn); }); list.append(btn);
      };
      if (row.status === 'pending' && row.overdue) action('Carry to today','Move this missed occurrence to today','move',async () => { await api('/occurrences/' + row.id + '/schedule', 'PUT', {base_ver: row.ver, plan_date: localToday, mode: 'carry'}); await load(); });
      action('Reminders','Choose when to be notified','bell',() => editReminders(row.tid));
      action('History','See changes and completions','history',async () => {
        const rows = await all('/occurrences/' + row.id + '/history');
        $('history-list').replaceChildren(...rows.map(x => el('li', x.kind.replaceAll('_', ' ') + ' · ' + new Date(x.at).toLocaleString('en-IN', {timeZone: 'Asia/Kolkata'}))));
        $('history-dialog').showModal();
      });
      if (row.status === 'pending') action('Skip','Skip only this occurrence','skip',async () => { await api('/occurrences/' + row.id + '/skip', 'PUT', {base_ver: row.ver}); await load(); });
      else if (row.status === 'skipped') action('Undo skip','Return this occurrence to your plan','undo',async () => { await api('/occurrences/' + row.id + '/skip', 'DELETE', {base_ver: row.ver}); await load(); });
      action('Remove','Choose this occurrence or future tasks','remove',async () => { deleting = row; $('delete-form').reset(); $('delete-error').textContent = ''; $('delete-name').textContent = row.title; $('delete-dialog').showModal(); },true);
      dlg.showModal();
    });
    primary.append(more); box.append(primary);
    if(view==='today')swipeTask(box,check); return box;
  }
  function actionIcon(name) {
    const paths = {edit:'M12 5H5v14h14v-7 M9 15l1-4L18 3l3 3-8 8-4 1z',move:'M8 2v4M16 2v4M3 10h18M4 4h16v16H4zM9 15h6m-2-2 2 2-2 2',bell:'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4',history:'M3 11a9 9 0 1 1 2 7M3 4v7h7M12 7v5l3 2',skip:'m5 5 10 7L5 19V5zM19 5v14',undo:'M4 10h10a6 6 0 0 1 0 12M4 10l5-5M4 10l5 5',remove:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7'};
    const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
    for (const [key,value] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':'1.6','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true',class:'icon'})) svg.setAttribute(key,value);
    const path = document.createElementNS('http://www.w3.org/2000/svg','path'); path.setAttribute('d',paths[name]); svg.append(path); return svg;
  }
  // Keep keyboard focus inside the sheet; closing restores the card trigger.
  $('task-action-dialog').addEventListener('keydown', e => {
    if (e.key !== 'Tab') return;
    const buttons = [...e.currentTarget.querySelectorAll('button:not(:disabled)')];
    const first = buttons[0], last = buttons.at(-1);
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });
  $('task-action-dialog').addEventListener('click', e => {
    const dlg = e.currentTarget, rect = dlg.getBoundingClientRect();
    if (e.target === dlg && (e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom)) dlg.close();
  });
  async function load() {
    const seq = ++loading;
    const dt = $('date').value;
    if (view === 'routines') { await renderRoutines(row => editor(row, true), () => editor(null)); }
    if (!dt || ['settings','routines'].includes(view)) { $('tasks').replaceChildren(); $('tasks').setAttribute('aria-busy', 'false'); return; }
    $('tasks').setAttribute('aria-busy', 'true');
    if (view === 'today') $('today-progress').setAttribute('aria-busy','true');
    $('date-heading').textContent = dateLabel(dt);
    weekStrip();
    try {
      const range = rangeFor(view, dt, $('stats-from').value, $('stats-to').value);
      await api('/occurrences/ensure', 'POST', range);
      const params = new URLSearchParams({q: $('search').value, category: $('filter-category').value, priority: $('filter-priority').value, status: $('filter-status').value});
      let path = '/views/' + view;
      if (view === 'today') params.set('date', dt);
      if (view === 'week') params.set('start', dt);
      if (view === 'month') params.set('month', dt.slice(0, 7));
      if (view === 'stats') { path = '/stats'; params.set('from', range.from); params.set('to', range.to); }
      const data = (await api(path + '?' + params)).data;
      if(!navigator.onLine&&['month','stats'].includes(view))notice('Offline: calendar and stats show the last loaded snapshot. Sync to update totals.');
      if (navigator.onLine) { const rows=view==='today'?Object.values(data.groups).flat():view==='week'?data.days.flatMap(d=>d.items):[]; await Promise.all([...new Set(rows.map(r=>r.tid))].map(id=>api('/tasks/'+id))); }
      if (seq !== loading) return;
      const active = document.activeElement;
      const focusId = active.closest('.task')?.dataset.id;
      const focusCheck = active.matches('.task-title input');
      renderView(view, data, {card, el, notice, load, api, openDay, addDay, localToday});
      if (selectedDay && ['month','stats'].includes(view)) await openDay(selectedDay);
      if (focusId && focusCheck) document.querySelector('.task[data-id="' + CSS.escape(focusId) + '"] .task-title input')?.focus({preventScroll:true});
    } catch (err) {
      if (seq === loading && view === 'today') {
        $('agenda-count').textContent = 'Could not load this day';
        $('tasks').replaceChildren(el('p','Could not load this day. Try again to see your tasks.','error'));
        const retry = el('button','Try again'); retry.type='button';
        retry.onclick = () => load().catch(e => notice(e.message)); $('tasks').append(retry);
      }
      throw err;
    } finally { if (seq === loading) { $('tasks').setAttribute('aria-busy', 'false'); if (view === 'today') $('today-progress').setAttribute('aria-busy','false'); } }
  }
  async function openDay(dt) {
    selectedDay = dt;
    const params = new URLSearchParams({from: dt, to: dt, attribution: 'original', category: $('filter-category').value, q: $('search').value, priority: $('filter-priority').value, status: $('filter-status').value});
    const rows = await all('/occurrences?' + params);
    $('day-detail-title').textContent = dateLabel(dt);
    $('day-tasks').replaceChildren(...rows.map(card));
    if (!rows.length) $('day-tasks').append(el('p', 'Nothing planned for this day.'));
    $('day-detail').hidden = false;
    $('day-detail').scrollIntoView({block: 'nearest'});
  }
  async function addDay(dt) { $('date').value = dt; await editor(null); }
  $('close-day').addEventListener('click', () => { $('day-detail').hidden = true; selectedDay = null; });
  for (const [id, n] of [['previous', -1], ['next', 1]]) $(id).addEventListener('click', () => {
    const dt = new Date($('date').value + 'T12:00:00Z');
    if (view === 'week') dt.setUTCDate(dt.getUTCDate() + 7 * n);
    else { dt.setUTCDate(1); dt.setUTCMonth(dt.getUTCMonth() + n); }
    $('date').value = dt.toISOString().slice(0, 10); load().catch(err => notice(err.message));
  });
  $('jump-today').addEventListener('click', () => { $('date').value = localToday; load().catch(err => notice(err.message)); });
  $('stats-controls').addEventListener('submit', e => {
    e.preventDefault(); $('stats-error').textContent = '';
    if ($('stats-from').value > $('stats-to').value) { $('stats-error').textContent = 'Choose an end date on or after the start date.'; return; }
    withButton(e.submitter, load, err => { $('stats-error').textContent = err.message; });
  });
  for (const b of document.querySelectorAll('[data-range]')) b.addEventListener('click', () => {
    $('stats-to').value = localToday;
    $('stats-from').value = b.dataset.range === 'month' ? localToday.slice(0,7)+'-01' : offsetDate(localToday,1-Number(b.dataset.range));
    document.querySelectorAll('[data-range]').forEach(n=>n.setAttribute('aria-pressed',String(n===b)));
    $('stats-controls').requestSubmit($('stats-apply'));
  });
  for (const id of ['stats-from','stats-to']) $(id).addEventListener('change',()=>document.querySelectorAll('[data-range]').forEach(n=>n.setAttribute('aria-pressed','false')));
  async function theme(value) {
    settings=(await api('/settings')).data;
    const data = await api('/settings', 'PATCH', {theme: value, base_ver: settings.ver});
    settings = data.data;
    applyTheme(value);
  }
  function applyTheme(value) {
    if (value === 'system') delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = value;
    $('theme-setting').value = value;
    localStorage.setItem('cadence-theme', value);
  }
  $('theme-setting').addEventListener('change', e => theme(e.target.value).catch(err => notice(err.message)));
  document.addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.target.matches('input,textarea,select') || document.querySelector('dialog[open]')) return;
    if (e.key.toLowerCase() === 'n') { e.preventDefault(); editor(null).catch(err => notice(err.message)); }
    if (e.key === '/') { e.preventDefault(); if (['settings','routines','stats'].includes(view)) return; $('search').focus(); }
  });
  $('move-form').addEventListener('submit', e => {
    e.preventDefault(); $('move-error').textContent = '';
    busy(e.submitter, async () => { await api('/occurrences/' + moving.id + '/schedule', 'PUT', {...Object.fromEntries(new FormData(e.target)), base_ver: moving.ver}); $('move-dialog').close(); await load(); }, $('move-error'));
  });
  $('delete-form').addEventListener('submit', e => {
    e.preventDefault(); $('delete-error').textContent = '';
    busy(e.submitter, async () => {
      const series = e.target.elements.scope.value === 'series';
      const row = series ? (await api('/tasks/' + deleting.tid)).data : deleting;
      await api((series ? '/tasks/' : '/occurrences/') + row.id, 'DELETE', {base_ver: row.ver});
      $('delete-dialog').close(); await load();
    }, $('delete-error'));
  });
  async function categories() {
    cats = await all('/categories');
    for (const select of [field('cat_id'), $('filter-category')]) {
      const value = select.value;
      while (select.options.length > 1) select.remove(1);
      cats.forEach(cat => select.add(new Option(cat.name, cat.id)));
      select.value = value;
    }
  }
  addEventListener('cadence-categories',()=>categories().catch(err=>notice(err.message)));
  $('create-category').addEventListener('click', e => busy(e.target, async () => {
    const data = await api('/categories', 'POST', {name: $('category-name').value});
    await categories(); field('cat_id').value = data.data.id; $('category-name').value = '';
  }, $('editor-error')));
  $('date').addEventListener('change', () => load().catch(err => notice(err.message)));
  for (const id of ['filter-category', 'filter-priority', 'filter-status']) $(id).addEventListener('change', () => { $('day-detail').hidden = true; selectedDay = null; load().catch(err => notice(err.message)); });
  let debounce;
  $('search').addEventListener('input', () => { clearTimeout(debounce); debounce = setTimeout(() => load().catch(err => notice(err.message)), 250); });
  (async () => { await bootstrap(); settings = (await api('/settings')).data; applyTheme(settings.theme); await categories(); await load(); await startPwa(load); await startExtras(view,load); })().catch(err => notice(err.message));
}
