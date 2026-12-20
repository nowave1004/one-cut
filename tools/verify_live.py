#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""동네 한 컷 · 실제 지도 + 단계별 튜토리얼 모바일(390x844) 라이브/로컬 검증 스크립트.

  python3 tools/verify_live.py https://nowave1004.github.io/one-cut/ /workspace/downloads live

검증 범위
  A. 첫 방문 튜토리얼(웰컴 → STEP 1/5 → 2/5 → 3/5 → 4/5 → 5/5 → 완료 → 자유롭게 둘러보기)
     · 실탭으로 전체 통과, 코치 바와 하이라이트 링이 타깃을 가리지 않는지 기하 검사
     · 390×844 / 360×780 가로 넘침 0
     · 새로고침 후 웰컴 미노출, '? 튜토리얼' 재시작(리플레이) 전체 통과, 코치 '건너뛰기' 동작
  B. 첫 방문 웰컴 '건너뛰기' 동작 + 새로고침 후 미노출
  C. 기존 핵심 메커니즘 회귀 26종 (잠긴 핀 구경, 공감, 콜럼버스 +50, 개척 +30, Lv.2 안개, 출발 동네, 예언 꽂기, 나·루터 4컷)
     + 🔒 배지/라벨 겹침 0 기하 검사 + 360×780 / 390×844 넘침 0 + OSM 타일 4/4
  전체 콘솔/페이지/요청 오류 0
