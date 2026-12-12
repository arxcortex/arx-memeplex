
# Checks the Dec 11 research build: 5 new ideas, 2 narrative tours (desktop + phone), views, tour validation, new-node side panels.
import asyncio, subprocess, sys, json, os
from playwright.async_api import async_playwright

R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../..')) + '/'
OUT = sys.argv[1] if len(sys.argv) > 1 else '.'
PORT = 9343
EXPECT = 368
TOURS = {
  'elite-theory-and-regime-cycles': ['mixed_government', 'anacyclosis', 'machiavellian_republicanism', 'elite_theory', 'shachtmanism', 'paleoconservatism', 'neoreaction'],
  'wisdom-resurrection-empire': ['eastern_orthodoxy', 'moscow_third_rome', 'slavophilia', 'sophiology', 'russian_cosmism', 'eurasianism', 'putinism'],
}
EDGES = [('mixed_government', 'anacyclosis'), ('anacyclosis', 'machiavellian_republicanism'), ('elite_theory', 'neoreaction'), ('mixed_government', 'elite_theory'),
         ('conciliarism', 'gallicanism'), ('gallicanism', 'ultramontanism'), ('balance_of_power', 'power_transition_theory'), ('containment', 'yoshida_doctrine'), ('yoshida_doctrine', 'abe_line_conservatism'),
         ('straussianism', 'neoconservatism'), ('eurasianism', 'putinism')]
PANELS = {'elite_theory': 'Gaetano Mosca', 'gallicanism': 'Pierre Pithou', 'anacyclosis': 'Polybius', 'yoshida_doctrine': 'Shigeru Yoshida', 'power_transition_theory': 'Organski'}

async def run():
    srv = subprocess.Popen(['python3', '-m', 'http.server', str(PORT)], cwd=R + 'docs/review-shots/snip-share', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    await asyncio.sleep(1)
    fail, errs = [], []
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'])
            for tag, vp, mob in [('desk', dict(width=1440, height=900), False), ('phone', dict(width=390, height=844), True)]:
                ctx = await b.new_context(viewport=vp, is_mobile=mob, has_touch=mob)
                pg = await ctx.new_page()
                pg.on('pageerror', lambda e, tag=tag: errs.append(f'{tag}: {e}'))
                pg.on('console', lambda m, tag=tag: errs.append(f'{tag}: {m.text}') if m.type == 'error' and 'ReadPixels' not in m.text else None)
                await pg.route('https://arxcortex.github.io/arx-memeplex/**', lambda r: r.fulfill(status=200, content_type='application/json', body=open(R + r.request.url.split('/arx-memeplex/')[1].split('?')[0], encoding='utf-8').read()) if os.path.exists(R + r.request.url.split('/arx-memeplex/')[1].split('?')[0]) else r.fulfill(status=404, body=''))
                await pg.add_init_script("localStorage.setItem('memeplex-help-seen','1');sessionStorage.setItem('memeplex-full','1')")
                await pg.goto(f'http://localhost:{PORT}/memeplex.html?intro=none&full=1')
                await pg.wait_for_function('window.__memeplex && __memeplex.ideas && __memeplex.ideas.length && window.__tours', polling=500)
                await pg.wait_for_timeout(3500)
                n = await pg.evaluate('__memeplex.ideas.length'); print(tag, 'ideas', n)
                if n != EXPECT: fail.append(('count', n))
                chk = await pg.evaluate('window.__views&&__views.check?__views.check():null')
                print(tag, 'views.check', json.dumps(chk)[:300])
                if chk is None or any((v if isinstance(v, (int, float)) else len(v) if isinstance(v, list) else 0) for v in chk.values()): fail.append((tag, 'views', chk))
                bad = await pg.evaluate('__tours.validate()'); neg = await pg.evaluate("__tours.validate([{id:'x',steps:[{id:'platonic_forms'},{id:'marxism'}]}])")
                ntours = await pg.evaluate('__tours.list.length')
                print(tag, 'tours', ntours, 'validate', bad, '| neg control', bool(neg))
                if bad or not neg or ntours != 50: fail.append((tag, 'tours', ntours, bad))
                for a, c in EDGES:
                    if not await pg.evaluate(f"__tours.linked('{a}','{c}')"): fail.append((tag, 'edge', a, c))
                for TOUR, STEPS in TOURS.items():
                    t = await pg.evaluate(f"__tours.list.find(t=>t.id=='{TOUR}')")
                    if not t or t['steps'] != STEPS: fail.append((tag, 'tour missing', TOUR)); continue
                    await pg.evaluate("__tours.menu()"); await pg.wait_for_timeout(500)
                    if not await pg.evaluate(f"!!document.querySelector('#tourmenu button[data-t=\"{TOUR}\"]')"): fail.append((tag, 'not in menu', TOUR))
                    await pg.evaluate("__tours.menu()")
                    await pg.evaluate(f"__tours.start('{TOUR}')"); await pg.wait_for_timeout(1200)
                    names = await pg.evaluate("__tours.list.find(t=>t.id=='%s').steps.map(k=>__memeplex.ideas.find(d=>d.id==k).name)" % TOUR)
                    for k in range(len(STEPS)):
                        await pg.wait_for_timeout(2600)
                        st = await pg.evaluate('__tours.step'); txt = await pg.inner_text('#tourbar'); vis = await pg.is_visible('#tourbar')
                        ok = vis and st == [TOUR, k] and names[k] in txt and f'{k + 1} / {len(STEPS)}' in txt and '<' not in txt and '&lt;' not in txt
                        print(tag, TOUR[:12], k + 1, STEPS[k], 'ok' if ok else 'BAD')
                        if not ok: fail.append((tag, TOUR, 'step', k, st))
                        await pg.screenshot(path=f'{OUT}/{tag}-{TOUR[:5]}-{k + 1:02d}.jpg', quality=70)
                        await pg.evaluate("document.querySelector('#tourbar [data-a=next]').click()")
                    await pg.wait_for_timeout(800)
                    done = not await pg.is_visible('#tourbar') and await pg.evaluate('__tours.step') is None
                    print(tag, TOUR, 'finished', done)
                    if not done: fail.append((tag, TOUR, 'did not finish'))
                for nid, needle in PANELS.items():
                    await pg.evaluate(f"__memeplex.focusIdea('{nid}')"); await pg.wait_for_timeout(1800)
                    ptxt = await pg.inner_text('#panel')
                    nm = await pg.evaluate(f"__memeplex.ideas.find(d=>d.id=='{nid}').name")
                    ok = nm in ptxt and needle in ptxt and '<' not in ptxt and '&lt;' not in ptxt and '&amp;' not in ptxt and 'undefined' not in ptxt and 'null' not in ptxt
                    print(tag, 'panel', nid, 'ok' if ok else 'BAD', len(ptxt))
                    if not ok: fail.append((tag, 'panel', nid))
                    if nid in ('elite_theory', 'gallicanism'): await pg.screenshot(path=f'{OUT}/{tag}-panel-{nid}.jpg', quality=70)
                await ctx.close()
            await b.close()
    finally:
        srv.terminate()
    print('errors', errs[:10], 'FAILS', fail)
    sys.exit(1 if fail or errs else 0)

asyncio.run(run())
