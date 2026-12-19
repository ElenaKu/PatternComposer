/* Seamly download counter. Anonymous: only numbers are stored, no IP, no cookies, nothing about
   the visitor. POST /api/hit?k=png|svg|open adds one; GET /api/stats shows the totals and the
   last 30 days. If the secret STATS_KEY is set (Worker → Settings → Variables and Secrets),
   the stats page needs ?key=<that value>. */
const KINDS = ['open', 'png', 'svg'];

async function bump(env, key) {
  const n = parseInt(await env.STATS.get(key) || '0', 10) + 1;   // not atomic: a rare lost hit is fine
  await env.STATS.put(key, String(n));
}

async function stats(env) {
  const totals = {};
  for (const k of KINDS) totals[k] = parseInt(await env.STATS.get('total:' + k) || '0', 10);
  const days = [];
  for (let i = 0; i < 30; i++) {
    const day = new Date(Date.now() - i * 864e5).toISOString().slice(0, 10), row = { day };
    for (const k of KINDS) row[k] = parseInt(await env.STATS.get(`day:${day}:${k}`) || '0', 10);
    days.push(row);
  }
  return { totals, days };
}

function page({ totals, days }) {
  const td = r => KINDS.map(k => `<td>${r[k]}</td>`).join('');
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>Seamly stats</title>
<style>body{font:15px/1.5 system-ui,sans-serif;color:#2A1F33;background:#FFF8F2;max-width:560px;margin:32px auto;padding:0 16px}
table{border-collapse:collapse;width:100%}td,th{padding:4px 8px;text-align:right;border-bottom:1px solid #eadfe6}td:first-child,th:first-child{text-align:left}
.big{display:flex;gap:24px;margin:16px 0 28px}.big b{display:block;font-size:30px}</style></head><body>
<h1>Seamly</h1>
<div class="big"><div><b>${totals.png + totals.svg}</b>downloads</div><div><b>${totals.png}</b>PNG</div><div><b>${totals.svg}</b>SVG</div><div><b>${totals.open}</b>page opens</div></div>
<table><tr><th>Day (UTC)</th><th>Opens</th><th>PNG</th><th>SVG</th></tr>
${days.map(r => `<tr><td>${r.day}</td>${td(r)}</tr>`).join('')}</table></body></html>`;
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname === '/api/hit' && request.method === 'POST') {
      const k = url.searchParams.get('k');
      if (KINDS.includes(k)) {
        const day = new Date().toISOString().slice(0, 10);
        ctx.waitUntil(Promise.all([bump(env, 'total:' + k), bump(env, `day:${day}:${k}`)]));
      }
      return new Response(null, { status: 204 });
    }
    if (url.pathname === '/api/stats') {
      if (env.STATS_KEY && url.searchParams.get('key') !== env.STATS_KEY)
        return new Response('Not found', { status: 404 });
      const data = await stats(env);
      if (url.searchParams.has('json')) return Response.json(data);
      return new Response(page(data), { headers: { 'content-type': 'text/html; charset=utf-8' } });
    }
    return env.ASSETS.fetch(request);
  },
};