"""
import json, os, sys
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'https://nowave1004.github.io/one-cut/'
SHOTS = sys.argv[2] if len(sys.argv) > 2 else '/workspace/downloads'
TAG = sys.argv[3] if len(sys.argv) > 3 else 'live'

res = {'base': BASE, 'checks': [], 'errors': {}, 'pass': 0, 'fail': 0, 'shots': {}}


def check(name, ok, detail=''):
    res['checks'].append({'name': name, 'ok': bool(ok), 'detail': detail})
    if ok:
        res['pass'] += 1
    else:
        res['fail'] += 1
    print(('PASS ' if ok else 'FAIL ') + name + ((' — ' + str(detail)) if detail else ''), flush=True)


def overlap(a, b, gap=0):
    """a, b: {l,t,r,b}. True when they intersect after shrinking b by gap."""
    return (a['l'] < b['r'] - gap and b['l'] < a['r'] - gap and
            a['t'] < b['b'] - gap and b['t'] < a['b'] - gap)


def elem_rect(page, sel):
    return page.evaluate("""(sel) => {
      const e = document.querySelector(sel); if (!e) return null;
      const r = e.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) return null;
      return {l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height};
    }""", sel)


def tut_geom(page):
    return page.evaluate("""() => {
      const r = document.getElementById('tutRing'); const b = document.getElementById('tutCoach');
      const rr = (r && !r.hidden) ? r.getBoundingClientRect() : null;
      const br = (b && !b.hidden) ? b.getBoundingClientRect() : null;
      return {
        ring: rr ? {l: rr.left, t: rr.top, r: rr.right, b: rr.bottom, w: rr.width, h: rr.height} : null,
        bar: br ? {l: br.left, t: br.top, r: br.right, b: br.bottom, h: br.height} : null,
        coach: (b && !b.hidden) ? b.innerText.replace(/\\n/g, ' | ') : '',
        barTop: b ? b.style.top : '', barBottom: b ? b.style.bottom : '',
        innerW: window.innerWidth, innerH: window.innerHeight,
        scrollW: document.documentElement.scrollWidth, bodyScrollW: document.body.scrollWidth
      };
    }""")


def wait_coach(page, needle, timeout=10000):
    page.wait_for_function(
        "(n) => { const b = document.getElementById('tutCoach'); return b && !b.hidden && b.innerText.indexOf(n) !== -1; }",
        arg=needle, timeout=timeout)
    page.wait_for_timeout(140)


def ring_on(page, sel, pad, label, timeout=2.5):
    """링이 타깃을 감싸고(여유 pad±3.5px) 코치 바가 타깃·링을 가리지 않는지 검사.
    시트 슬라이드 애니메이션 등으로 타깃이 움직이는 동안은 최대 timeout초까지 안정될 때까지 기다린다."""
    import time
    t0 = time.time()
    tgt = g = None
    while True:
        tgt = elem_rect(page, sel)
        g = tut_geom(page)
        if tgt is not None and g['ring'] is not None:
            r = g['ring']
            mx = max(abs((tgt['l'] - r['l']) - pad), abs((r['r'] - tgt['r']) - pad),
                     abs((tgt['t'] - r['t']) - pad), abs((r['b'] - tgt['b']) - pad))
            if mx <= 3.5:
                break
        if time.time() - t0 > timeout:
            break
        page.wait_for_timeout(120)
    ok_tgt = tgt is not None and g['ring'] is not None
    detail = {'target': tgt, 'ring': g['ring'], 'bar': g['bar']}
    if ok_tgt:
        r = g['ring']
        dl = abs((tgt['l'] - r['l']) - pad)
        dr = abs((r['r'] - tgt['r']) - pad)
        dt = abs((tgt['t'] - r['t']) - pad)
        db = abs((r['b'] - tgt['b']) - pad)
        ok_ring = max(dl, dr, dt, db) <= 3.5
        detail['ring_delta'] = [round(dl, 1), round(dr, 1), round(dt, 1), round(db, 1)]
    else:
        ok_ring = False
    ok_bar = True
    if g['bar'] is not None and tgt is not None:
        ok_bar = not overlap(g['bar'], tgt, gap=1) and not overlap(g['bar'], g['ring'] or tgt)
    ok_in = True
    if g['bar'] is not None:
        ok_in = g['bar']['l'] >= -0.5 and g['bar']['r'] <= g['innerW'] + 0.5 and g['bar']['t'] >= -0.5 and g['bar']['b'] <= g['innerH'] + 0.5
    check(label + ' — ring wraps target (pad %spx)' % pad, ok_tgt and ok_ring, detail)
    check(label + ' — coach bar does not cover target, stays in viewport', ok_bar and ok_in,
          {'bar': g['bar'], 'target': tgt, 'innerW': g['innerW'], 'innerH': g['innerH']})
    return g


def no_overflow(page, w, label):
    g = tut_geom(page)
    check(label + ' — zero horizontal overflow at %dpx' % w,
          g['scrollW'] <= w and g['bodyScrollW'] <= w, {'scrollW': g['scrollW'], 'bodyScrollW': g['bodyScrollW'], 'innerW': g['innerW']})


def map_tiles(page):
    return page.evaluate("""() => {
      const im = Array.from(document.querySelectorAll('img.leaflet-tile'));
      const loaded = im.filter(i => i.complete && i.naturalWidth > 0).length;
      return {tileCount: im.length, loaded: loaded, broken: im.length - loaded};
    }""")


def wait_tiles(page):
    try:
        page.wait_for_function("() => { const im = Array.from(document.querySelectorAll('img.leaflet-tile')); return im.length > 0 && im.some(i => i.complete && i.naturalWidth > 0); }", timeout=25000)
    except Exception as e:
        print('tile wait err', e, flush=True)


def lock_label_clear(page):
    """잠긴 핀의 🔒 배지가 핀 라벨(한글)과 겹치지 않는지 기하 검사."""
    return page.evaluate("""() => {
      const out = [];
      document.querySelectorAll('.dhk-pin.is-locked').forEach(pin => {
        const lock = pin.querySelector('.pin-lock'); const lab = pin.querySelector('.pin-label');
        if (!lock || !lab) return;
        const lr = lock.getBoundingClientRect(); const br = lab.getBoundingClientRect();
        const labelVisible = getComputedStyle(lab).display !== 'none' && br.width > 0;
        const hit = labelVisible && lr.width > 0 &&
          (lr.left < br.right && br.left < lr.right && lr.top < br.bottom && br.top < lr.bottom);
        out.push({spot: pin.getAttribute('data-spot'), lab: lab.textContent, hit: !!hit,
                  lock: [Math.round(lr.left), Math.round(lr.top), Math.round(lr.right), Math.round(lr.bottom)],
                  label: [Math.round(br.left), Math.round(br.top), Math.round(br.right), Math.round(br.bottom)]});
      });
      return out;
    }""")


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

    console_errors, page_errors, failed_reqs, bad_resps = [], [], [], []

    def new_ctx(viewport=(390, 844), preset_done=False):
        ctx = browser.new_context(
            viewport={'width': viewport[0], 'height': viewport[1]}, device_scale_factor=2,
            is_mobile=True, has_touch=True, locale='ko-KR', timezone_id='Asia/Seoul',
            user_agent='Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
        )
        if preset_done:
            ctx.add_init_script("try { localStorage.setItem('dhk2:tutDone', '1'); } catch (e) {}")
        page = ctx.new_page()
        page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: page_errors.append(str(e)))
        page.on('requestfailed', lambda r: failed_reqs.append({'url': r.url, 'err': (r.failure or '')}))
        page.on('response', lambda r: bad_resps.append({'url': r.url, 'status': r.status}) if r.status >= 400 else None)
        return ctx, page

    os.makedirs(SHOTS, exist_ok=True)

    # =====================================================================
    # PART A — 첫 방문: 웰컴 → 5단계 실탭 완주 → 완료 → 새로고침 → 재시작 → 건너뛰기
    # =====================================================================
    ctx, page = new_ctx()
    page.goto(BASE, wait_until='load', timeout=60000)
    page.wait_for_selector('.leaflet-container', timeout=20000)
    wait_tiles(page)
    page.wait_for_timeout(2100)

    welcome = page.evaluate("""() => {
      const root = document.getElementById('tutWelcomeRoot');
      const card = root ? root.querySelector('.tut-welcome-card') : null;
      return {visible: !!(root && !root.hidden && card), text: card ? card.innerText.replace(/\\n/g, ' | ') : '',
              buttons: card ? Array.from(card.querySelectorAll('[data-action]')).map(b => b.getAttribute('data-action')) : [],
              label: localStorage.getItem('dhk2:tutDone')};
    }""")
    check('first visit: welcome card visible (no dhk2:tutDone)',
          welcome['visible'] and '동네 한 컷 · 1분 체험' in welcome['text'] and '딱 5단계만 따라 눌러 보면 룰이 한 번에 익어요!' in welcome['text'] and
          welcome['buttons'] == ['tut-start', 'tut-skip'] and welcome['label'] is None, welcome)
    tiles0 = map_tiles(page)
    check('OSM tiles 4/4 loaded under welcome card', tiles0['tileCount'] >= 4 and tiles0['loaded'] == tiles0['tileCount'] and tiles0['broken'] == 0, tiles0)
    no_overflow(page, 390, 'tutorial welcome')
    shot_welcome = os.path.join(SHOTS, 'one-cut-tut-welcome.png')
    page.screenshot(path=shot_welcome)
    res['shots']['welcome'] = shot_welcome

    # 시작하기 → STEP 1/5
    page.locator('#tutWelcomeRoot [data-action="tut-start"]').click()
    wait_coach(page, 'STEP 1/5')
    g = tut_geom(page)
    check('시작하기 launches STEP 1/5 coach bar',
          'STEP 1/5' in g['coach'] and '잠긴 동네 구경해 보기' in g['coach'] and '안개 친 평산동은 잠겨 있지만 구경은 OK!' in g['coach'] and
          '건너뛰기' in g['coach'] and '다음' in g['coach'], g['coach'])
    page.wait_for_timeout(900)  # panTo 완료 대기
    ring_on(page, '.dhk-pin[data-spot="p1"] .pin-dot', 9, 'STEP 1/5 locked pin')
    shot_step1 = os.path.join(SHOTS, 'one-cut-tut-step1.png')
    page.screenshot(path=shot_step1)
    res['shots']['step1'] = shot_step1

    # 360×780 좁은 화면 점검 (STEP 1/5 상태)
    page.set_viewport_size({'width': 360, 'height': 780})
    page.wait_for_timeout(500)
    no_overflow(page, 360, 'tutorial step1 (360×780)')
    g360 = tut_geom(page)
    ok_bar360 = g360['bar'] is not None and g360['bar']['l'] >= -0.5 and g360['bar']['r'] <= 360.5 and g360['bar']['b'] <= 780.5
    tgt360 = elem_rect(page, '.dhk-pin[data-spot="p1"] .pin-dot')
    ok_bar360 = ok_bar360 and tgt360 is not None and not overlap(g360['bar'], tgt360, gap=1)
    check('tutorial coach bar fits 360×780 and avoids target', ok_bar360, {'bar': g360['bar'], 'target': tgt360})
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(500)

    # STEP 1: 잠긴 핀 탭 → 시트 안 잠금 배너 안내 → 닫기 → STEP 2/5 자동 진행
    page.locator('.dhk-pin[data-spot="p1"] .pin-dot').click(force=True)
    page.wait_for_selector('#sheetRoot .sheet', timeout=5000)
    wait_coach(page, '보이시죠?')
    ring_on(page, '#sheetRoot .lock-banner', 5, 'STEP 1/5 locked sheet banner')
    page.locator('#sheetRoot .sheet-close').click()
    wait_coach(page, 'STEP 2/5')
    g = tut_geom(page)
    check('STEP 1/5 → closing locked sheet advances to STEP 2/5',
          "우리 동네 '예언' 공감하기" in g['coach'] and '이제 열린 덕계동!' in g['coach'] and '외산공원' in g['coach'], g['coach'])
    page.wait_for_timeout(1000)  # auto-pan to d1
    ring_on(page, '.dhk-pin[data-spot="d1"] .pin-dot', 9, 'STEP 2/5 외산공원 pin')

    # STEP 2: d1 탭 → 공감 +1 → STEP 3/5 자동 진행
    page.locator('.dhk-pin[data-spot="d1"] .pin-dot').click(force=True)
    page.wait_for_selector('#sheetRoot [data-action="concede"]', timeout=5000)
    wait_coach(page, '공감 +1')
    ring_on(page, '#sheetRoot [data-action="concede"]', 5, 'STEP 2/5 공감 +1 button')
    page.locator('#sheetRoot [data-action="concede"]').click()
    wait_coach(page, 'STEP 3/5')
    g = tut_geom(page)
    check('STEP 2/5 → 공감 +1 opens quest and auto-advances to STEP 3/5',
          '콜럼버스 1등 직찍 (+50 XP)' in g['coach'] and '콜럼버스 도전 (+50 XP)' in g['coach'], g['coach'])
    ring_on(page, '#sheetRoot [data-action="open-columbus"]', 5, 'STEP 3/5 콜럼버스 도전 button')
    page.wait_for_timeout(2600)  # 토스트가 사라진 뒤 깔끔한 스크린샷
    ring_on(page, '#sheetRoot [data-action="open-columbus"]', 5, 'STEP 3/5 (clean screenshot state)')
    shot_step3 = os.path.join(SHOTS, 'one-cut-tut-step3.png')
    page.screenshot(path=shot_step3)
    res['shots']['step3'] = shot_step3

    # STEP 3: 콜럼버스 도전 → 샘플 → 등록 → +50 XP → STEP 4/5
    page.locator('#sheetRoot [data-action="open-columbus"]').click()
    page.wait_for_selector('#modalRoot .sample-btn', timeout=5000)
    wait_coach(page, '테스트 샘플')
    ring_on(page, '#modalRoot .sample-btn', 5, 'STEP 3/5 sample photo button')
    page.locator('#modalRoot .sample-btn').first.click()
    page.wait_for_timeout(400)
    wait_coach(page, '콜럼버스 등록 (+50 XP)')
    ring_on(page, '#modalRoot [data-action="confirm-photo"]', 5, 'STEP 3/5 confirm button')
    page.locator('#modalRoot [data-action="confirm-photo"]').click()
    wait_coach(page, 'STEP 4/5')
    xp1 = page.evaluate("() => window.__dhk.state.xp")
    g = tut_geom(page)
    check('STEP 3/5 → Columbus capture +50 XP → auto STEP 4/5',
          xp1 == 50 and '개척 직찍으로 Lv.2 달성!' in g['coach'] and '걷다가 발견한 곳을 바로 찍으면 개척자(+30 XP)!' in g['coach'], {'xp': xp1, 'coach': g['coach']})
    ring_on(page, '#tab-map [data-action="open-pioneer"]', 5, 'STEP 4/5 개척 직찍 button')

    # STEP 4: 개척 직찍 → 샘플 → 이름 → 등록 → Lv.2 모달 → 평산동 안개 걷기 → STEP 5/5
    page.locator('#tab-map [data-action="open-pioneer"]').click()
    page.wait_for_selector('#modalRoot .sample-btn', timeout=5000)
    wait_coach(page, '테스트 샘플')
    ring_on(page, '#modalRoot .sample-btn', 5, 'STEP 4/5 sample photo button')
    page.locator('#modalRoot .sample-btn').first.click()
    page.wait_for_timeout(500)
    wait_coach(page, '스팟 이름')
    ring_on(page, '#modalRoot #fTitle', 5, 'STEP 4/5 spot name input')
    page.locator('#modalRoot #fTitle').fill('덕계 테스트 스팟')
    page.wait_for_timeout(450)
    wait_coach(page, '개척자 등록 (+30 XP)')
    ring_on(page, '#modalRoot [data-action="confirm-photo"]', 5, 'STEP 4/5 confirm button')
    page.locator('#modalRoot [data-action="confirm-photo"]').click()
    page.wait_for_selector('#modalRoot .lvup-title', timeout=7000)
    wait_coach(page, '평산동 열기')
    xp2 = page.evaluate("() => window.__dhk.state.xp")
    lv2txt = page.locator('#modalRoot .lvup-title').text_content()
    check('STEP 4/5 → pioneer capture +30 XP → Lv.2 modal', xp2 == 80 and 'Lv.2' in lv2txt, {'xp': xp2, 'lv2': lv2txt})
    ring_on(page, '#modalRoot [data-action="unlock-zone"][data-zone="pyeongsan"]', 5, 'STEP 4/5 평산동 unlock button')
    page.locator('#modalRoot [data-action="unlock-zone"][data-zone="pyeongsan"]').click()
    page.wait_for_timeout(260)  # 링은 다음 안개 문구로 전환
    wait_coach(page, '안개가 걷히고 있어요')
    page.wait_for_timeout(1800)
    wait_coach(page, 'STEP 5/5')
    fog = page.evaluate("""() => ({classes: document.getElementById('map').className, unlocked: window.__dhk.state.unlocked.slice(), lockedPins: document.querySelectorAll('.dhk-pin.is-locked').length})""")
    g = tut_geom(page)
    check('STEP 4/5 → Lv.2 unlocks 평산동, fog lifts live → STEP 5/5',
          'locked-pyeongsan' not in fog['classes'] and 'pyeongsan' in fog['unlocked'] and fog['lockedPins'] == 3 and
          '나·루터 4컷 연동 확인' in g['coach'] and '방금 찍은 사진이 나·루터 대문 4컷에 자동 연결돼요' in g['coach'], {'fog': fog, 'coach': g['coach']})
    ring_on(page, '.tab-btn[data-tab="narouter"]', 5, 'STEP 5/5 나·루터 tab')

    # STEP 5: 나·루터 탭 → 완료 카드 → 자유롭게 둘러보기
    page.locator('.tab-btn[data-tab="narouter"]').click()
    page.wait_for_selector('#tutFinishRoot .tut-finish-card', timeout=5000)
    page.wait_for_timeout(350)
    fin = page.evaluate("""() => { const c = document.querySelector('#tutFinishRoot .tut-finish-card'); const cuts = document.getElementById('cutGrid');
      return {text: c ? c.innerText.replace(/\\n/g, ' | ') : '', buttons: c ? Array.from(c.querySelectorAll('[data-action]')).map(b => b.getAttribute('data-action')) : [],
              cuts: cuts ? cuts.querySelectorAll('.cut-card').length : 0, tabActive: document.getElementById('tab-narouter').classList.contains('is-active'),
              coachHidden: document.getElementById('tutCoach').hidden, ringHidden: document.getElementById('tutRing').hidden}; }""")
    check('STEP 5/5 → 나·루터 tab shows 🎉 튜토리얼 완료! card + 자유롭게 둘러보기',
          '튜토리얼 완료!' in fin['text'] and fin['buttons'] == ['tut-finish'] and fin['cuts'] == 4 and fin['tabActive'] and fin['coachHidden'] and fin['ringHidden'], fin)
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-tut-finish.png'))
    page.locator('#tutFinishRoot [data-action="tut-finish"]').click()
    page.wait_for_timeout(400)
    done = page.evaluate("""() => ({done: localStorage.getItem('dhk2:tutDone'), finHidden: document.getElementById('tutFinishRoot').hidden,
      active: window.__dhk.tut.active, coachHidden: document.getElementById('tutCoach').hidden, ringHidden: document.getElementById('tutRing').hidden})""")
    check('자유롭게 둘러보기 → saves dhk2:tutDone = 1, coach/ring/finish hidden',
          done['done'] == '1' and done['finHidden'] and not done['active'] and done['coachHidden'] and done['ringHidden'], done)

    # 새로고침 → 웰컴 다시 안 뜸
    page.reload(wait_until='load')
    page.wait_for_selector('.leaflet-container', timeout=20000)
    page.wait_for_timeout(1400)
    re1 = page.evaluate("""() => ({welcome: !document.getElementById('tutWelcomeRoot').hidden, coach: !document.getElementById('tutCoach').hidden,
      active: window.__dhk.tut.active, xp: window.__dhk.state.xp, unlocked: window.__dhk.state.unlocked.slice()})""")
    check('reload after completion → no welcome, state persists',
          not re1['welcome'] and not re1['coach'] and not re1['active'] and re1['xp'] == 80 and re1['unlocked'] == ['deokgye', 'pyeongsan'], re1)

    # '? 튜토리얼' 재시작(리플레이) — 완료 상태에서 적응형으로 다시 5단계 완주
    pill = page.evaluate("""() => { const b = document.querySelector('.topbar [data-action="tut-open"]'); if (!b) return null; const r = b.getBoundingClientRect(); return {text: b.innerText.trim(), l: r.left, r: r.right, t: r.top, b: r.bottom}; }""")
    check('? 튜토리얼 pill present in header (inside viewport)',
          pill is not None and '튜토리얼' in pill['text'] and pill['l'] >= 0 and pill['r'] <= 390, pill)
    page.locator('.topbar [data-action="tut-open"]').click()
    page.wait_for_selector('#tutWelcomeRoot .tut-welcome-card', timeout=4000)
    g = tut_geom(page)
    check('? 튜토리얼 replays welcome card cleanly', '동네 한 컷 · 1분 체험' in page.locator('#tutWelcomeRoot .tut-welcome-card').inner_text(), g['coach'])
    page.locator('#tutWelcomeRoot [data-action="tut-start"]').click()
    wait_coach(page, 'STEP 1/5')
    page.wait_for_timeout(900)
    g = tut_geom(page)
    check('replay STEP 1/5 adapts to locked 서창동 pin', '안개 친 서창동은' in g['coach'], g['coach'])
    ring_on(page, '.dhk-pin[data-spot="s1"] .pin-dot', 9, 'replay STEP 1/5 locked pin (서창)')
    page.locator('.dhk-pin[data-spot="s1"] .pin-dot').click(force=True)
    page.wait_for_selector('#sheetRoot .lock-banner', timeout=5000)
    wait_coach(page, '보이시죠?')
    page.locator('#sheetRoot .sheet-close').click()
    wait_coach(page, 'STEP 2/5')
    page.wait_for_timeout(900)
    g = tut_geom(page)
    check('replay STEP 2/5 adapts to open 징검다리 pin', '징검다리' in g['coach'], g['coach'])
    ring_on(page, '.dhk-pin[data-spot="d2"] .pin-dot', 9, 'replay STEP 2/5 open pin (징검다리)')
    page.locator('.dhk-pin[data-spot="d2"] .pin-dot').click(force=True)
    wait_coach(page, 'STEP 3/5')
    ring_on(page, '#sheetRoot [data-action="open-columbus"]', 5, 'replay STEP 3/5 콜럼버스 도전 button')
    page.locator('#sheetRoot [data-action="open-columbus"]').click()
    page.wait_for_selector('#modalRoot .sample-btn', timeout=5000)
    wait_coach(page, '테스트 샘플')
    page.locator('#modalRoot .sample-btn').first.click()
    page.wait_for_timeout(400)
    wait_coach(page, '콜럼버스 등록 (+50 XP)')
    page.locator('#modalRoot [data-action="confirm-photo"]').click()
    wait_coach(page, 'STEP 4/5')
    xp3 = page.evaluate("() => window.__dhk.state.xp")
    check('replay STEP 3/5 Columbus +50 XP (80 → 130) → STEP 4/5', xp3 == 130, xp3)
    ring_on(page, '#tab-map [data-action="open-pioneer"]', 5, 'replay STEP 4/5 개척 직찍 button')
    page.locator('#tab-map [data-action="open-pioneer"]').click()
    page.wait_for_selector('#modalRoot .sample-btn', timeout=5000)
    wait_coach(page, '테스트 샘플')
    page.locator('#modalRoot .sample-btn').first.click()
    page.wait_for_timeout(400)
    wait_coach(page, '스팟 이름')
    page.locator('#modalRoot #fTitle').fill('덕계 리플레이 스팟')
    page.wait_for_timeout(400)
    wait_coach(page, '개척자 등록 (+30 XP)')
    page.locator('#modalRoot [data-action="confirm-photo"]').click()
    wait_coach(page, 'STEP 5/5', timeout=8000)
    xp4 = page.evaluate("() => window.__dhk.state.xp")
    check('replay STEP 4/5 pioneer +30 XP (130 → 160) auto-advances to STEP 5/5', xp4 == 160, xp4)
    ring_on(page, '.tab-btn[data-tab="narouter"]', 5, 'replay STEP 5/5 나·루터 tab')
    page.locator('.tab-btn[data-tab="narouter"]').click()
    page.wait_for_selector('#tutFinishRoot .tut-finish-card', timeout=5000)
    page.locator('#tutFinishRoot [data-action="tut-finish"]').click()
    page.wait_for_timeout(300)
    check('replay finishes cleanly (완료 → 자유롭게 둘러보기)', page.evaluate("() => localStorage.getItem('dhk2:tutDone') === '1' && window.__dhk.tut.active === false"))

    # 코치 바 '건너뛰기' 동작
    page.locator('.topbar [data-action="tut-open"]').click()
    page.wait_for_selector('#tutWelcomeRoot .tut-welcome-card', timeout=4000)
    page.locator('#tutWelcomeRoot [data-action="tut-start"]').click()
    wait_coach(page, 'STEP 1/5')
    page.locator('#tutCoach [data-action="tut-skip"]').click()
    page.wait_for_timeout(400)
    sk = page.evaluate("""() => ({coachHidden: document.getElementById('tutCoach').hidden, ringHidden: document.getElementById('tutRing').hidden,
      active: window.__dhk.tut.active, done: localStorage.getItem('dhk2:tutDone'), tutStep: document.body.classList.contains('tut-step'),
      xp: window.__dhk.state.xp})""")
    check('건너뛰기 ends tutorial cleanly (no trap, state untouched)',
          sk['coachHidden'] and sk['ringHidden'] and not sk['active'] and sk['done'] == '1' and not sk['tutStep'] and sk['xp'] == 160, sk)
    page.reload(wait_until='load')
    page.wait_for_selector('.leaflet-container', timeout=20000)
    page.wait_for_timeout(1200)
    check('reload after 건너뛰기 → no welcome', page.evaluate("() => document.getElementById('tutWelcomeRoot').hidden && !window.__dhk.tut.active"))
    ctx.close()

    # =====================================================================
    # PART B — 첫 방문 웰컴 '건너뛰기'
    # =====================================================================
    ctxb, pageb = new_ctx()
    pageb.goto(BASE, wait_until='load', timeout=60000)
    pageb.wait_for_selector('.leaflet-container', timeout=20000)
    pageb.wait_for_selector('#tutWelcomeRoot .tut-welcome-card', timeout=8000)
    pageb.locator('#tutWelcomeRoot [data-action="tut-skip"]').click()
    pageb.wait_for_timeout(350)
    wb = pageb.evaluate("""() => ({welcomeHidden: document.getElementById('tutWelcomeRoot').hidden, coachHidden: document.getElementById('tutCoach').hidden,
      ringHidden: document.getElementById('tutRing').hidden, active: window.__dhk.tut.active, done: localStorage.getItem('dhk2:tutDone'),
      xp: window.__dhk.state.xp, pins: document.querySelectorAll('.dhk-pin').length})""")
    check('welcome 건너뛰기 hides welcome, saves dhk2:tutDone, keeps game state',
          wb['welcomeHidden'] and wb['coachHidden'] and wb['ringHidden'] and not wb['active'] and wb['done'] == '1' and wb['xp'] == 0 and wb['pins'] == 10, wb)
    pageb.reload(wait_until='load')
    pageb.wait_for_selector('.leaflet-container', timeout=20000)
    pageb.wait_for_timeout(1200)
    check('reload after welcome 건너뛰기 → no welcome', pageb.evaluate("() => document.getElementById('tutWelcomeRoot').hidden && !window.__dhk.tut.active"))
    # '다음 →' 안전밸브: 수동으로 다음 단계 진행
    pageb.locator('.topbar [data-action="tut-open"]').click()
    pageb.wait_for_selector('#tutWelcomeRoot .tut-welcome-card', timeout=4000)
    pageb.locator('#tutWelcomeRoot [data-action="tut-start"]').click()
    wait_coach(pageb, 'STEP 1/5')
    pageb.locator('#tutCoach [data-action="tut-next"]').click()
    wait_coach(pageb, 'STEP 2/5')
    check('다음 → safety valve advances manually (STEP 1/5 → 2/5)', 'STEP 2/5' in tut_geom(pageb)['coach'], tut_geom(pageb)['coach'])
    pageb.locator('#tutCoach [data-action="tut-skip"]').click()
    pageb.wait_for_timeout(300)
    check('다음 후 건너뛰기도 깔끔 종료', pageb.evaluate("() => document.getElementById('tutCoach').hidden && document.getElementById('tutRing').hidden && !window.__dhk.tut.active"))
    ctxb.close()

    # =====================================================================
    # PART C — 기존 핵심 메커니즘 회귀 (튜토리얼 완료 상태로 시작)
    # =====================================================================
    ctx, page = new_ctx(preset_done=True)
    page.goto(BASE, wait_until='load', timeout=60000)
    page.wait_for_selector('.leaflet-container', timeout=20000)
    wait_tiles(page)
    page.wait_for_timeout(2200)
    check('returning user (dhk2:tutDone=1) → no welcome card', page.evaluate("() => document.getElementById('tutWelcomeRoot').hidden && document.getElementById('tutCoach').hidden"))

    tiles = map_tiles(page)
    check('real map tiles loaded (OSM 4/4, complete && naturalWidth>0)', tiles['tileCount'] >= 4 and tiles['loaded'] == tiles['tileCount'] and tiles['broken'] == 0, tiles)
    res['tiles'] = tiles

    layout = page.evaluate("""() => ({
      innerWidth: window.innerWidth, scrollWidth: document.documentElement.scrollWidth,
      bodyScrollWidth: document.body.scrollWidth, innerHeight: window.innerHeight,
      mapRect: (() => { const r = document.getElementById('leafletMap').getBoundingClientRect(); return {w: Math.round(r.width), h: Math.round(r.height)}; })(),
      mapZoom: window.__dhk.map.getZoom(),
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
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-tut-map-fixed.png'))
    res['shots']['map_fixed'] = os.path.join(SHOTS, 'one-cut-tut-map-fixed.png')

    # 🔒 배지 ↔ 한글 라벨 겹침 0 (기하 검사)
    ll = lock_label_clear(page)
    hits = [x for x in ll if x['hit']]
    check('locked pin 🔒 badges do not overlap any Korean label (6 locked pins)', len(ll) == 6 and len(hits) == 0, {'checked': len(ll), 'hits': hits})
    # 360×780 좁은 화면: 넘침 0 + 헤더 튜토리얼 pill이 화면 안에
    page.set_viewport_size({'width': 360, 'height': 780})
    page.wait_for_timeout(500)
    lay360 = page.evaluate("""() => ({iw: window.innerWidth, sw: document.documentElement.scrollWidth, bsw: document.body.scrollWidth,
      pill: (() => { const b = document.querySelector('.topbar [data-action="tut-open"]'); const r = b.getBoundingClientRect(); return {l: r.left, r: r.right, t: r.top, b: r.bottom}; })(),
      topbar: (() => { const h = document.querySelector('.topbar'); return {sw: h.scrollWidth, cw: h.clientWidth}; })()})""")
    check('zero horizontal overflow at 360px, header ? 튜토리얼 pill inside viewport',
          lay360['sw'] <= 360 and lay360['bsw'] <= 360 and lay360['pill']['r'] <= 360 and lay360['pill']['l'] >= 0 and lay360['topbar']['sw'] <= lay360['topbar']['cw'], lay360)
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-map-360.png'))
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(500)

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
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-%s-spot.png' % TAG))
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
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-%s-unlocked.png' % TAG))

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
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-%s-narouter.png' % TAG))
    ctx.close()

    # 9. errors (every context)
    res['errors'] = {'console': console_errors, 'pageerror': page_errors, 'requestfailed': failed_reqs, 'bad_responses': bad_resps}
    check('0 console errors', len(console_errors) == 0, console_errors[:3])
    check('0 page errors', len(page_errors) == 0, page_errors[:3])
    check('0 failed requests', len(failed_reqs) == 0, failed_reqs[:3])
    check('0 HTTP >=400 responses', len(bad_resps) == 0, bad_resps[:3])

    browser.close()

res['total'] = res['pass'] + res['fail']
print('\nRESULT: %d/%d PASS, %d FAIL' % (res['pass'], res['total'], res['fail']))
out = os.path.join('/workspace/tmp/dhk', 'verify_%s.json' % TAG)
os.makedirs('/workspace/tmp/dhk', exist_ok=True)
with open(out, 'w', encoding='utf-8') as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print('saved', out)
sys.exit(0 if res['fail'] == 0 else 1)
