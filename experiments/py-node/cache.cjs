// Save or restore one cache entry with the @actions/cache library (the same code as
// actions/cache). It needs the runtime environment of a JavaScript action, so the
// workflow starts the experiment from actions/github-script.
// Usage: node cache.cjs save|restore <key> <path>...
const cache = require(process.env.X_CACHE_MOD);
const [op, key, ...paths] = process.argv.slice(2);
(async () => {
  if (op === 'save') {
    const id = await cache.saveCache(paths, key);
    console.log(`saved id=${id}`);
  } else {
    const hit = await cache.restoreCache(paths, key);
    if (!hit) {
      console.error(`cache miss ${key}`);
      process.exit(3);
    }
  }
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
