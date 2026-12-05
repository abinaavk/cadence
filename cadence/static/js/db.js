// Deliberate personal-data storage, separate from the public service-worker cache.
let opened;
function open() {
  if (!opened) opened = new Promise((resolve,reject) => {
    const req = indexedDB.open('cadence-personal', 1);
    req.onupgradeneeded = () => { for (const name of ['responses','outbox','meta']) req.result.createObjectStore(name); };
    req.onsuccess = () => resolve(req.result); req.onerror = () => reject(req.error);
  });
  return opened;
}
export async function db(store, action, key, val) {
  const conn = await open();
  return new Promise((resolve,reject) => {
    const tx = conn.transaction(store, action === 'get' || action === 'getAll' ? 'readonly' : 'readwrite');
    const obj = tx.objectStore(store);
    const req = action === 'put' ? obj.put(val,key) : action === 'clear' || action === 'getAll' ? obj[action]() : obj[action](key);
    let result; req.onsuccess = () => { result = req.result; }; tx.oncomplete = () => resolve(result); tx.onerror = () => reject(tx.error); tx.onabort = () => reject(tx.error);
  });
}
export async function clearPersonal() { for (const name of ['responses','outbox','meta']) await db(name,'clear'); }
