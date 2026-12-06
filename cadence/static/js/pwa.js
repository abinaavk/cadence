import {api,all,device,pending,syncNow,resolveOp} from './api.js';
import {db} from './db.js';
const $=id=>document.getElementById(id);
export async function startPwa(reload) {
  if(!('serviceWorker' in navigator))return;
  const reg=await navigator.serviceWorker.register('/sw.js',{updateViaCache:'none'});
  function update() {if(reg.waiting){$('update-app').hidden=false;}}
  reg.addEventListener('updatefound',()=>reg.installing?.addEventListener('statechange',update));update();
  $('update-app').onclick=async()=>{if((await pending()).length){$('notice').textContent='Sync your pending actions before updating.';return;}navigator.serviceWorker.addEventListener('controllerchange',()=>location.reload(),{once:true});reg.waiting?.postMessage({type:'ACTIVATE'});};
  let install;
  addEventListener('beforeinstallprompt',e=>{e.preventDefault();install=e;$('install-app').hidden=false;});
  $('install-app').onclick=async()=>{await install?.prompt();$('install-app').hidden=true;};
  async function status() {
    const rows=await pending(), last=await db('meta','get','lastSync');
    $('sync-state').textContent=(navigator.onLine?'Online':'Offline')+' · '+rows.length+' pending'+(rows.some(r=>r.conflict)?' · Needs your attention':'')+(last?' · Synced '+new Date(last).toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit'}):'');
    const list=$('sync-list');list.replaceChildren();
    for(const row of rows) {const item=document.createElement('li');item.textContent=row.conflict?row.conflict.message:'Saved offline: '+(row.body.title||row.path.split('/').pop());
      if(row.conflict){const detail=document.createElement('pre');detail.textContent='Your action: '+JSON.stringify(row.body,null,2)+'\nServer: '+JSON.stringify(row.conflict.fields?.current||{},null,2);item.append(detail);for(const [label,local] of [['Use server / discard this action',false],['Keep my action',true]]){const b=document.createElement('button');b.textContent=label;b.onclick=()=>resolveOp(row.id,local).then(status).catch(e=>{$('sync-message').textContent=e.message;});item.append(b);}}
      list.append(item);
    }
  }
  $('open-sync').onclick=()=>{$('sync-dialog').showModal();status();};
  async function run(refresh=true) {try{await syncNow();if(refresh)await reload();$('sync-message').textContent='Saved changes synced.';}catch(e){$('sync-message').textContent=e.message;}await status();}
  $('sync-now').onclick=()=>run();
  addEventListener('online',()=>run());addEventListener('offline',status);addEventListener('cadence-status',status);
  addEventListener('focus',()=>{if(navigator.onLine)run();});
  $('enable-push').onclick=async()=>{
    try {
      const key=(await api('/push/key')).data;if(!key.configured)throw Error('Reminders need the server VAPID setup described in the README.');
      if(!('PushManager' in window)||!('Notification' in window))throw Error('Push is unavailable in this browser. Due tasks still appear in Today.');
      if(await Notification.requestPermission()!=='granted')throw Error('Notification permission was not granted.');
      const ready=await navigator.serviceWorker.ready;
      const raw=key.public_key.replace(/-/g,'+').replace(/_/g,'/');const bytes=Uint8Array.from(atob(raw+'='.repeat((4-raw.length%4)%4)),c=>c.charCodeAt(0));
      const sub=await ready.pushManager.getSubscription()||await ready.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:bytes});
      const saved=await api('/push/subscriptions','POST',{...sub.toJSON(),device_id:await device()});localStorage.setItem('cadence-push',saved.data.id);
      $('push-state').textContent='Reminders enabled on this device.';
    }catch(e){$('push-state').textContent=e.message;}
  };
  $('disable-push').onclick=async()=>{try{const id=localStorage.getItem('cadence-push');if(id)await api('/push/subscriptions/'+id,'DELETE',{});await (await reg.pushManager.getSubscription())?.unsubscribe();localStorage.removeItem('cadence-push');$('push-state').textContent='Reminders disabled on this device.';}catch(e){$('push-state').textContent=e.message;}};
  $('test-push').onclick=async()=>{try{await api('/push/test','POST',{device_id:await device()});$('push-state').textContent='Test sent to the push service.';}catch(e){$('push-state').textContent=e.message;}};
  const settings=(await api('/settings')).data;
  $('quiet-start').value=settings.quiet_start||'';$('quiet-end').value=settings.quiet_end||'';
  $('quiet-form').onsubmit=async e=>{e.preventDefault();try{const cur=(await api('/settings')).data;await api('/settings','PATCH',{base_ver:cur.ver,quiet_start:$('quiet-start').value||null,quiet_end:$('quiet-end').value||null});$('push-state').textContent='Quiet hours saved.';}catch(e){$('push-state').textContent=e.message;}};
  $('push-state').textContent='Push is optional. Due tasks are always shown in Today.';
  await status();if(navigator.onLine){
    await run((await pending()).length>0);
    // A rolling week is intentionally stored in IndexedDB for offline planning.
    const start=$('date').value;
    for(let n=0;n<7;n++){const date=new Date(start+'T12:00:00Z');date.setUTCDate(date.getUTCDate()+n);const dt=date.toISOString().slice(0,10);await api('/views/today?q=&category=&priority=&status=&date='+dt);}
    const list=$('device-list');
    for(const row of await all('/devices')){const line=document.createElement('li');line.textContent=row.name+(row.revoked_at?' · Revoked':'');if(!row.revoked_at){const b=document.createElement('button');b.textContent='Revoke';b.onclick=async()=>{try{await api('/devices/'+row.id,'DELETE',{});b.disabled=true;line.append(' · Revoked');}catch(e){$('push-state').textContent=e.message;}};line.append(b);}list.append(line);}
  }
}

export async function editReminders(tid) {
  const dialog=$('reminder-dialog'),list=$('reminder-list'),form=$('reminder-form');
  async function load(){list.replaceChildren();for(const row of await all('/tasks/'+tid+'/reminders')){const li=document.createElement('li');li.textContent=(row.local_time||'Task due time')+' · '+row.lead_min+' minutes before';const b=document.createElement('button');b.textContent='Remove';b.onclick=async()=>{try{await api('/reminders/'+row.id,'DELETE',{base_ver:row.ver});await load();}catch(e){$('reminder-message').textContent=e.message;}};li.append(b);list.append(li);}}
  $('reminder-message').textContent='';await load();form.reset();
  form.onsubmit=async e=>{e.preventDefault();try{await api('/tasks/'+tid+'/reminders','POST',{lead_min:Number(form.elements.lead_min.value),local_time:form.elements.local_time.value||null});await load();$('reminder-message').textContent='Reminder saved.';}catch(e){$('reminder-message').textContent=e.message;}};
  dialog.showModal();
}
