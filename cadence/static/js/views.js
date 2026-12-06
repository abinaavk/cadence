const $ = id => document.getElementById(id);
export const offsetDate = (value, n) => { const dt = new Date(value + 'T12:00:00Z'); dt.setUTCDate(dt.getUTCDate() + n); return dt.toISOString().slice(0, 10); };
export const dateLabel = value => new Date(value + 'T12:00:00Z').toLocaleDateString('en-IN', {weekday:'long', day:'numeric', month:'long', timeZone:'UTC'});
export function rangeFor(view, dt, from, to) {
  if (view === 'stats') return {from, to};
  if (view === 'week') { const start = offsetDate(dt, -((new Date(dt + 'T12:00:00Z').getUTCDay() + 6) % 7)); return {from: start, to: offsetDate(start, 6)}; }
  if (view === 'month') { const d = new Date(dt + 'T12:00:00Z'); d.setUTCMonth(d.getUTCMonth() + 1, 0); return {from: dt.slice(0,7) + '-01', to: d.toISOString().slice(0,10)}; }
  return {from:dt, to:dt};
}
export function renderView(view, data, ctx) {
  const {card, el, api, load, notice, openDay, addDay, focusTask, localToday} = ctx;
  const box = $('tasks'); box.replaceChildren(); $('day-detail').hidden = true;
  const empty = (title, txt) => { const node = el('div', undefined, 'empty'); node.append(el('h2',title), el('p',txt)); return node; };
  const btn = (label, fn) => { const b = el('button', label); b.type = 'button'; b.addEventListener('click', () => Promise.resolve(fn()).catch(e => notice(e.message))); return b; };
  const safeDay = dt => new Date(dt + 'T12:00:00Z');
  const metric = (label, value, note) => { const n = el('div', undefined, 'metric'); n.append(el('span', label), el('strong', value)); if (note) n.append(el('small', note)); return n; };
  if (view === 'today') {
    const p = data.progress;
    const filtered = ['search','filter-category','filter-priority','filter-status'].some(id => $(id).value);
    const pending = ['Morning','Afternoon','Evening','No time'].flatMap(name => data.groups[name]).filter(row => row.status === 'pending');
    // Timed tasks follow the agenda; untimed tasks use priority as a tie breaker.
    const priority = {high:0, normal:1, low:2};
    pending.sort((a,b) => (a.due_time || '99:99').localeCompare(b.due_time || '99:99') || priority[a.priority] - priority[b.priority]);
    const next = pending[0], actions = $('next-task-actions'); actions.replaceChildren();
    const jumpToTask = row => {
      const target = box.querySelector('.task[data-id="' + CSS.escape(row.id) + '"] .task-title input');
      target?.scrollIntoView({block:'center'}); target?.focus({preventScroll:true});
    };
    $('next-task').querySelector('.eyebrow').textContent = filtered ? 'IN YOUR FILTERED PLAN' : data.date === localToday ? 'ONE STEP AT A TIME' : dateLabel(data.date);
    $('next-task-title').textContent = next ? next.title : filtered ? 'No pending matches' : p.total && p.done === p.total ? 'Your plan is complete' : data.groups.Overdue.length ? 'Give overdue tasks a new plan' : 'What would make this day good?';
    $('next-task-meta').textContent = next ? [next.due_time ? 'Scheduled ' + next.due_time : 'Any time', next.est_min ? next.est_min + ' min' : '', next.priority === 'high' ? 'High priority' : ''].filter(Boolean).join(' · ') : filtered ? 'Clear your filters to see the whole day.' : p.total && p.done === p.total ? 'Take a breather. You have finished every active task for this day.' : 'Add one task or choose a routine to get started.';
    if (next) {
      if (data.date === localToday) {
        const focus = btn('Start focus', async () => { focus.disabled = true; try { await focusTask(next); } finally { focus.disabled = false; } });
        focus.className = 'primary'; actions.append(focus);
      }
      actions.append(btn('View task', () => jumpToTask(next)));
    } else if (filtered) actions.append(btn('Clear filters', () => { for (const id of ['search','filter-category','filter-priority','filter-status']) $(id).value = ''; return load(); }));
    else { const add = btn('Plan a task', () => addDay(data.date)); add.className = 'primary'; const routines = el('a','Choose a routine','button'); routines.href='/routines'; actions.append(add,routines); }
    if (data.groups.Overdue.length) actions.append(btn('Review ' + data.groups.Overdue.length + ' overdue', () => jumpToTask(data.groups.Overdue[0])));
    if (data.date !== localToday) actions.append(btn('Back to today', () => { $('date').value = localToday; return load(); }));
    $('agenda-count').textContent = p.total ? p.done + ' of ' + p.total + ' complete' : 'A fresh start';
    $('remaining-count').textContent = String(pending.length);
    $('planned-minutes').textContent = String(p.minutes);
    $('overdue-count').textContent = String(data.groups.Overdue.length);
    $('daily-metrics').setAttribute('aria-label', 'Daily summary for the selected date and filters');
    $('today-progress').querySelector('h2').textContent = filtered ? 'Filtered progress' : data.date === localToday ? 'Today at a glance' : 'Day at a glance';
    $('summary').textContent = p.total ? p.done + ' of ' + p.total + ' active tasks complete' : 'No tasks scheduled for this day.';
    if ($('review-summary')) $('review-summary').textContent = $('summary').textContent;
    $('progress-count').textContent = p.done + ' of ' + p.total;
    $('progress-percent').textContent = p.total ? Math.round(p.rate) + '%' : 'A fresh start';
    $('progress-ring').setAttribute('aria-valuenow', String(p.rate || 0));
    $('progress-ring').setAttribute('aria-valuetext', $('summary').textContent);
    $('ring-fill').style.strokeDashoffset = String(314.159 * (1 - (p.rate || 0) / 100));
    const icons = {Overdue:'!',Morning:'☼',Afternoon:'◒',Evening:'☾','No time':'◷'};
    let total = 0;
    for (const name of ['Overdue','Morning','Afternoon','Evening','No time']) {
      const rows = data.groups[name]; if (!rows.length) continue;
      const section = el('section', undefined, 'timeline-section' + (name === 'Overdue' ? ' overdue-group' : ''));
      const heading = el('h2'); const icon = el('span', icons[name], 'section-icon'); icon.setAttribute('aria-hidden', 'true');
      heading.append(icon, el('span', name), el('small', String(rows.length), 'section-count')); section.append(heading, ...rows.map(card)); box.append(section); total += rows.length;
    }
    if (!total) {
      const filtered = ['search','filter-category','filter-priority','filter-status'].some(id => $(id).value);
      const node = empty(filtered ? 'No matching tasks.' : 'A clear day ahead.', filtered ? 'Try another search or clear your filters.' : 'Add a task for this date, or use a routine to plan your day.');
      if (!filtered) { const mark=el('div',undefined,'empty-art'); mark.setAttribute('aria-hidden','true'); for(let i=0;i<3;i++) mark.append(el('span',i===0?'✓':'')); node.prepend(mark); }
      node.append(btn(filtered ? 'Clear filters' : 'Add your first task', () => { if (!filtered) return addDay(data.date); for (const id of ['search','filter-category','filter-priority','filter-status']) $(id).value = ''; return load(); }));
      if (!filtered) { const link=el('a','Choose a routine'); link.href='/routines'; node.append(link); }
      box.append(node);
    }
  }
  if (view === 'week') {
    $('range-label').textContent = dateLabel(data.start) + ' – ' + dateLabel(offsetDate(data.start,6));
    const jumps = el('div', undefined, 'day-jumps');
    const scroll = el('div', undefined, 'week-scroll'); scroll.tabIndex = 0; scroll.setAttribute('aria-label','Seven day planner. Scroll horizontally to explore all days.');
    const grid = el('div', undefined, 'week-grid');
    for (const day of data.days) {
      const name = safeDay(day.date).toLocaleDateString('en-IN', {weekday:'short',day:'numeric',timeZone:'UTC'});
      const col = el('section', undefined, 'week-day'); col.id = 'day-' + day.date;
      const jump = btn(name.split(',')[0], () => { col.scrollIntoView({block:'nearest',inline:'center'}); col.querySelector('button')?.focus({preventScroll:true}); }); jumps.append(jump);
      col.append(el('h2', name), el('p', day.total + ' tasks · ' + day.minutes + ' min', 'task-meta'));
      col.append(...day.items.map(card));
      if (!day.items.length) col.append(el('p', 'Room to breathe.', 'task-meta'));
      col.append(btn('+ Add', () => addDay(day.date)));
      col.addEventListener('dragover', e => { if (e.dataTransfer.types.includes('text/plain')) { e.preventDefault(); col.classList.add('drag-over'); } });
      col.addEventListener('dragleave', () => col.classList.remove('drag-over'));
      col.addEventListener('drop', async e => {
        e.preventDefault(); col.classList.remove('drag-over');
        try { const move = JSON.parse(e.dataTransfer.getData('text/plain')); if (!move.id || !Number.isInteger(move.ver)) return; await api('/occurrences/' + move.id + '/schedule', 'PUT', {base_ver:move.ver, plan_date:day.date}); notice('Task moved to ' + dateLabel(day.date) + '.'); await load(); }
        catch (err) { notice(err.message); }
      });
      grid.append(col);
    }
    scroll.append(grid); box.append(jumps,scroll,el('p','Drag a task to another day, or open Task options → Move to choose any date.','month-legend'));
  }
  if (view === 'month') {
    $('range-label').textContent = safeDay(data.month + '-01').toLocaleDateString('en-IN',{month:'long',year:'numeric',timeZone:'UTC'});
    box.append(el('p', data.summary.done + ' of ' + data.summary.total + ' scheduled obligations complete. Counts stay on their original date.', 'month-legend'));
    const grid = el('div',undefined,'month-grid');
    for (const label of ['Mon','Tue','Wed','Thu','Fri','Sat','Sun']) grid.append(el('div',label,'month-label'));
    for (let i=0;i<data.offset;i++) grid.append(el('div'));
    for (const cell of data.cells) {
      const b = btn('', async () => { grid.querySelectorAll('[aria-pressed]').forEach(n => n.setAttribute('aria-pressed','false')); b.setAttribute('aria-pressed','true'); await openDay(cell.date); });
      b.className = 'month-cell' + (cell.rest ? ' rest-day' : '') + (cell.future ? ' future' : ''); b.dataset.heat = !cell.total ? '0' : cell.rate === 100 ? '3' : cell.rate >= 50 ? '2' : '1';
      b.setAttribute('aria-label',dateLabel(cell.date) + ', ' + cell.done + ' of ' + cell.total + ' complete' + (cell.future ? ', future date' : ''));
      b.setAttribute('aria-pressed','false'); b.append(el('strong',String(Number(cell.date.slice(-2)))),el('small',cell.rest ? 'Rest' : cell.total ? cell.done + '/' + cell.total : '—')); grid.append(b);
    }
    box.append(grid,el('p','— No tasks · Pale green: under 50% · Sage: 50–99% · Green: complete · Dashed border: future','month-legend'));
  }
  if (view === 'stats') {
    const s = data.summary;
    const metrics = el('div',undefined,'metric-grid');
    metrics.append(metric('Current streak',data.current_streak + ' days','Within selected range'),metric('Best streak',data.best_streak + ' days','Days without tasks are neutral'),metric('Completion rate',s.rate === null ? '—' : s.rate + '%',s.done + ' of ' + s.total + ' obligations'));
    box.append(metrics,el('p',Math.floor(data.focus_seconds/60)+' minutes of focus in this range.','month-legend'),el('p',data.late_completions + ' late completions. Skipped tasks count as unfinished; moving a task keeps its original obligation.','month-legend'));
    const trend = el('div',undefined,'trend'); trend.setAttribute('aria-hidden','true');
    for (const day of data.days) { const bar = el('div',undefined,'trend-bar' + (day.neutral ? ' neutral' : '')); bar.style.height = Math.max(4,day.rate || 0) + '%'; bar.title = day.date + ': ' + day.done + '/' + day.total; trend.append(bar); }
    box.append(trend);
    function table(title, heads, rows) { const panel = el('section',undefined,'panel'); panel.append(el('h2',title)); const wrap = el('div',undefined,'table-scroll'); const t = el('table'); const th = el('thead'); const tr = el('tr'); heads.forEach(h => { const cell = el('th',h); cell.scope='col'; tr.append(cell); }); th.append(tr); t.append(th); const tb=el('tbody'); rows.forEach(row => { const tr = el('tr'); row.forEach(v => tr.append(el('td',String(v)))); tb.append(tr); }); t.append(tb); wrap.append(t); panel.append(wrap); return panel; }
    if (!s.total) box.append(empty('Your progress starts here.', 'No scheduled obligations in this range.'));
    else {
      box.append(table('By category',['Category','Complete / total','Rate'],data.categories.map(c=>[c.name,c.done+' / '+c.total,c.rate+'%'])));
      box.append(table('Task streaks',['Task','Current','Best'],data.task_streaks.map(t=>[t.title,t.current,t.best])));
      const detail=el('details',undefined,'panel'); detail.append(el('summary','Daily counts and completion trend')); detail.append(table('Daily counts',['Date','Complete / total','Rate'],data.days.map(d=>[d.date,d.done+' / '+d.total,d.rate===null?'No tasks':d.rate+'%']))); box.append(detail);
    }
    for (const [key,title] of [['best_days','Best days'],['worst_days','Days with room to grow']]) {
      const panel = el('section',undefined,'panel'); panel.append(el('h2',title));
      if (!data[key].length) panel.append(el('p','No scheduled days to compare.'));
      else for (const day of data[key]) panel.append(btn(day.date+' · '+day.done+'/'+day.total+' · '+day.rate+'%',()=>openDay(day.date)));
      box.append(panel);
    }
  }
}
