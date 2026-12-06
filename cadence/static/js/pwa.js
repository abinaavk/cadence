import {withButton} from './controls.js';
import {api,all,device,pending,syncNow,resolveOp,syncError} from './api.js';
import {db} from './db.js';
const $=id=>document.getElementById(id);
export async function startPwa(reload) {
  if(!('serviceWorker' in navigator)){$('push-state').textContent='Reminders are unavailable in this browser. Due tasks still appear in Today.';$('enable-push').disabled=true;return;}
  const reg=await navigator.serviceWorker.register('/sw.js',{updateViaCache:'none'});
  function update() {if(reg.waiting){$('update-app').hidden=false;}}
  reg.addEventListener('updatefound',()=>reg.installing?.addEventListener('statechange',update));update();
  $('update-app').onclick=async()=>{if((await pending()).length){$('notice').textContent='Sync your pending actions before updating.';return;}navigator.serviceWorker.addEventListener('controllerchange',()=>location.reload(),{once:true});reg.waiting?.postMessage({type:'ACTIVATE'});};
  let install;
  addEventListener('beforeinstallprompt',e=>{e.preventDefault();install=e;$('install-app').hidden=false;});
  $('install-app').onclick=async()=>{await install?.prompt();$('install-app').hidden=true;};
  let running=false, refreshError;
  async function status() {
    const rows=await pending(), last=await db('meta','get','lastSync');
    $('sync-state').textContent=(navigator.onLine?'Online':'Offline')+' · '+rows.length+' pending'+(rows.some(r=>r.conflict)?' · Needs your attention':'')+(last?' · Synced '+new Date(last).toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit'}):'');
    const conflicts=rows.filter(r=>r.conflict).length, online=navigator.onLine;
    const auth=online && (syncError || refreshError)?.status===401;
    const problem=online && !auth && (syncError || refreshError);
    const state=running?'busy':!online?'offline':auth?'auth':problem?'error':conflicts?'conflict':rows.length?'pending':last?'saved':'unchecked';
    const titles={busy:'Syncing your changes…',offline:'You’re offline',auth:'Sign in to finish syncing',error:'Couldn’t finish syncing',conflict:'Choose which changes to keep',pending:rows.length+' '+(rows.length===1?'change':'changes')+' waiting to sync',saved:'All changes saved',unchecked:'No changes waiting'};
    const descriptions={busy:'Keep this window open while your saved changes sync.',offline:rows.length?'Your changes stay on this device. They’ll sync when you’re back online.':'Your loaded tasks are available on this device. Reconnect to check for updates.',auth:rows.length?'Your changes are safe on this device. Sign in to sync them.':'Your session has expired. Sign in to check for updates.',error:'Your saved changes stay on this device. Try syncing again.',conflict:conflicts+' '+(conflicts===1?'change needs':'changes need')+' your attention. Resolve them below, then sync the remaining changes.',pending:'These changes are saved on this device and haven’t reached the server yet.',saved:'You’re up to date. There are no changes waiting to sync.',unchecked:'Sync to check for updates from your other devices.'};
    $('sync-dialog').dataset.state=state;
    $('sync-heading').textContent=titles[state];$('sync-description').textContent=descriptions[state];
    $('sync-symbol').textContent={saved:'✓',offline:'○',auth:'↗',conflict:'!',error:'!'}[state]||'↻';
    $('sync-message').textContent=problem?.message||'';$('sync-message').hidden=!problem;
    $('sync-last').hidden=!last;
    $('sync-last').textContent=last?'Last checked '+new Date(last).toLocaleString('en-IN',{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'}):'';
    $('sync-login').hidden=!auth;$('sync-now').hidden=auth;
    $('sync-now').disabled=running || !online;
    $('sync-now').setAttribute('aria-busy',String(running));
    $('sync-now').textContent=running?'Syncing…':problem?'Try again':state==='saved'?'Check for updates':'Sync now';
    const list=$('sync-list');list.replaceChildren();list.hidden=!rows.length;
    for(const row of rows) {const item=document.createElement('li');item.textContent=row.conflict?row.conflict.message:'Saved offline: '+(row.body.title||row.path.split('/').pop());
      if(row.conflict){const detail=document.createElement('pre');detail.textContent='Your action: '+JSON.stringify(row.body,null,2)+'\nServer: '+JSON.stringify(row.conflict.fields?.current||{},null,2);item.append(detail);for(const [label,local] of [['Use server / discard this action',false],['Keep my action',true]]){const b=document.createElement('button');b.textContent=label;b.onclick=()=>resolveOp(row.id,local).then(status).catch(e=>{$('sync-message').textContent=e.message;});item.append(b);}}
      list.append(item);
    }
  }
  $('open-sync').onclick=()=>{$('sync-dialog').showModal();status();};
  async function run(refresh=true) {
    if(running)return;
    if(!navigator.onLine){await status();return;}
    running=true;refreshError=null;await status();
    try{await syncNow();if(refresh)await reload();}
    catch(e){if(!syncError)refreshError=e;}
    finally{running=false;await status();}
  }
  $('sync-now').onclick=()=>run();
  addEventListener('online',()=>run());addEventListener('offline',status);addEventListener('cadence-status',status);
  addEventListener('focus',()=>{if(navigator.onLine)run();});
  let pushKey;
  const pushError=e=>{$('push-state').textContent=e.message;};
  async function pushState(message) {
    const supported='PushManager' in window && 'Notification' in window;
    let sub;
    try { sub=supported?await reg.pushManager.getSubscription():null; } catch {}
    const enabled=!!(sub && localStorage.getItem('cadence-push'));
    $('enable-push').hidden=enabled;
    $('disable-push').hidden=!enabled;
    $('enable-push').disabled=!supported || !pushKey?.configured || Notification.permission==='denied';
    $('test-push').disabled=!enabled || !pushKey?.configured;
    $('push-state').textContent=message || (!supported?'Reminders are unavailable in this browser.':!pushKey?.configured?'Reminders aren’t set up on the server yet. Due tasks still appear in Today.':Notification.permission==='denied'?'Notifications are blocked. Allow them in your browser’s site settings to enable reminders.':enabled?'Reminders are enabled in this browser.':'Reminders are off in this browser. You can enable them whenever you like.');
  }
  try { pushKey=(await api('/push/key')).data; await pushState(); } catch(e) {pushError(e);}
  $('enable-push').onclick=e=>withButton(e.currentTarget,async()=>{
    if(!pushKey?.configured)throw Error('Reminders aren’t set up on the server yet.');
    if(await Notification.requestPermission()!=='granted'){await pushState();return;}
    const ready=await navigator.serviceWorker.ready;
    const raw=pushKey.public_key.replace(/-/g,'+').replace(/_/g,'/');const bytes=Uint8Array.from(atob(raw+'='.repeat((4-raw.length%4)%4)),c=>c.charCodeAt(0));
    const sub=await ready.pushManager.getSubscription()||await ready.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:bytes});
    const saved=await api('/push/subscriptions','POST',{...sub.toJSON(),device_id:await device()});localStorage.setItem('cadence-push',saved.data.id);
    await pushState();
  },pushError).then(()=>pushState($('push-state').textContent));
  $('disable-push').onclick=e=>withButton(e.currentTarget,async()=>{
    const id=localStorage.getItem('cadence-push');if(id)await api('/push/subscriptions/'+id,'DELETE',{});
    await (await reg.pushManager.getSubscription())?.unsubscribe();localStorage.removeItem('cadence-push');await pushState('Reminders are off in this browser.');
  },pushError);
  $('test-push').onclick=e=>withButton(e.currentTarget,async()=>{await api('/push/test','POST',{device_id:await device()});$('push-state').textContent='Test sent to the push service. Check this device for the notification.';},pushError);
  const settings=(await api('/settings')).data;
  $('quiet-start').value=settings.quiet_start||'';$('quiet-end').value=settings.quiet_end||'';
  $('quiet-form').onsubmit=e=>{
    e.preventDefault();$('quiet-message').textContent='';
    if(!!$('quiet-start').value!==!!$('quiet-end').value){$('quiet-message').textContent='Choose both quiet-hour times, or leave both empty.';return;}
    withButton(e.submitter,async()=>{const cur=(await api('/settings')).data;await api('/settings','PATCH',{base_ver:cur.ver,quiet_start:$('quiet-start').value||null,quiet_end:$('quiet-end').value||null});$('quiet-message').textContent='Quiet hours saved.';},err=>{$('quiet-message').textContent=err.message;});
  };
  await status();if(navigator.onLine){
    await run((await pending()).length>0);
    // A rolling week is intentionally stored in IndexedDB for offline planning.
    const start=$('date').value;
    for(let n=0;n<7;n++){const date=new Date(start+'T12:00:00Z');date.setUTCDate(date.getUTCDate()+n);const dt=date.toISOString().slice(0,10);await api('/views/today?q=&category=&priority=&status=&date='+dt);}
    const list=$('device-list');list.replaceChildren();
    const current=await db('meta','get','device');
    for(const row of await all('/devices')){
      const line=document.createElement('li'),info=document.createElement('div'),name=document.createElement('strong'),meta=document.createElement('small');
      info.className='device-info';name.textContent=row.name;
      meta.textContent=row.revoked_at?'Disconnected':row.last_seen_at?'Last active '+new Date(row.last_seen_at).toLocaleString('en-IN',{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'}):'Not synced yet';
      info.append(name,meta);line.append(info);
      if(row.id===current){const tag=document.createElement('span');tag.className='device-tag';tag.textContent='This browser';info.append(tag);}
      else if(!row.revoked_at){
        const b=document.createElement('button');b.type='button';b.className='danger';b.textContent='Disconnect';b.setAttribute('aria-label','Disconnect '+row.name+' last active '+meta.textContent.replace('Last active ',''));
        b.onclick=e=>withButton(e.currentTarget,async()=>{await api('/devices/'+row.id,'DELETE',{});b.hidden=true;meta.textContent='Disconnected';$('device-message').textContent='Device disconnected. Its sync and reminders have stopped.';},err=>{$('device-message').textContent=err.message;});line.append(b);
      }
      list.append(line);
    }

  }
}

export async function editReminders(tid) {
  const dialog=$('reminder-dialog'),list=$('reminder-list'),form=$('reminder-form');
  async function load(){list.replaceChildren();for(const row of await all('/tasks/'+tid+'/reminders')){const li=document.createElement('li');li.textContent=(row.local_time||'Task due time')+' · '+row.lead_min+' minutes before';const b=document.createElement('button');b.textContent='Remove';b.onclick=async()=>{try{await api('/reminders/'+row.id,'DELETE',{base_ver:row.ver});await load();}catch(e){$('reminder-message').textContent=e.message;}};li.append(b);list.append(li);}}
  $('reminder-message').textContent='';await load();form.reset();
  form.onsubmit=async e=>{e.preventDefault();try{await api('/tasks/'+tid+'/reminders','POST',{lead_min:Number(form.elements.lead_min.value),local_time:form.elements.local_time.value||null});await load();$('reminder-message').textContent='Reminder saved.';}catch(e){$('reminder-message').textContent=e.message;}};
  dialog.showModal();
}
