import {db,clearPersonal} from './db.js';
let token, syncing;
export let syncError = null;
const emit = () => dispatchEvent(new Event('cadence-status'));
export async function bootstrap() {
  try { const data = await network('/auth/csrf'); token = data.data.csrf_token; }
  catch (err) { if (err.status || navigator.onLine) throw err; }
}
async function network(path,method='GET',body) {
  const headers = {'Accept':'application/json'};
  if (method !== 'GET') { if (!token) await bootstrap(); headers['Content-Type']='application/json'; headers['X-CSRF-Token']=token; }
  const res = await fetch('/api/v1'+path,{method,headers,body:body ? JSON.stringify(body) : undefined,cache:'no-store'});
  const data = await res.json();
  if (!res.ok) { const err = new Error(data.error?.message || 'Unable to save.'); err.status=res.status; err.fields=data.error?.fields; if (res.status === 401 && path !== '/auth/login') {syncError=err;emit();} throw err; }
  if (data.data?.csrf_token) token=data.data.csrf_token;
  return data;
}
export async function device() {
  let id = await db('meta','get','device');
  if (!id) { id=crypto.randomUUID(); await db('meta','put','device',id); }
  await network('/devices','POST',{id,name:'Cadence browser'});
  return id;
}
export const pending = async () => (await db('outbox','getAll')).sort((a,b)=>a.order-b.order);
export async function syncNow() {
  if (syncing) return syncing;
  syncing=(async()=>{
    const did=await device();
    let state=await db('meta','get','sync') || {epoch:null,cursor:0};
    let more=true;
    while (more) {
      const queued=await pending();
      const ops=queued.filter(x=>!x.conflict).slice(0,100);
      // A conflict blocks later queued work; user resolves it explicitly.
      const first=queued.findIndex(x=>x.conflict);
      const send=first<0 ? ops : queued.slice(0,first).slice(0,100);
      const out=(await network('/sync','POST',{device_id:did,...state,operations:send.map(({id,path,method,body})=>({id,path,method,body}))})).data;
      for (const result of out.results) {
        const op=queued.find(x=>x.id===result.id);
        if (result.status==='applied') { await db('outbox','delete',result.id); }
        else if (result.status!=='waiting') { op.conflict=result.error; await db('outbox','put',op.id,op); }
      }
      // Keep the last loaded ranges for offline use; online reads refresh them.
      // An old cursor reboots the feed without discarding the user's outbox.
      state={epoch:out.epoch,cursor:out.cursor}; await db('meta','put','sync',state);
      const remaining=await pending();
      more=out.has_more || (remaining.length>0 && !remaining.some(x=>x.conflict));
    }
    syncError=null;
    await db('meta','put','lastSync',new Date().toISOString()); emit();
  })().catch(err=>{syncError=err;emit();throw err;}).finally(()=>{syncing=null;});
  return syncing;
}
function supported(path,method) {
  return path==='/tasks' && method==='POST' || /^\/tasks\/[\w-]+$/.test(path) && ['PATCH','DELETE'].includes(method) || /^\/occurrences\/[\w-]+(?:\/(completion|skip|schedule))?$/.test(path) && ['PATCH','PUT','DELETE'].includes(method) || /^\/occurrence-subtasks\/[\w-]+\/completion$/.test(path);
}
function optimistic(row,op) {
  if (op.path.includes('/occurrence-subtasks/')) { for(const sub of row.subtasks || []) if(op.path.includes('/'+sub.id+'/')) {sub.done_at=op.method==='PUT'?new Date().toISOString():null;sub.ver++;row.ver++;} return row; }
  if (op.path.includes('/'+row.id) || op.path==='/tasks/'+row.tid) {
    if(op.path.endsWith('/completion')) { row.status=op.method==='PUT'?'done':'pending'; row.done_at=row.status==='done'?new Date().toISOString():null; }
    else if(op.path.endsWith('/skip')) row.status=op.method==='PUT'?'skipped':'pending';
    else if(op.method==='DELETE') {row.status='cancelled';row.archived_at=new Date().toISOString();}
    else Object.assign(row,Object.fromEntries(Object.entries(op.body).filter(([k])=>!['rule','base_ver','op_id','effective_date','subtasks'].includes(k))));
    row.ver++;
  }
  return row;
}
function count(rows) {const done=rows.filter(r=>r.status==='done').length;return {total:rows.length,done,skipped:rows.filter(r=>r.status==='skipped').length,rate:rows.length?Math.round(done*1000/rows.length)/10:null,minutes:rows.reduce((n,r)=>n+(r.est_min||0),0)};}
async function overlay(path,data) {
  data=structuredClone(data);const ops=await pending();if(!ops.length)return data;
  const url=new URL(path,location.origin), value=data.data;
  const patch=row=>ops.reduce((r,op)=>optimistic(r,op),row);
  const movedIds=new Set(ops.filter(o=>o.path.endsWith('/schedule')).map(o=>o.path.split('/')[2]));
  let moved=[];
  if(movedIds.size){const saved=await db('responses','getAll');const found=new Map();for(const entry of saved){const v=entry.data;const rows=v?.groups?Object.values(v.groups).flat():v?.days?.flatMap(d=>d.items||[])||[];for(const row of rows)if(movedIds.has(row.id))found.set(row.id,row);}moved=[...found.values()].map(patch);}
  if(path.startsWith('/views/today')) {
    let rows=Object.values(value.groups).flat().map(patch).filter(r=>r.status!=='cancelled');
    rows.push(...moved.filter(r=>!rows.some(x=>x.id===r.id)&&r.plan_date===value.date));
    for(const op of ops.filter(x=>x.path==='/tasks'&&x.method==='POST')) if(op.body.rule.anchor_date===value.date) rows.push({...op.body,id:'local-'+op.id,tid:'local-'+op.id,orig_date:value.date,plan_date:value.date,status:'pending',ver:1,subtasks:[],_pendingNew:true});
    value.groups=Object.fromEntries(['Overdue','Morning','Afternoon','Evening','No time'].map(k=>[k,[]]));
    rows=rows.filter(r=>(!url.searchParams.get('category')||r.cat_id===url.searchParams.get('category'))&&(!url.searchParams.get('priority')||r.priority===url.searchParams.get('priority'))&&(!url.searchParams.get('status')||r.status===url.searchParams.get('status'))&&(!url.searchParams.get('q')||r.title.toLowerCase().includes(url.searchParams.get('q').toLowerCase())));
    for(const row of rows) {if(row.plan_date>value.date)continue;const key=row.plan_date<value.date?'Overdue':!row.due_time?'No time':row.due_time<'12:00'?'Morning':row.due_time<'17:00'?'Afternoon':'Evening';value.groups[key].push(row);}
    value.progress=count(rows.filter(r=>r.plan_date===value.date&&r.status!=='skipped'));
  } else if(path.startsWith('/views/week')) {
    const rows=value.days.flatMap(d=>d.items).map(patch).filter(r=>r.status!=='cancelled');rows.push(...moved.filter(r=>!rows.some(x=>x.id===r.id)));for(const day of value.days){day.items=rows.filter(r=>r.plan_date===day.date);Object.assign(day,count(day.items));}
  } else if(Array.isArray(value)) data.data=value.map(patch).filter(r=>r.status!=='cancelled');
  else if(value?.id) patch(value);
  return data;
}
export async function api(path,method='GET',body) {
  if (method==='GET') {
    try { const data=await network(path);await db('responses','put',path,data);return overlay(path,data); }
    catch(err) {if(err.status)throw err;const saved=await db('responses','get',path);if(saved){emit();return overlay(path,saved);}throw new Error('This information is not available offline. Open it online first.');}
  }
  if(path==='/auth/logout') {
    if((await pending()).length) throw new Error('Sync or resolve your saved offline actions before signing out.');
    const data=await network(path,method,body);await clearPersonal();return data;
  }
  if(path==='/occurrences/ensure'&&!navigator.onLine) return {data:body};
  if(supported(path,method)) {
    const op={id:crypto.randomUUID(),order:Date.now()+Math.random(),path,method,body};
    await db('outbox','put',op.id,op); emit();
    if(navigator.onLine) {
      try {await syncNow();}
      catch(err) {if(err.status){throw new Error(err.status===401?'Sign in again to sync. Your offline actions are saved.':err.message);} }
      const left=(await pending()).find(x=>x.id===op.id);
      if(left?.conflict) {const err=new Error(left.conflict.message+' Open Sync to resolve it.');err.status=409;throw err;}
      if(!left) { // Fetch authoritative data after operation-ID mapping on the server.
        if(path==='/tasks')return {data:{queued:false}};
        if(path.startsWith('/occurrence-subtasks/'))return {data:body};
        return api(path.replace(/\/(completion|skip|schedule)$/,''));
      }
    }
    return {data:{...body,id:'local-'+op.id,queued:true}};
  }
  return network(path,method,body);
}
export async function all(path) {const rows=[];let cursor;do{const data=await api(path+(path.includes('?')?'&':'?')+'limit=200'+(cursor?'&cursor='+cursor:''));rows.push(...data.data);cursor=data.meta?.cursor;}while(cursor);return rows;}
export async function resolveOp(id,keepLocal) {
  const op=await db('outbox','get',id);if(!op)return;
  if(keepLocal) {const cur=op.conflict?.fields?.current;if(!cur)throw new Error('Edit this action after discarding it; the server cannot rebase it automatically.');op.id=crypto.randomUUID();op.body.base_ver=cur.ver;delete op.conflict;await db('outbox','put',op.id,op);}
  await db('outbox','delete',id);emit();
}
