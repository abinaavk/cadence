import {all,pending} from './api.js';
import {withButton} from './controls.js';
const $ = id => document.getElementById(id);
const el = (tag,text,cls) => {const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
const days = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
function schedule(rule) {
  if(rule.kind==='daily')return 'Every day';
  if(rule.kind==='weekdays'||rule.kind==='weekly')return (rule.kind==='weekly'?'Every ':'')+days.filter((_,i)=>rule.weekdays&(1<<i)).join(' · ');
  if(rule.kind==='interval')return 'Every '+rule.step_days+' days · from '+rule.anchor_date;
  return 'Monthly · day '+rule.month_day;
}
let generation=0;
export async function renderRoutines(edit,create) {
  const seq=++generation,list=$('repeating-list'),state=$('repeating-state');
  list.setAttribute('aria-busy','true');state.textContent='Loading your routines…';
  const retry=()=>withButton($('refresh-routines'),()=>renderRoutines(edit,create),err=>{state.textContent=err.message;});
  $('refresh-routines').onclick=retry;
  $('add-routine').onclick=e=>withButton(e.currentTarget,create,err=>{state.textContent=err.message;});
  try {
    const rows=await all('/tasks'),ops=await pending();
    // Definitions are independent of today's occurrences, including future/ended rules.
    // Apply queued rule changes as well as the ordinary API's optimistic field edits.
    for(const op of ops) {
      if(op.path==='/tasks'&&op.method==='POST')rows.push({...op.body,id:'local-'+op.id,_pendingNew:true});
      const row=rows.find(r=>op.path==='/tasks/'+r.id);
      if(row&&op.method==='PATCH') {if(op.body.rule)row.rule={...row.rule,...op.body.rule};if(op.body.subtasks)row.subtasks=op.body.subtasks;}
    }
    if(seq!==generation)return;
    const routines=rows.filter(row=>!row.archived_at&&row.rule&&row.rule.kind!=='none');
    const paint=()=>{
      const query=$('routine-search').value.trim().toLocaleLowerCase();
      const found=routines.filter(row=>(row.title+' '+(row.notes||'')).toLocaleLowerCase().includes(query));
      state.textContent=found.length+' of '+routines.length+' routines'+(!navigator.onLine?' · Saved offline':'');
      list.replaceChildren();
      if(!found.length) {const empty=el('div',undefined,'routine-empty');empty.append(el('h3',routines.length?'No matching routines':'Your routines start here'),el('p',routines.length?'Try another title or clear your search.':'Add a task with a repeat schedule. Your existing repeating tasks will appear here automatically.'));list.append(empty);}
      for(const row of found) {
        const card=el('article',undefined,'routine-card');card.dataset.id=row.id;
        const info=el('div',undefined,'routine-info');info.append(el('h3',row.title),el('p',schedule(row.rule),'routine-schedule'));
        const meta=[row.due_time?row.due_time+' IST':'No set time'];
        if(row.est_min)meta.push(row.est_min+' min');
        if(row.priority==='high')meta.push('High priority');
        info.append(el('p',meta.join(' · '),'routine-meta'));
        const today=$('date').value;
        if(row.rule.anchor_date>today)info.append(el('small','Starts '+row.rule.anchor_date));
        if(row.rule.end_date)info.append(el('small',(row.rule.end_date<today?'Ended ':'Ends ')+row.rule.end_date));
        if(row.notes)info.append(el('p',row.notes,'routine-note'));
        if(row._pendingNew)info.append(el('small','Saved offline · Schedule pending validation'));
        const action=el('button','Edit routine');action.type='button';action.disabled=Boolean(row._pendingNew);action.setAttribute('aria-label','Edit routine '+row.title);
        action.onclick=e=>withButton(e.currentTarget,()=>edit(row),err=>{state.textContent=err.message;});
        card.append(info,action);list.append(card);
      }
    };
    $('routine-search').oninput=paint;paint();
  } catch(err) {if(seq===generation){state.textContent='Could not load routines. '+err.message+' Use Refresh to try again.';list.replaceChildren();}}
  finally {if(seq===generation)list.setAttribute('aria-busy','false');}
}
