import {api} from './api.js';
import {withButton} from './controls.js';
const $ = id => document.getElementById(id);
const label = date => new Date(date+'T12:00:00Z').toLocaleDateString('en-IN',{weekday:'short',day:'numeric',month:'long',timeZone:'UTC'});

export function startReflection() {
  // Drafts belong to their selected day; an old response cannot replace a new day.
  const days = new Map();
  let editorDate, request = 0, conflict;
  const day = date => {if(!days.has(date)) days.set(date,{note:'',saved:'',loaded:false}); return days.get(date);};
  const dirty = row => row.note !== row.saved;
  function preview() {
    const date = $('date').value, row = day(date);
    $('reflection-date').textContent = label(date);
    $('reflection-preview').textContent = row.note.trim() || 'A little space to look back on your day.';
    $('reflection-preview').classList.toggle('has-note',!!row.note.trim());
    $('reflection-state').textContent = dirty(row) ? 'Unsaved changes' : row.loaded ? row.ver ? 'Saved' : 'No note yet' : row.error ? 'Unable to load' : 'Loading…';
    $('open-reflection').firstChild.textContent = row.note.trim() || row.ver ? 'Edit reflection ' : 'Write reflection ';
  }
  function feedback(text = '', error = false) {
    $('reflection-error').textContent = text; $('reflection-error').hidden = !error;
    if(!error) $('reflection-editor-state').textContent = text;
  }
  function editor() {
    const row = day(editorDate);
    $('reflection-dialog-date').textContent = label(editorDate);
    $('review-note').value = row.note;
    $('reflection-count').textContent = row.note.length.toLocaleString('en-IN')+' / 5,000';
    $('rest-day').checked = !!row.rest;
    $('rest-reason').value = row.rest?.reason || '';
    $('reflection-rest-state').textContent = row.rest ? 'Marked' : 'Optional';
    $('save-reflection').disabled = !row.loaded;
    feedback(row.error ? 'Couldn’t load this day. Close and reopen to try again.' : dirty(row) ? 'Unsaved changes' : row.ver ? 'Saved' : 'Save when you’re ready',!!row.error);
    $('reflection-conflict').hidden = true;
    $('rest-form').querySelector('.form-message').textContent = '';
  }
  async function load() {
    const date = $('date').value, row = day(date), seq = ++request;
    preview();
    try {
      const [review,rest] = await Promise.all([api('/reviews/'+date),api('/rest-days/'+date)]);
      // Preserve an existing draft and its base version, including after a conflict.
      if(!dirty(row)) {row.note=review.data?.note||'';row.saved=row.note;row.ver=review.data?.ver;}
      row.rest=rest.data;row.loaded=true;row.error=null;
    } catch(err) {row.error=err;}
    if(seq===request) preview();
    if(editorDate===date && $('reflection-dialog').open && !dirty(row)) editor();
  }
  $('date').addEventListener('change',load);
  $('open-reflection').onclick = async () => {
    editorDate=$('date').value;
    if(!day(editorDate).loaded || day(editorDate).error) await load();
    editor(); $('reflection-dialog').showModal(); $('review-note').focus();
  };
  $('review-note').oninput = () => {
    const row=day(editorDate);row.note=$('review-note').value;
    $('reflection-count').textContent=row.note.length.toLocaleString('en-IN')+' / 5,000';
    feedback(dirty(row)?'Unsaved changes':'Saved');preview();
  };
  async function save(button, version) {
    const date=editorDate,row=day(date),note=row.note;
    await withButton(button,async()=>{
      feedback('Saving…');
      const out=await api('/reviews/'+date,'PUT',{note,base_ver:version ?? row.ver});
      row.saved=out.data.note;row.ver=out.data.ver;
      if(row.note===note) row.note=row.saved;
      conflict=null;$('reflection-conflict').hidden=true;
      feedback(dirty(row)?'Unsaved changes':'Reflection saved.');
      $('notice').textContent='Reflection saved.';preview();
    },async err=>{
      feedback('Not saved. '+(err.status===409?'This note changed on another device. Compare the saved note below.':'Your draft is still here. '+(navigator.onLine?err.message:'Connect to the internet and try again.')),true);
      $('reflection-editor-state').textContent='Unsaved changes';
      if(err.status===409) {
        try {conflict=(await api('/reviews/'+date)).data;$('reflection-server-note').textContent=conflict?.note||'(Empty note)';$('reflection-conflict').hidden=false;}
        catch {feedback('Not saved. Your draft is still here. Reconnect and try again.',true);}
      }
    });
  }
  $('review-form').onsubmit=e=>{e.preventDefault();return save(e.submitter);};
  $('reflection-keep-mine').onclick=e=>save(e.currentTarget,conflict?.ver);
  $('reflection-use-saved').onclick=()=>{if(!conflict)return;const row=day(editorDate);row.note=row.saved=conflict.note;row.ver=conflict.ver;conflict=null;editor();preview();};
  $('rest-form').onsubmit=async e=>{
    e.preventDefault();const date=editorDate,row=day(date),checked=$('rest-day').checked,reason=$('rest-reason').value,msg=e.target.querySelector('.form-message');
    msg.classList.remove('error');msg.textContent='';
    await withButton(e.submitter,async()=>{
      if(checked)row.rest=(await api('/rest-days/'+date,'PUT',{reason,base_ver:row.rest?.ver})).data;
      else if(row.rest){await api('/rest-days/'+date,'DELETE',{base_ver:row.rest.ver});row.rest=null;}
      $('reflection-rest-state').textContent=row.rest?'Marked':'Optional';msg.textContent='Rest day saved.';$('notice').textContent='Rest day saved.';
    },err=>{msg.textContent='Not saved. '+err.message;msg.classList.add('error');});
  };
  load();
}
