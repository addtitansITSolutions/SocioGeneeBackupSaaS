/* Loads the cleaned JSON collections. Each collection is a separate file, fetched on demand and cached.
   DataStore.manifest()      -> {collections, groups, stats, ...}
   DataStore.load('brands')  -> Promise<array of rows>
   DataStore.loadAll(cb)     -> loads every collection, cb(name, done, total) after each one   */
window.DataStore = (() => {
  const cache = {}; let man;
  const manifest = () => man || (man = fetch('data/manifest.json').then(r => { if (!r.ok) throw new Error('manifest.json not found – run build.py first'); return r.json(); }));
  const load = async name => {
    if (cache[name]) return cache[name];
    const m = (await manifest()).collections[name];
    if (!m) throw new Error('Unknown collection: ' + name);
    return cache[name] = fetch(m.file).then(r => { if (!r.ok) throw new Error('Could not load ' + m.file); return r.json(); });
  };
  const loadAll = async cb => {
    const names = Object.keys((await manifest()).collections), out = {}; let n = 0;
    for (const k of names) { out[k] = await load(k); cb && cb(k, ++n, names.length); }
    return out;
  };
  return { manifest, load, loadAll };
})();
