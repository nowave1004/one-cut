#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""동네 한 컷 · 실제 지도 웹앱 모바일(390x844) 라이브/로컬 검증 스크립트."""
import json, os, sys, time
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'https://nowave1004.github.io/dongnae-hankut/'
SHOTS = sys.argv[2] if len(sys.argv) > 2 else '/workspace/downloads'
TAG = sys.argv[3] if len(sys.argv) > 3 else 'live'

res = {'base': BASE, 'checks': [], 'errors': {}, 'pass': 0, 'fail': 0}

def check(name, ok, detail=''):
    res['checks'].append({'name': name, 'ok': bool(ok), 'detail': detail})
    if ok: res['pass'] += 1
    else: res['fail'] += 1
    print(('PASS ' if ok else 'FAIL ') + name + ((' — ' + str(detail)) if detail else ''))

with sync_playwright() as p:
    LAUNCH_ENV = dict(os.environ)
    _libs = '/workspace/.debs/root/usr/lib/x86_64-linux-gnu'
    if os.path.isdir(_libs):
        LAUNCH_ENV['LD_LIBRARY_PATH'] = _libs
    _exe = '/workspace/.cache/ms-playwright/chromium-1259/chrome-linux64/chrome'
    _kw = {'headless': True, 'env': LAUNCH_ENV}
    if os.path.exists(_exe):
        _kw['executable_path'] = _exe
    browser = p.chromium.launch(**_kw)
    ctx = browser.new_context(
        viewport={'width': 390, 'height': 844}, device_scale_factor=2,
        is_mobile=True, has_touch=True, locale='ko-KR', timezone_id='Asia/Seoul',
        user_agent='Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
    )
    page = ctx.new_page()
    console_errors, page_errors, failed_reqs, bad_resps = [], [], [], []
    page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: page_errors.append(str(e)))
    page.on('requestfailed', lambda r: failed_reqs.append({'url': r.url, 'err': (r.failure or '')}))
    page.on('response', lambda r: bad_resps.append({'url': r.url, 'status': r.status}) if r.status >= 400 else None)

    page.goto(BASE, wait_until='load', timeout=60000)
    page.wait_for_selector('.leaflet-container', timeout=20000)
    # wait for tiles
    try:
        page.wait_for_function("() => { const im = Array.from(document.querySelectorAll('img.leaflet-tile')); return im.length > 0 && im.some(i => i.complete && i.naturalWidth > 0); }", timeout=25000)
    except Exception as e:
        print('tile wait err', e)
    page.wait_for_timeout(2200)

    tiles = page.evaluate("""() => {
      const im = Array.from(document.querySelectorAll('img.leaflet-tile'));
      const loaded = im.filter(i => i.complete && i.naturalWidth > 0).length;
      return { tileCount: im.length, loaded, broken: im.length - loaded };
    }""")
    check('real map tiles loaded (tileCount>0, complete && naturalWidth>0)', tiles['tileCount'] > 0 and tiles['loaded'] > 0 and tiles['broken'] == 0, tiles)
    res['tiles'] = tiles

    layout = page.evaluate("""() => ({
      innerWidth: window.innerWidth, scrollWidth: document.documentElement.scrollWidth,
      bodyScrollWidth: document.body.scrollWidth, innerHeight: window.innerHeight,
      mapRect: (() => { const r = document.getElementById('leafletMap').getBoundingClientRect(); return {w: Math.round(r.width), h: Math.round(r.height)}; })(),
      mapZoom: window.__dhk.map.getZoom(),
      mapCenter: window.__dhk.map.getCenter(),
      pins: document.querySelectorAll('.dhk-pin').length,
      lockedPins: document.querySelectorAll('.dhk-pin.is-locked').length,
      zoneLabels: Array.from(document.querySelectorAll('.zone-tag2')).map(e => e.textContent.trim()),
      mapClasses: document.getElementById('map').className,
      attrib: (document.querySelector('.leaflet-control-attribution') || {}).textContent || ''
    })""")
    check('zero horizontal overflow at 390px', layout['scrollWidth'] <= 390 and layout['bodyScrollWidth'] <= 390, layout['scrollWidth'])
    check('10 pins rendered on real map', layout['pins'] == 10, layout['pins'])
    check('6 locked pins (평산 3 + 서창 3)', layout['lockedPins'] == 6, layout['lockedPins'])
    check('initial: 덕계 open / 평산·서창 locked', 'locked-deokgye' not in layout['mapClasses'] and 'locked-pyeongsan' in layout['mapClasses'] and 'locked-seochang' in layout['mapClasses'], layout['mapClasses'])
    check('initial zoom 13 (covers 덕계·평산·서창)', layout['mapZoom'] == 13, layout['mapZoom'])
    check('OSM attribution shown', 'OpenStreetMap' in layout['attrib'], layout['attrib'])
    res['layout'] = layout

    os.makedirs(SHOTS, exist_ok=True)
    shot_map = os.path.join(SHOTS, 'dongnae-hankut-%s-map.png' % TAG)
    page.screenshot(path=shot_map)
    res['shot_map'] = shot_map

    # 2. locked pin view-only
    page.locator('.dhk-pin[data-spot="p1"]').click(force=True)
    page.wait_for_selector('#sheetRoot .sheet', timeout=5000)
    page.wait_for_timeout(450)
    locked = page.evaluate("""() => ({
      banner: (document.querySelector('#sheetRoot .lock-banner') || {}).textContent || '',
      disabledBtns: document.querySelectorAll('#sheetRoot .lock-btns button:disabled').length,
      title: (document.querySelector('#sheetRoot .sheet-title') || {}).textContent || '',
      zoneChip: (document.querySelector('#sheetRoot .zone-chip') || {}).textContent || ''
    })""")
    check('locked spot opens (구경 OK) with lock banner', '평산동 잠김' in locked['banner'] and 'Lv.2' in locked['banner'], locked['banner'])
    check('locked spot activity buttons disabled', locked['disabledBtns'] >= 1 and '콜럼버스' in locked['title'] + locked['banner'] or locked['disabledBtns'] >= 1, locked['disabledBtns'])
    shot_spot = os.path.join(SHOTS, 'dongnae-hankut-%s-spot.png' % TAG)
    page.screenshot(path=shot_spot)
    res['shot_spot'] = shot_spot
    page.locator('#sheetRoot .sheet-close').click()
    page.wait_for_timeout(300)

    # 3. d1 외산공원 → 공감 +1 → 콜럼버스 (+50)
    page.locator('.dhk-pin[data-spot="d1"]').click(force=True)
    page.wait_for_selector('#sheetRoot [data-action="concede"]', timeout=5000)
    page.locator('#sheetRoot [data-action="concede"]').click()
    page.wait_for_selector('#sheetRoot [data-action="open-columbus"]', timeout=5000)
    check('공감 +1 opens the prophecy quest', True)
    page.locator('#sheetRoot [data-action="open-columbus"]').click()
    page.wait_for_selector('#modalRoot [data-action="pick-sample"]', timeout=5000)
    page.locator('#modalRoot [data-action="pick-sample"][data-key="mist"]').click()
    page.wait_for_timeout(200)
    page.locator('#modalRoot [data-action="confirm-photo"]').click()
    page.wait_for_timeout(700)
    xp1 = page.evaluate("() => window.__dhk.state.xp")
    check('콜럼버스 sample photo → +50 XP', xp1 == 50, xp1)
    page.locator('#sheetRoot .sheet-close').click()
    page.wait_for_timeout(250)

    # 4. 개척 직찍 (+30) → Lv.2 modal
    page.locator('[data-action="open-pioneer"]').click()
    page.wait_for_selector('#modalRoot [data-action="pick-sample"]', timeout=5000)
    page.locator('#modalRoot [data-action="pick-sample"][data-key="bridge"]').click()
    page.locator('#modalRoot #fTitle').fill('덕계 테스트 스팟')
    page.locator('#modalRoot [data-action="confirm-photo"]').click()
    page.wait_for_timeout(500)
    xp2 = page.evaluate("() => window.__dhk.state.xp")
    check('개척 직찍 → +30 XP (total 80)', xp2 == 80, xp2)
    page.wait_for_selector('#modalRoot .lvup-title', timeout=6000)
    lv2txt = page.locator('#modalRoot .lvup-title').text_content()
    check('Lv.2 단골 modal appears', 'Lv.2' in lv2txt, lv2txt)
    page.wait_for_timeout(300)

    # 5. unlock 평산동 → fog lifts live
    page.locator('#modalRoot [data-action="unlock-zone"][data-zone="pyeongsan"]').click()
    page.wait_for_timeout(1900)
    unlock = page.evaluate("""() => ({
      classes: document.getElementById('map').className,
      unlocked: window.__dhk.state.unlocked,
      lockedPins: document.querySelectorAll('.dhk-pin.is-locked').length,
      labels: Array.from(document.querySelectorAll('.zone-tag2')).map(e => e.textContent.trim()),
      polyFill: (() => { const p = document.querySelector('path.zone-pyeongsan'); if (!p) return null; const cs = getComputedStyle(p); return { fill: cs.fill, fillOpacity: cs.fillOpacity, stroke: cs.stroke }; })()
    })""")
    check('unlock 평산동 → fog lifted live (3 pins still locked in 서창)', 'locked-pyeongsan' not in unlock['classes'] and 'pyeongsan' in unlock['unlocked'] and unlock['lockedPins'] == 3, unlock)
    shot_unlocked = os.path.join(SHOTS, 'dongnae-hankut-%s-unlocked.png' % TAG)
    page.screenshot(path=shot_unlocked)
    res['shot_unlocked'] = shot_unlocked

    # 6. starter switch 서창동
    page.locator('[data-action="set-starter"][data-zone="seochang"]').click()
    page.wait_for_timeout(600)
    sw = page.evaluate("""() => ({
      starter: window.__dhk.state.starter, unlocked: window.__dhk.state.unlocked,
      classes: document.getElementById('map').className,
      chip: (document.querySelector('.start-chip.is-starter') || {}).textContent || '',
      lockedPins: document.querySelectorAll('.dhk-pin.is-locked').length
    })""")
    check('starter switch → 서창동', sw['starter'] == 'seochang' and sw['unlocked'] == ['seochang'], sw)
    check('map overlays update live for starter (덕계·평산 locked, 서창 open)', 'locked-deokgye' in sw['classes'] and 'locked-pyeongsan' in sw['classes'] and 'locked-seochang' not in sw['classes'] and sw['lockedPins'] == 8, sw)

    # 7. tap on real map to drop a prophecy pin (pick mode)
    page.locator('.map-cta [data-action="open-prophecy"]').click()
    page.wait_for_timeout(350)
    bar_visible = page.evaluate("() => !document.getElementById('pickBar').hidden")
    check('📍 예언 깃발 → map pick bar appears', bar_visible)
    # locked-zone tap rejected first: tap a locked pin while picking → toast, no sheet, pick mode stays
    page.locator('.dhk-pin[data-spot="p1"]').click(force=True)
    page.wait_for_timeout(300)
    still_pick = page.evaluate("() => window.__dhk.ui.pickMode === true && document.getElementById('pickBar').hidden === false && window.__dhk.ui.sheetSpot === null")
    check('tap on locked 동네 rejected, pick mode stays', still_pick)
    pt_pick = page.evaluate("""() => { const m = window.__dhk.map; const r = document.getElementById('leafletMap').getBoundingClientRect(); const p = m.latLngToContainerPoint([35.4140, 129.1678]); return {x: r.left + p.x, y: r.top + p.y}; }""")
    page.mouse.click(pt_pick['x'], pt_pick['y'])
    page.wait_for_selector('#modalRoot .picked-box', timeout=5000)
    picked = page.locator('#modalRoot .picked-box').text_content()
    check('tap unlocked map spot → prophecy modal with picked coords', '서창동' in picked, picked)
    page.locator('#modalRoot #fTitle').fill('서창 테스트 예언')
    page.locator('#modalRoot [data-action="confirm-prophecy"]').click()
    page.wait_for_timeout(800)
    pin_new = page.evaluate("""() => {
      const s = window.__dhk.state;
      const sp = s.spots[s.spots.length - 1];
      return { id: sp.id, zone: sp.zone, title: sp.title, lat: sp.lat, lng: sp.lng, myRole: sp.myRole, xp: s.xp, pins: document.querySelectorAll('.dhk-pin').length };
    }""")
    check('prophecy pin dropped at tapped real coords', pin_new['zone'] == 'seochang' and abs(pin_new['lat'] - 35.4140) < 0.0008 and abs(pin_new['lng'] - 129.1678) < 0.0008 and pin_new['myRole'] == 'prophet' and pin_new['pins'] == 12, pin_new)

    # close sheet
    if page.locator('#sheetRoot .sheet-close').count() > 0:
        page.locator('#sheetRoot .sheet-close').click()
        page.wait_for_timeout(250)

    # 8. 나·루터 4-cut tab
    page.locator('.tab-btn[data-tab="narouter"]').click()
    page.wait_for_timeout(400)
    nr = page.evaluate("""() => ({
      active: document.getElementById('tab-narouter').classList.contains('is-active'),
      cuts: document.querySelectorAll('#cutGrid .cut-card').length,
      title: (document.querySelector('#narouterBody .nr-title') || {}).textContent || '',
      text: (document.getElementById('narouterBody') || {}).textContent.slice(0, 80)
    })""")
    check('나·루터 tab shows 4-cut preview', nr['active'] and nr['cuts'] == 4 and '오늘의 나루터' in nr['title'], nr)
    page.locator('#cutGrid .cut-card').first.click()
    page.wait_for_timeout(350)
    check('4-cut card select shows action', page.locator('#cutAction').count() == 1)
    shot_nr = os.path.join(SHOTS, 'dongnae-hankut-%s-narouter.png' % TAG)
    page.screenshot(path=shot_nr)
    res['shot_narouter'] = shot_nr

    # 9. errors
    res['errors'] = {'console': console_errors, 'pageerror': page_errors, 'requestfailed': failed_reqs, 'bad_responses': bad_resps}
    check('0 console errors', len(console_errors) == 0, console_errors[:3])
    check('0 page errors', len(page_errors) == 0, page_errors[:3])
    check('0 failed requests', len(failed_reqs) == 0, failed_reqs[:3])
    check('0 HTTP >=400 responses', len(bad_resps) == 0, bad_resps[:3])

    browser.close()

res['total'] = res['pass'] + res['fail']
print('\nRESULT: %d/%d PASS, %d FAIL' % (res['pass'], res['total'], res['fail']))
out = os.path.join('/workspace/tmp/dhk', 'verify_%s.json' % TAG)
with open(out, 'w', encoding='utf-8') as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print('saved', out)
sys.exit(0 if res['fail'] == 0 else 1)
