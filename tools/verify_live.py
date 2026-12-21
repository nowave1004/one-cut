#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""동네 한 컷 · 실제 지도 + 2라운드 감성 온보딩 모바일(390x844) 라이브/로컬 검증 스크립트.

  python3 tools/verify_live.py https://nowave1004.github.io/one-cut/ /workspace/downloads live

검증 범위
  A. 첫 방문 2라운드 감성 온보딩 (샌드박스 · 무저장)
     1) 로딩 스플래시(2.2초 자동 전환) → 2) 1라운드 콜럼버스 카메라(샘플 스트립 4종·셔터)
     → 3) 배경 사진 작성 시트 → 4) 콜럼버스 등록 완료! + 예언자 체험하기 →
     5) 2라운드 예언자 사진 불러오기/샘플 → 작성 → 예언자 등록 완료! → 깨끗한 지도에서 시작하기
     · 매 단계 스팟 10·XP 0·localStorage 무변경 확인, 완료 후 dhk2:obDone='1' + OSM 타일 4/4
     · 새로고침 후 스플래시 미노출, 헤더 '? 체험' 리플레이(탭 스킵·셔터·실제 파일 불러오기·건너뛰기)
  B. 기존 핵심 메커니즘 회귀 + 리플레이 진행 보존
     (잠긴 핀 구경, 공감 +1, 콜럼버스 +50, 개척 +30, Lv.2 안개, 출발 동네, 예언 꽂기, 나·루터 4컷,
      🔒 배지·라벨 겹침 0, 390×844·360×780 가로 넘침 0, 콘솔/페이지/요청 오류 0)
"""
import json, os, sys, time
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'https://nowave1004.github.io/one-cut/'
SHOTS = sys.argv[2] if len(sys.argv) > 2 else '/workspace/downloads'
TAG = sys.argv[3] if len(sys.argv) > 3 else 'live'

res = {'base': BASE, 'checks': [], 'errors': {}, 'pass': 0, 'fail': 0, 'shots': {}}

SAMPLE_FILES = {
    'park': 'assets/samples/sample-park-night.jpg',
    'mist': 'assets/samples/sample-stream-mist.jpg',
    'bridge': 'assets/samples/sample-overpass-sunset.jpg',
    'alley': 'assets/samples/sample-alley-night.jpg',
}
SAMPLE_LABELS = ['외산공원 야경', '징검다리 물안개', '육교 노을', '동네 골목길']


def src_tail(u, n=4):
    return '/'.join((u or '').split('/')[-n:])


def check(name, ok, detail=''):
    res['checks'].append({'name': name, 'ok': bool(ok), 'detail': detail})
    if ok:
        res['pass'] += 1
    else:
        res['fail'] += 1
    print(('PASS ' if ok else 'FAIL ') + name + ((' — ' + str(detail)[:400]) if detail != '' else ''), flush=True)


def overlap(a, b, gap=0):
    return (a['l'] < b['r'] - gap and b['l'] < a['r'] - gap and
            a['t'] < b['b'] - gap and b['t'] < a['b'] - gap)


def wait_step(page, step, timeout=8000):
    page.wait_for_selector('#obOverlay:not([hidden]) [data-ob-step="%s"]' % step, timeout=timeout)


def ob_step(page):
    return page.evaluate("""() => {
      const root = document.getElementById('obOverlay');
      if (!root || root.hidden) return {hidden: true, step: null, text: ''};
      const sc = root.querySelector('[data-ob-step]');
      return {hidden: false, step: sc ? sc.getAttribute('data-ob-step') : null,
              text: sc ? sc.innerText.replace(/\\n/g, ' | ') : ''};
    }""")


def ob_overflow(page, w, label):
    g = page.evaluate("""() => ({iw: window.innerWidth, sw: document.documentElement.scrollWidth,
      bsw: document.body.scrollWidth})""")
    check(label + ' — zero horizontal overflow at %dpx' % w, g['sw'] <= w and g['bsw'] <= w, g)


def ob_top_fit(page, w, label):
    g = page.evaluate("""() => {
      const top = document.querySelector('#obOverlay .ob-top');
      if (!top) return null;
      const r = Array.from(top.children).map(e => { const b = e.getBoundingClientRect(); return {c: e.className, l: b.left, r: b.right, t: b.top, b: b.bottom}; });
      return {kids: r, sw: top.scrollWidth, cw: top.clientWidth, iw: window.innerWidth};
    }""")
    ok = g is not None and g['sw'] <= g['cw'] + 0.5
    if ok:
        for k in g['kids']:
            if k['l'] < -0.5 or k['r'] > w + 0.5:
                ok = False
        for a, b in zip(g['kids'], g['kids'][1:]):
            if not (a['r'] <= b['l'] + 0.5):
                ok = False
    check(label + ' — top bar (step + 체험용 배지 + 건너뛰기) fits without overlap', ok, g)


def ob_top_full_fit(page, w, label, step_name):
    """← 이전 + step chip + 체험용 배지 + 건너뛰기: 4 items inside viewport, no overlap, no clipped text."""
    g = page.evaluate("""(w) => {
      const root = document.getElementById('obOverlay');
      if (!root || root.hidden) return null;
      const sc = root.querySelector('[data-ob-step]');
      const top = root.querySelector('.ob-top');
      const step = root.querySelector('.ob-step');
      const demo = root.querySelector('.ob-demo');
      if (!top || !sc || !step || !demo) return null;
      const kids = Array.from(top.children).map(e => { const b = e.getBoundingClientRect();
        return {c: e.className.split(' ')[0], txt: e.textContent, l: +b.left.toFixed(2), r: +b.right.toFixed(2), w: +b.width.toFixed(2), sw: e.scrollWidth, cw: e.clientWidth}; });
      let ok = top.scrollWidth <= top.clientWidth + 0.5;
      for (const k of kids) { if (k.l < -0.5 || k.r > w + 0.5) ok = false; if (k.sw > k.cw + 1) ok = false; }
      for (let i = 1; i < kids.length; i++) { if (kids[i-1].r > kids[i].l + 0.5) ok = false; }
      return {step: sc.getAttribute('data-ob-step'), ok, kids, names: kids.map(k => k.c), sw: top.scrollWidth, cw: top.clientWidth,
              iw: window.innerWidth,
              backText: (root.querySelector('.ob-back') || {}).textContent || null,
              stepInner: step.innerText.replace(/\\s+/g, ' ').trim(), stepText: step.textContent.replace(/\\s+/g, ' ').trim(),
              demoInner: demo.innerText.replace(/\\s+/g, ' ').trim(), demoText: demo.textContent.replace(/\\s+/g, ' ').trim()};
    }""", w)
    ok = (g is not None and g['ok'] and g['step'] == step_name and
          g['names'] == ['ob-back', 'ob-step', 'ob-demo', 'ob-skip'] and g['backText'].strip() == '← 이전')
    check(label + ' — ← 이전 + step chip + 체험용 + 건너뛰기: 0 overlap, 0 overflow, 0 clipped text at %dpx' % w, ok, g)
    return g


def ob_check_top_bar(page, step_name):
    """top bar fit on the current onboarding screen at 390×844 and 360×780, then restores 390×844."""
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(220)
    g390 = ob_top_full_fit(page, 390, '%s 390×844' % step_name, step_name)
    page.set_viewport_size({'width': 360, 'height': 780})
    page.wait_for_timeout(220)
    g360 = ob_top_full_fit(page, 360, '%s 360×780' % step_name, step_name)
    compact_ok = (g360 is not None and g360['stepInner'] in ('1/2 콜럼버스', '2/2 예언자') and g360['demoInner'] == '체험용' and
                  g360['stepText'] in ('1/2 · 🧭 콜럼버스 체험', '2/2 · 🔮 예언자 체험') and g360['demoText'] == '체험용 · 실제 저장 안 됨')
    check('%s 360×780 — compact visible copy (1/2 콜럼버스 · 체험용) keeps full text in DOM' % step_name, compact_ok,
          g360 if g360 else None)
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(220)
    return g390, g360


def ob_now(page):
    return page.evaluate("""() => {
      const root = document.getElementById('obOverlay');
      const sc = root && root.querySelector('[data-ob-step]');
      return {step: window.__dhk.ob.step, domStep: sc ? sc.getAttribute('data-ob-step') : null,
              hidden: !root || root.hidden, active: window.__dhk.ob.active, url: location.href,
              splashTimer: window.__dhk.ob.splashTimer === null ? null : 'set',
              hs: history.state, mark: window.__obDocMark || null,
              overlayHtml: root ? root.innerHTML.length : 0};
    }""")


def ob_state(page):
    return page.evaluate("""() => {
      const s = window.__dhk.state;
      return {open: !!document.getElementById('obOverlay') && !document.getElementById('obOverlay').hidden,
              done: localStorage.getItem('dhk2:obDone'), keys: Object.keys(localStorage).sort(),
              spots: s.spots.length, xp: s.xp, unlocked: s.unlocked.slice(),
              mySpots: s.spots.filter(x => x.myRole).length,
              pins: document.querySelectorAll('.dhk-pin').length,
              active: window.__dhk.ob.active, step: window.__dhk.ob.step};
    }""")


def ob_bg_check(page):
    return page.evaluate("""() => {
      const bg = document.querySelector('.ob-photo-bg');
      const img = document.querySelector('.ob-bg-img') || document.querySelector('.ob-photo-bg img');
      const scrim = document.querySelector('.ob-photo-scrim');
      if (!bg || !img) return null;
      const br = bg.getBoundingClientRect(); const ir = img.getBoundingClientRect();
      const cs = getComputedStyle(img); const ss = scrim ? getComputedStyle(scrim) : null;
      return {bg: {l: br.left, t: br.top, w: br.width, h: br.height},
              img: {l: ir.left, t: ir.top, w: ir.width, h: ir.height, src: img.src.slice(0, 64),
                    tail: img.src.split('/').slice(-4).join('/'),
                    naturalW: img.naturalWidth, naturalH: img.naturalHeight,
                    objectFit: cs.objectFit, filter: cs.filter, complete: img.complete},
              scrim: ss ? {bf: ss.backdropFilter || ss.webkitBackdropFilter || ''} : null,
              iw: window.innerWidth, ih: window.innerHeight};
    }""")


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
    return page.evaluate("""() => {
      const out = [];
      document.querySelectorAll('.dhk-pin.is-locked').forEach(pin => {
        const lock = pin.querySelector('.pin-lock'); const lab = pin.querySelector('.pin-label');
        if (!lock || !lab) return;
        const lr = lock.getBoundingClientRect(); const br = lab.getBoundingClientRect();
        const labelVisible = getComputedStyle(lab).display !== 'none' && br.width > 0;
        const hit = labelVisible && lr.width > 0 &&
          (lr.left < br.right && br.left < lr.right && lr.top < br.bottom && br.top < lr.bottom);
        out.push({spot: pin.getAttribute('data-spot'), lab: lab.textContent, hit: !!hit});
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

    console_errors, page_errors, failed_reqs, bad_resps, req_urls = [], [], [], [], []

    def new_ctx(viewport=(390, 844), preset_done=False):
        ctx = browser.new_context(
            viewport={'width': viewport[0], 'height': viewport[1]}, device_scale_factor=2,
            is_mobile=True, has_touch=True, locale='ko-KR', timezone_id='Asia/Seoul',
            user_agent='Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
        )
        if preset_done:
            ctx.add_init_script("try { localStorage.setItem('dhk2:obDone', '1'); } catch (e) {}")
        page = ctx.new_page()
        page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: page_errors.append(str(e)))
        page.on('request', lambda r: req_urls.append(r.url))
        page.on('requestfailed', lambda r: failed_reqs.append({'url': r.url, 'err': (r.failure or '')}))
        page.on('response', lambda r: bad_resps.append({'url': r.url, 'status': r.status}) if r.status >= 400 else None)
        return ctx, page

    os.makedirs(SHOTS, exist_ok=True)

    # =====================================================================
    # PART A — 첫 방문: 스플래시 → 1라운드 → 2라운드 → 깨끗한 지도 (무저장)
    # =====================================================================
    ctx, page = new_ctx()
    req_urls.clear()
    page.goto(BASE, wait_until='domcontentloaded', timeout=60000)
    page.wait_for_selector('#obOverlay:not([hidden]) .ob-splash', timeout=8000)
    t_splash = time.time()
    page.wait_for_timeout(120)

    sp = page.evaluate("""() => {
      const sc = document.querySelector('#obOverlay .ob-splash');
      const cs = getComputedStyle(sc);
      const bar = document.querySelector('.ob-splash-load i');
      const bs = bar ? getComputedStyle(bar) : null;
      return {text: sc.innerText.replace(/\\n/g, ' | '),
              bg: cs.backgroundImage,
              compass: (document.querySelector('.ob-compass') || {}).textContent || '',
              title: (document.querySelector('.ob-splash-title') || {}).textContent || '',
              tag: (document.querySelector('.ob-splash-tag') || {}).textContent || '',
              sub: (document.querySelector('.ob-splash-sub') || {}).textContent || '',
              hint: (document.querySelector('.ob-splash-hint') || {}).textContent || '',
              skip: (document.querySelector('.ob-splash .ob-splash-skip') || {}).textContent || '',
              barAnim: bs ? bs.animationName : '', barDur: bs ? bs.animationDuration : '',
              old: ['tutRing', 'tutCoach', 'tutWelcomeRoot', 'tutFinishRoot', 'tutOverlay'].map(id => !!document.getElementById(id)),
              oldPills: document.querySelectorAll('.tut-pill').length,
              obDone: localStorage.getItem('dhk2:obDone'), nKeys: Object.keys(localStorage).length};
    }""")
    check('first visit: full-screen splash shown, old tutorial DOM completely removed',
          all(not x for x in sp['old']) and sp['oldPills'] == 0 and sp['obDone'] is None and sp['nKeys'] == 0, sp)
    check('splash copy: 동네 한 컷 · 동네의 콜럼버스가 되어 보세요! · rotating subtitle · 탭해서 바로 시작 · 건너뛰기',
          sp['title'] == '동네 한 컷' and sp['tag'] == '동네의 콜럼버스가 되어 보세요!' and
          sp['sub'] == '광고 없는 진짜 우리 동네 순간 · 직찍으로 남기는 내 기록' and sp['hint'] == '탭해서 바로 시작' and
          sp['compass'].strip() == '🧭' and sp['skip'].strip() == '건너뛰기', sp)
    check('splash deep navy→midnight gradient + 2.2s progress bar animation',
          'rgb(31, 42, 68)' in sp['bg'] and 'rgb(19, 27, 46)' in sp['bg'] and 'obLoad' in sp['barAnim'] and sp['barDur'] in ('2.2s', '2.20s'), {'bg': sp['bg'][:160], 'anim': sp['barAnim'], 'dur': sp['barDur']})
    ob_overflow(page, 390, 'splash 390×844')
    shot_splash = os.path.join(SHOTS, 'one-cut-ob-splash.png')
    page.screenshot(path=shot_splash)
    res['shots']['splash'] = shot_splash
    check('splash consumes no real state writes (spots 10, xp 0, localStorage empty)',
          sp['nKeys'] == 0 and page.evaluate("() => window.__dhk.state.spots.length === 10 && window.__dhk.state.xp === 0 && window.__dhk.ob.splashTimer !== null"))

    # 자동 전환 (2.2초) — 아무 입력 없이 r1-camera로
    wait_step(page, 'r1-camera', timeout=6000)
    auto_elapsed = time.time() - t_splash
    check('splash auto-advances to Round 1 camera after ~2.2s (no input)',
          1.0 <= auto_elapsed <= 4.5 and page.evaluate("() => window.__dhk.ob.splashTimer === null"), {'elapsed': round(auto_elapsed, 2)})

    page.wait_for_timeout(250)
    cam = page.evaluate("""() => {
      const sc = document.querySelector('#obOverlay [data-ob-step="r1-camera"]');
      const samples = Array.from(document.querySelectorAll('.ob-sample')).map(b => ({
        key: b.dataset.key, label: b.querySelector('span').textContent,
        src: ((b.querySelector('img') || {}).src || '').split('/').slice(-4).join('/'),
        w: (b.querySelector('img') || {}).naturalWidth || 0, h: (b.querySelector('img') || {}).naturalHeight || 0,
        ok: !!(b.querySelector('img') && b.querySelector('img').complete && b.querySelector('img').naturalWidth >= 400)}));
      const vf = document.querySelector('.ob-vf-img');
      const video = document.getElementById('obVideo');
      const sh = document.querySelector('.ob-shutter'); const shr = sh ? sh.getBoundingClientRect() : null;
      return {text: sc.innerText.replace(/\\n/g, ' | '),
              stepTxt: document.querySelector('.ob-step').textContent,
              demo: document.querySelector('.ob-demo').textContent.trim(),
              samples, vfSrc: vf ? vf.src.split('/').slice(-4).join('/') : '', vfW: vf ? vf.naturalWidth : 0,
              vfOk: !!(vf && vf.complete && vf.naturalWidth >= 400),
              allImgs: (() => { const all = Array.from(document.images); return {total: all.length, broken: all.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.src.slice(-80))}; })(),
              videoHidden: video ? video.hidden : null,
              shutter: shr ? {l: shr.left, r: shr.right, t: shr.top, b: shr.bottom, w: shr.width} : null,
              link: (document.querySelector('.ob-link') || {}).textContent || '',
              guide: (document.querySelector('.ob-guide-tip') || {}).textContent || ''};
    }""")
    check('Round 1 camera: top bar 1/2 · 🧭 콜럼버스 체험 + 체험용 · 실제 저장 안 됨 + 건너뛰기',
          cam['stepTxt'] == '1/2 · 🧭 콜럼버스 체험' and cam['demo'] == '체험용 · 실제 저장 안 됨' and '건너뛰기' in cam['text'], {'step': cam['stepTxt'], 'demo': cam['demo']})
    check('Round 1 viewfinder: guide copy + real photo fallback assets/samples/sample-park-night.jpg (naturalWidth>=400)',
          cam['guide'] == '눈앞의 동네 순간을 담아 보세요' and cam['vfOk'] and cam['vfSrc'].endswith(SAMPLE_FILES['park']) and cam['vfW'] >= 400,
          {'guide': cam['guide'], 'vf': cam['vfSrc'], 'vfW': cam['vfW'], 'videoHidden': cam['videoHidden']})
    check('Round 1 sample photo strip: 4 photorealistic JPG samples (외산공원 야경 / 징검다리 물안개 / 육교 노을 / 동네 골목길, naturalWidth>=400)',
          [s['label'] for s in cam['samples']] == SAMPLE_LABELS and
          [s['key'] for s in cam['samples']] == ['park', 'mist', 'bridge', 'alley'] and
          all(s['src'].endswith(SAMPLE_FILES[s['key']]) and s['ok'] and s['w'] >= 400 for s in cam['samples']), cam['samples'])
    check('Round 1 camera: 0 broken images on page (all 4 sample JPGs complete && naturalWidth>=400)',
          cam['allImgs']['total'] >= 5 and len(cam['allImgs']['broken']) == 0, cam['allImgs'])
    check('Round 1: big white shutter button + 지도 먼저 둘러보기 link',
          cam['shutter'] is not None and 60 <= cam['shutter']['w'] <= 76 and cam['shutter']['b'] <= 844 and cam['link'] == '지도 먼저 둘러보기', cam['shutter'])
    check('Round 1: still zero state writes (spots 10, xp 0, obDone none)',
          page.evaluate("() => !localStorage.getItem('dhk2:obDone') && Object.keys(localStorage).length === 0 && window.__dhk.state.spots.length === 10 && window.__dhk.state.xp === 0"))
    ob_overflow(page, 390, 'Round 1 camera 390×844')
    shot_camera = os.path.join(SHOTS, 'one-cut-ob-camera.png')
    page.screenshot(path=shot_camera)
    res['shots']['camera'] = shot_camera
    if TAG == 'live':
        shot_real_camera = os.path.join(SHOTS, 'one-cut-real-camera.png')
        page.screenshot(path=shot_real_camera)
        res['shots']['real_camera'] = shot_real_camera

    # 360×780 좁은 화면 점검
    page.set_viewport_size({'width': 360, 'height': 780})
    page.wait_for_timeout(350)
    ob_overflow(page, 360, 'Round 1 camera 360×780')
    ob_top_fit(page, 360, 'Round 1 camera 360×780')
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(300)

    sample_srcs = page.evaluate("() => Object.fromEntries(Array.from(document.querySelectorAll('.ob-sample')).map(b => [b.dataset.key, b.querySelector('img').src]))")
    page.locator('.ob-sample[data-key="mist"]').click()
    wait_step(page, 'r1-compose', timeout=4000)
    page.wait_for_timeout(420)

    comp = page.evaluate("""() => {
      const sc = document.querySelector('#obOverlay [data-ob-step="r1-compose"]');
      const title = document.getElementById('obTitle'); const memo = document.getElementById('obMemo');
      const sheet = document.querySelector('.ob-sheet'); const sr = sheet ? sheet.getBoundingClientRect() : null;
      return {text: sc.innerText.replace(/\\n/g, ' | '), stepTxt: document.querySelector('.ob-step').textContent,
              demo: document.querySelector('.ob-demo').textContent.trim(),
              badge: (document.querySelector('.ob-role-badge') || {}).textContent || '',
              notSaved: (document.querySelector('.ob-not-saved') || {}).textContent || '',
              titleVal: title ? title.value : null, memoPh: memo ? memo.placeholder : null,
              submit: (document.querySelector('[data-action="ob-submit"]') || {}).textContent || '',
              back: (document.querySelector('.ob-textbtn') || {}).textContent || '',
              sheet: sr ? {l: sr.left, r: sr.right, t: sr.top, b: sr.bottom, w: sr.width, h: sr.height} : null};
    }""")
    bg = ob_bg_check(page)
    check('composer: selected photo fills FULL SCREEN background (inset 0, object-fit cover, same exact JPG sample assets/samples/sample-stream-mist.jpg)',
          bg is not None and bg['img']['objectFit'] == 'cover' and bg['img']['tail'].endswith(SAMPLE_FILES['mist']) and
          abs(bg['img']['l']) < 0.6 and abs(bg['img']['t']) < 0.6 and abs(bg['img']['w'] - 390) < 0.6 and abs(bg['img']['h'] - 844) < 0.6 and
          bg['img']['naturalW'] >= 400 and bg['img']['complete'], bg)
    check('composer: dark scrim + backdrop-filter blur(2px) over the photo',
          bg is not None and bg['scrim'] is not None and 'blur(2px)' in (bg['scrim']['bf'] or ''), bg['scrim'] if bg else None)
    check('composer: translucent sheet badge 🧭 콜럼버스(발견자) 체험 · 실제 저장 안 됨, editable place name prefilled 징검다리 물안개, 1-line memo placeholder, CTA 발견 등록해 보기 → / 다시 찍기',
          comp['badge'] == '🧭 콜럼버스(발견자) 체험' and comp['notSaved'] == '실제 저장 안 됨' and comp['titleVal'] == '징검다리 물안개' and
          comp['memoPh'] == '지금 본 순간을 한 줄로 남겨 보세요' and comp['submit'] == '발견 등록해 보기 →' and comp['back'] == '다시 찍기' and
          comp['stepTxt'] == '1/2 · 🧭 콜럼버스 체험' and comp['demo'] == '체험용 · 실제 저장 안 됨', comp)
    check('composer: floating sheet sits low over photo (photo clearly visible above, sheet inside viewport)',
          comp['sheet'] is not None and comp['sheet']['l'] >= 0 and comp['sheet']['r'] <= 390 and comp['sheet']['b'] <= 844 and comp['sheet']['t'] >= 280, comp['sheet'])
    check('composer: zero state writes (spots 10, xp 0, localStorage empty)',
          page.evaluate("() => Object.keys(localStorage).length === 0 && window.__dhk.state.spots.length === 10 && window.__dhk.state.xp === 0"))
    ob_overflow(page, 390, 'Round 1 composer 390×844')
    shot_composer = os.path.join(SHOTS, 'one-cut-ob-composer.png')
    page.screenshot(path=shot_composer)
    res['shots']['composer'] = shot_composer
    if TAG == 'live':
        shot_real_composer = os.path.join(SHOTS, 'one-cut-real-composer.png')
        page.screenshot(path=shot_real_composer)
        res['shots']['real_composer'] = shot_real_composer

    # 편집 가능 확인 후 등록
    page.locator('#obTitle').fill('징검다리 물안개 체험')
    page.locator('#obMemo').fill('새벽 물안개가 멋져요')
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r1-done', timeout=4000)
    page.wait_for_timeout(700)

    r1d = page.evaluate("""() => {
      const sc = document.querySelector('#obOverlay [data-ob-step="r1-done"]');
      const stamp = document.querySelector('.ob-stamp'); const card = document.querySelector('.ob-done-card');
      const ss = stamp ? getComputedStyle(stamp) : null; const cs = card ? getComputedStyle(card) : null;
      return {text: sc.innerText.replace(/\\n/g, ' | '), stepTxt: document.querySelector('.ob-step').textContent,
              demo: document.querySelector('.ob-demo').textContent.trim(),
              stamp: stamp ? stamp.textContent : '', stampAnim: ss ? ss.animationName : '',
              cardBg: cs ? cs.backgroundImage : '',
              icon: (document.querySelector('.ob-done-ico') || {}).textContent || '',
              title: (document.querySelector('.ob-done-title') || {}).textContent || '',
              body: (document.querySelector('.ob-done-body') || {}).textContent || '',
              note: (document.querySelector('.ob-done-note') || {}).textContent || '',
              prompt: (document.querySelector('.ob-prompt') || {}).textContent || '',
              primary: (document.querySelector('.ob-primary') || {}).textContent || '',
              secondary: (document.querySelector('.ob-secondary') || {}).textContent || ''};
    }""")
    bgd = ob_bg_check(page)
    check('Round 1 celebration: spring stamp 발견 완료! + 🧭 콜럼버스 등록 완료! + first discoverer copy + sandbox note',
          r1d['stamp'] == '발견 완료!' and 'obStampIn' in r1d['stampAnim'] and r1d['icon'].strip() == '🧭' and
          r1d['title'] == '콜럼버스 등록 완료!' and r1d['body'] == '이곳의 첫 발견자(콜럼버스)가 되셨어요!' and
          r1d['note'] == '체험용이라 실제 지도·DB에는 저장되지 않았어요.' and 'gradient' in r1d['cardBg'], r1d)
    check('Round 1 celebration: same photo gently blurred behind coral/gold card + prompt 그다음엔 예언자 등록을 알아볼까요? → 예언자 체험하기 → / 건너뛰고 지도 보기',
          bgd is not None and bgd['img']['tail'].endswith(SAMPLE_FILES['mist']) and 'blur' in (bgd['img']['filter'] or '') and
          bgd['img']['naturalW'] >= 400 and
          r1d['prompt'] == '그다음엔 예언자 등록을 알아볼까요?' and r1d['primary'] == '예언자 체험하기 →' and r1d['secondary'] == '건너뛰고 지도 보기' and
          '징검다리 물안개 체험' in r1d['text'] and '새벽 물안개가 멋져요' in r1d['text'], {'bg': bgd, 'prompt': r1d['prompt']})
    check('Round 1 celebration: zero state writes (spots 10, xp 0, localStorage empty)',
          page.evaluate("() => Object.keys(localStorage).length === 0 && window.__dhk.state.spots.length === 10 && window.__dhk.state.xp === 0 && window.__dhk.state.spots.every(s => !s.myRole)"))
    ob_overflow(page, 390, 'Round 1 celebration 390×844')
    shot_col = os.path.join(SHOTS, 'one-cut-ob-columbus-done.png')
    page.screenshot(path=shot_col)
    res['shots']['columbus_done'] = shot_col

    # 2라운드 진입
    page.locator('[data-action="ob-to-prophet"]').click()
    wait_step(page, 'r2-picker', timeout=4000)
    page.wait_for_timeout(300)

    pick = page.evaluate("""() => {
      const sc = document.querySelector('#obOverlay [data-ob-step="r2-picker"]');
      const fi = document.getElementById('obFileInput'); const lb = document.querySelector('label.ob-upload');
      const samples = Array.from(document.querySelectorAll('.ob-sample')).map(b => ({key: b.dataset.key, label: b.querySelector('span').textContent,
        src: ((b.querySelector('img') || {}).src || '').split('/').slice(-4).join('/'),
        w: (b.querySelector('img') || {}).naturalWidth || 0,
        ok: !!(b.querySelector('img') && b.querySelector('img').complete && b.querySelector('img').naturalWidth >= 400)}));
      const vf = document.querySelector('.ob-vf-img');
      return {text: sc.innerText.replace(/\\n/g, ' | '), stepTxt: document.querySelector('.ob-step').textContent,
              demo: document.querySelector('.ob-demo').textContent.trim(),
              guide: (document.querySelector('.ob-guide-tip') || {}).textContent || '',
              uploadLabel: lb ? lb.textContent : '', uploadFor: lb ? lb.getAttribute('for') : '',
              fileInput: fi ? {type: fi.type, accept: fi.accept} : null,
              samples, vfSrc: vf ? vf.src.split('/').slice(-4).join('/') : '', vfW: vf ? vf.naturalWidth : 0,
              vfOk: !!(vf && vf.complete && vf.naturalWidth >= 400), link: (document.querySelector('.ob-link') || {}).textContent || '',
              allImgs: (() => { const all = Array.from(document.images); return {total: all.length, broken: all.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.src.slice(-80))}; })()};
    }""")
    check('Round 2 picker: top bar 2/2 · 🔮 예언자 체험 + 체험용 · 실제 저장 안 됨 + 건너뛰기, guide copy',
          pick['stepTxt'] == '2/2 · 🔮 예언자 체험' and pick['demo'] == '체험용 · 실제 저장 안 됨' and
          pick['guide'] == '미리 찍어 둔 동네 사진을 불러와 찜해 보세요' and '건너뛰기' in pick['text'], pick)
    check('Round 2 picker: 📁 사진 불러오기 button wired to <input type="file" accept="image/*">',
          pick['uploadLabel'].strip() == '📁 사진 불러오기' and pick['uploadFor'] == 'obFileInput' and
          pick['fileInput'] is not None and pick['fileInput']['type'] == 'file' and 'image/*' in (pick['fileInput']['accept'] or ''), pick)
    check('Round 2 picker: same 4 photorealistic JPG sample strip + real alley backdrop assets/samples/sample-alley-night.jpg',
          [s['label'] for s in pick['samples']] == SAMPLE_LABELS and
          all(s['src'].endswith(SAMPLE_FILES[s['key']]) and s['ok'] and s['w'] >= 400 for s in pick['samples']) and
          pick['vfOk'] and pick['vfSrc'].endswith(SAMPLE_FILES['alley']) and pick['vfW'] >= 400 and
          pick['link'] == '지도 먼저 둘러보기' and len(pick['allImgs']['broken']) == 0, {'samples': pick['samples'], 'vf': pick['vfSrc'], 'imgs': pick['allImgs']})
    check('Round 2 picker: zero state writes (spots 10, xp 0, localStorage empty)',
          page.evaluate("() => Object.keys(localStorage).length === 0 && window.__dhk.state.spots.length === 10 && window.__dhk.state.xp === 0"))
    ob_overflow(page, 390, 'Round 2 picker 390×844')
    shot_pick = os.path.join(SHOTS, 'one-cut-ob-prophet-picker.png')
    page.screenshot(path=shot_pick)
    res['shots']['prophet_picker'] = shot_pick
    if TAG == 'live':
        shot_real_prophet = os.path.join(SHOTS, 'one-cut-real-prophet.png')
        page.screenshot(path=shot_real_prophet)
        res['shots']['real_prophet'] = shot_real_prophet

    page.set_viewport_size({'width': 360, 'height': 780})
    page.wait_for_timeout(350)
    ob_overflow(page, 360, 'Round 2 picker 360×780')
    ob_top_fit(page, 360, 'Round 2 picker 360×780')
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(300)

    # 2라운드 샘플 선택 → 작성 → 완료
    page.locator('.ob-sample[data-key="bridge"]').click()
    wait_step(page, 'r2-compose', timeout=4000)
    page.wait_for_timeout(420)
    comp2 = page.evaluate("""() => {
      const sc = document.querySelector('#obOverlay [data-ob-step="r2-compose"]');
      return {text: sc.innerText.replace(/\\n/g, ' | '),
              badge: (document.querySelector('.ob-role-badge') || {}).textContent || '',
              notSaved: (document.querySelector('.ob-not-saved') || {}).textContent || '',
              titleVal: (document.getElementById('obTitle') || {}).value || '',
              submit: (document.querySelector('[data-action="ob-submit"]') || {}).textContent || '',
              stepTxt: document.querySelector('.ob-step').textContent};
    }""")
    bg2 = ob_bg_check(page)
    check('Round 2 composer: identical full-screen photo background (assets/samples/sample-overpass-sunset.jpg) + 🔮 예언자(찜) 체험 badge + 예언 등록해 보기 →',
          bg2 is not None and bg2['img']['objectFit'] == 'cover' and bg2['img']['tail'].endswith(SAMPLE_FILES['bridge']) and
          abs(bg2['img']['w'] - 390) < 0.6 and abs(bg2['img']['h'] - 844) < 0.6 and bg2['img']['naturalW'] >= 400 and
          comp2['badge'] == '🔮 예언자(찜) 체험' and comp2['notSaved'] == '실제 저장 안 됨' and comp2['titleVal'] == '육교 노을' and
          comp2['submit'] == '예언 등록해 보기 →' and comp2['stepTxt'] == '2/2 · 🔮 예언자 체험' and '다시 고르기' in comp2['text'], comp2)
    page.locator('#obMemo').fill('노을이 예뻐 보여요')
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r2-done', timeout=4000)
    page.wait_for_timeout(700)
    r2d = page.evaluate("""() => {
      const sc = document.querySelector('#obOverlay [data-ob-step="r2-done"]');
      return {text: sc.innerText.replace(/\\n/g, ' | '), stamp: (document.querySelector('.ob-stamp') || {}).textContent || '',
              icon: (document.querySelector('.ob-done-ico') || {}).textContent || '',
              title: (document.querySelector('.ob-done-title') || {}).textContent || '',
              body: (document.querySelector('.ob-done-body') || {}).textContent || '',
              note: (document.querySelector('.ob-done-note') || {}).textContent || '',
              primary: (document.querySelector('.ob-primary') || {}).textContent || '',
              stepTxt: document.querySelector('.ob-step').textContent};
    }""")
    check('Round 2 celebration: 🔮 예언자 등록 완료! + 아직 안 가 본 곳… + sandbox note + 깨끗한 지도에서 시작하기 →',
          r2d['title'] == '예언자 등록 완료!' and r2d['icon'].strip() == '🔮' and r2d['stamp'] == '찜 완료!' and
          r2d['body'] == '아직 안 가 본 곳, 궁금한 장소를 먼저 찜하셨어요!' and r2d['note'] == '체험용이라 실제 지도·DB에는 저장되지 않았어요.' and
          r2d['primary'] == '깨끗한 지도에서 시작하기 →' and r2d['stepTxt'] == '2/2 · 🔮 예언자 체험', r2d)
    check('Round 2 celebration: still zero state writes before finishing (spots 10, xp 0, localStorage empty)',
          page.evaluate("() => Object.keys(localStorage).length === 0 && window.__dhk.state.spots.length === 10 && window.__dhk.state.xp === 0 && window.__dhk.state.spots.every(s => !s.myRole)"))
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-ob-prophet-done.png'))

    # 완료 → 깨끗한 지도
    page.locator('[data-action="ob-finish"]').click()
    page.wait_for_function("() => document.getElementById('obOverlay').hidden === true", timeout=4000)
    page.wait_for_selector('.leaflet-container', timeout=20000)
    wait_tiles(page)
    page.wait_for_timeout(700)
    after = page.evaluate("""() => {
      const s = window.__dhk.state;
      const ids = s.spots.map(x => x.id).sort().join(',');
      const toast = document.getElementById('toastRoot');
      return {done: localStorage.getItem('dhk2:obDone'), keys: Object.keys(localStorage).sort(),
              spots: s.spots.length, ids, xp: s.xp, unlocked: s.unlocked.slice(), starter: s.starter,
              mySpots: s.spots.filter(x => x.myRole).length, photoData: s.spots.filter(x => x.photoData).length,
              bad: Object.values(s.badges).filter(Boolean).length, boosterUntil: s.boosterUntil,
              pins: document.querySelectorAll('.dhk-pin').length, lockedPins: document.querySelectorAll('.dhk-pin.is-locked').length,
              minePins: document.querySelectorAll('.dhk-pin.is-mine').length,
              mapCls: document.getElementById('map').className,
              overlayHidden: document.getElementById('obOverlay').hidden, overlayHtml: document.getElementById('obOverlay').innerHTML.length,
              obLock: document.body.classList.contains('ob-lock'),
              active: window.__dhk.ob.active, stream: window.__dhk.ob.stream,
              toast: toast.innerText, toastShow: toast.classList.contains('show'),
              spotsLS: localStorage.getItem('dhk2:spots'), xpLS: localStorage.getItem('dhk2:xp'),
              sw: document.documentElement.scrollWidth};
    }""")
    tiles = map_tiles(page)
    check('깨끗한 지도에서 시작하기 → closes #obOverlay, saves dhk2:obDone=1, ONLY that key in localStorage',
          after['done'] == '1' and after['keys'] == ['dhk2:obDone'] and after['overlayHidden'] and after['overlayHtml'] == 0 and
          after['obLock'] is False and after['active'] is False and after['stream'] is None and
          after['spotsLS'] is None and after['xpLS'] is None, after)
    check('ZERO JUNK DATA: spots.length === 10 (V2 seed ids w01~w10), xp === 0, no myRole/photoData, badges off, 덕계동 only',
          after['spots'] == 10 and after['ids'] == 'w01,w02,w03,w04,w05,w06,w07,w08,w09,w10' and after['xp'] == 0 and after['mySpots'] == 0 and
          after['photoData'] == 0 and after['bad'] == 0 and after['boosterUntil'] == 0 and after['unlocked'] == ['deokgye'] and after['starter'] == 'deokgye', after)
    check('clean real map render: 10 pins, 5 locked, no mine pins, 덕계 open / 평산·서창 locked, 390px no overflow',
          after['pins'] == 10 and after['lockedPins'] == 5 and after['minePins'] == 0 and
          'locked-deokgye' not in after['mapCls'] and 'locked-pyeongsan' in after['mapCls'] and 'locked-seochang' in after['mapCls'] and after['sw'] <= 390, after)
    check('OSM tiles 4/4 loaded after entering clean map', tiles['tileCount'] >= 4 and tiles['loaded'] == tiles['tileCount'] and tiles['broken'] == 0, tiles)
    check('warm toast: 🎉 체험 완료! 이제 진짜 첫 한 컷을 남겨 보세요!',
          '🎉 체험 완료! 이제 진짜 첫 한 컷을 남겨 보세요!' in after['toast'] and after['toastShow'], after['toast'])
    res['tiles'] = tiles
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-ob-clean-map.png'))

    # 새로고침 → 스플래시 미노출
    page.reload(wait_until='domcontentloaded')
    page.wait_for_selector('.leaflet-container', timeout=20000)
    wait_tiles(page)
    page.wait_for_timeout(1400)  # boot 250ms + 여유
    re1 = ob_state(page)
    check('reload after completion → splash does NOT re-appear, clean state persists',
          re1['open'] is False and re1['active'] is False and re1['step'] == 'idle' and re1['done'] == '1' and re1['spots'] == 10 and re1['xp'] == 0 and re1['pins'] == 10, re1)

    # ---- 헤더 '? 체험' 리플레이 ----
    pill = page.evaluate("""() => { const b = document.querySelector('.topbar [data-action="ob-open"]'); if (!b) return null;
      const r = b.getBoundingClientRect(); return {text: b.innerText.replace(/\\s+/g, ' ').trim(), l: r.left, r: r.right, t: r.top, b: r.bottom, h: r.height}; }""")
    check('header ? 체험 pill present and inside viewport', pill is not None and pill['text'] == '? 체험' and pill['l'] >= 0 and pill['r'] <= 390 and pill['h'] >= 30, pill)

    page.locator('.topbar [data-action="ob-open"]').click()
    wait_step(page, 'splash', timeout=3000)
    page.wait_for_timeout(150)
    check('? 체험 replays onboarding from Screen 1 splash', '동네의 콜럼버스가 되어 보세요!' in ob_step(page)['text'])
    t_tap = time.time()
    page.locator('.ob-splash').click(position={'x': 30, 'y': 320})
    wait_step(page, 'r1-camera', timeout=1200)
    tap_elapsed = time.time() - t_tap
    check('tap anywhere on splash skips immediately to Round 1 camera (<1.2s, not waiting 2.2s timer)',
          tap_elapsed < 1.2 and page.evaluate("() => window.__dhk.ob.splashTimer === null"), {'elapsed': round(tap_elapsed, 2)})
    page.wait_for_timeout(250)
    page.locator('.ob-link[data-action="ob-skip"]').click()
    page.wait_for_function("() => document.getElementById('obOverlay').hidden === true", timeout=3000)
    page.wait_for_timeout(300)
    sk1 = ob_state(page)
    check('지도 먼저 둘러보기 → exits cleanly to real map (obDone stays 1, spots 10, xp 0, no overlay)',
          sk1['open'] is False and sk1['done'] == '1' and sk1['spots'] == 10 and sk1['xp'] == 0 and sk1['pins'] == 10 and sk1['active'] is False, sk1)

    # 리플레이 #2: 스플래시 건너뛰기 → 셔터 → R1 완료 → R2 사진 불러오기(실제 파일) → 완료
    page.locator('.topbar [data-action="ob-open"]').click()
    wait_step(page, 'splash', timeout=3000)
    page.locator('.ob-splash-skip').click()
    wait_step(page, 'r1-camera', timeout=1500)
    page.wait_for_timeout(200)
    page.locator('.ob-shutter').click()
    wait_step(page, 'r1-compose', timeout=3000)
    page.wait_for_timeout(350)
    sh = page.evaluate("""() => ({title: (document.getElementById('obTitle') || {}).value || '',
      badge: (document.querySelector('.ob-role-badge') || {}).textContent || ''})""")
    shbg = ob_bg_check(page)
    check('replay: splash 건너뛰기 + big white shutter → composer with default photo assets/samples/sample-park-night.jpg & place name 우리 동네 숨은 명소',
          sh['title'] == '우리 동네 숨은 명소' and sh['badge'] == '🧭 콜럼버스(발견자) 체험' and shbg is not None and
          shbg['img']['tail'].endswith(SAMPLE_FILES['park']) and shbg['img']['objectFit'] == 'cover' and shbg['img']['naturalW'] >= 400, sh)
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r1-done', timeout=3000)
    page.locator('[data-action="ob-to-prophet"]').click()
    wait_step(page, 'r2-picker', timeout=3000)
    page.wait_for_timeout(200)
    upload_file = shot_splash
    page.set_input_files('#obFileInput', upload_file)
    wait_step(page, 'r2-compose', timeout=6000)
    page.wait_for_timeout(450)
    up = page.evaluate("""() => ({title: (document.getElementById('obTitle') || {}).value || '',
      badge: (document.querySelector('.ob-role-badge') || {}).textContent || ''})""")
    upbg = ob_bg_check(page)
    check('replay: Round 2 📁 사진 불러오기 with real gallery file → picked photo becomes full-screen composer background (data:image/jpeg)',
          up['title'] == '우리 동네 숨은 명소' and up['badge'] == '🔮 예언자(찜) 체험' and upbg is not None and
          upbg['img']['src'].startswith('data:image/jpeg') and upbg['img']['naturalW'] > 0 and upbg['img']['objectFit'] == 'cover' and
          abs(upbg['img']['w'] - 390) < 0.6 and abs(upbg['img']['h'] - 844) < 0.6, {'up': up, 'bg': upbg})
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r2-done', timeout=3000)
    page.locator('[data-action="ob-finish"]').click()
    page.wait_for_function("() => document.getElementById('obOverlay').hidden === true", timeout=3000)
    page.wait_for_timeout(300)
    sk2 = ob_state(page)
    check('replay: gallery upload → finish returns to clean map with state untouched (spots 10, xp 0, obDone 1)',
          sk2['open'] is False and sk2['done'] == '1' and sk2['spots'] == 10 and sk2['xp'] == 0 and sk2['pins'] == 10 and sk2['mySpots'] == 0, sk2)

    # 리플레이 #3: 라운드 중 상단 건너뛰기
    page.locator('.topbar [data-action="ob-open"]').click()
    wait_step(page, 'splash', timeout=3000)
    page.locator('.ob-splash').click(position={'x': 30, 'y': 320})
    wait_step(page, 'r1-camera', timeout=1200)
    page.wait_for_timeout(200)
    page.locator('.ob-top .ob-skip').click()
    page.wait_for_function("() => document.getElementById('obOverlay').hidden === true", timeout=3000)
    page.wait_for_timeout(250)
    sk3 = ob_state(page)
    check('replay: top-bar 건너뛰기 exits mid-round cleanly (no trap, state untouched)',
          sk3['open'] is False and sk3['done'] == '1' and sk3['spots'] == 10 and sk3['xp'] == 0 and sk3['active'] is False, sk3)

    # =====================================================================
    # PART A-back — '← 이전' 버튼(모든 단계) + Android 하드웨어/제스처 Back (popstate)
    # =====================================================================
    base_url_before = page.url
    page.evaluate("() => { window.__obDocMark = 'same-doc'; }")
    page.locator('.topbar [data-action="ob-open"]').click()
    wait_step(page, 'splash', timeout=3000)
    page.wait_for_timeout(150)
    splash_back = page.evaluate("() => document.querySelectorAll('#obOverlay [data-action=\"ob-back\"]').length")
    check('Splash (Screen 1): no ← 이전 button', splash_back == 0, splash_back)
    page.locator('.ob-splash-skip').click()
    wait_step(page, 'r1-camera', timeout=1500)
    page.wait_for_timeout(200)

    # --- ① Round 1 camera: top bar 390/360 + ← 이전 → paused Splash ---
    ob_check_top_bar(page, 'r1-camera')
    shot_back = os.path.join(SHOTS, 'one-cut-ob-back-btn.png')
    page.screenshot(path=shot_back)
    res['shots']['back_btn'] = shot_back
    page.locator('#obOverlay .ob-back').click()
    wait_step(page, 'splash', timeout=2000)
    page.wait_for_timeout(120)
    sb = ob_now(page)
    sb_paused = page.evaluate("() => !!document.querySelector('#obOverlay .ob-splash.is-paused') && document.querySelectorAll('#obOverlay .ob-back').length === 0")
    check('← 이전 at Round 1 camera → Splash with auto-timer paused (splashTimer null, is-paused, no ← 이전)',
          sb['step'] == 'splash' and sb['domStep'] == 'splash' and sb['splashTimer'] is None and sb_paused, sb)
    page.wait_for_timeout(2500)
    still = ob_now(page)
    check('paused Splash does NOT auto-jump forward after 2.5s (stays on splash until tap)', still['step'] == 'splash', still)
    page.locator('.ob-splash').click(position={'x': 30, 'y': 320})
    wait_step(page, 'r1-camera', timeout=1500)
    page.wait_for_timeout(200)
    check('tap on paused Splash → Round 1 camera again', ob_now(page)['step'] == 'r1-camera', ob_now(page))

    # --- ② Round 1 composer: top bar + ← 이전 → camera (다시 찍기 kept) ---
    page.locator('.ob-sample[data-key="mist"]').click()
    wait_step(page, 'r1-compose', timeout=3000)
    page.wait_for_timeout(200)
    comp_back = page.evaluate("() => ({back: (document.querySelector('#obOverlay .ob-back')||{}).textContent, retake: (document.querySelector('#obOverlay .ob-textbtn')||{}).textContent})")
    check('Round 1 composer: ← 이전 in top bar + 다시 찍기 kept', comp_back['back'] is not None and comp_back['back'].strip() == '← 이전' and comp_back['retake'] == '다시 찍기', comp_back)
    ob_check_top_bar(page, 'r1-compose')
    page.locator('#obOverlay .ob-back').click()
    wait_step(page, 'r1-camera', timeout=2000)
    page.wait_for_timeout(150)
    check('← 이전 at Round 1 composer → Round 1 camera', ob_now(page)['step'] == 'r1-camera', ob_now(page))
    page.locator('#obOverlay .ob-back').click()
    wait_step(page, 'splash', timeout=2000)
    page.wait_for_timeout(120)
    n_s = ob_now(page)
    check('← 이전 at Round 1 camera again → paused Splash', n_s['step'] == 'splash' and n_s['splashTimer'] is None, n_s)
    page.locator('.ob-splash').click(position={'x': 30, 'y': 320})
    wait_step(page, 'r1-camera', timeout=1500)
    page.wait_for_timeout(150)

    # --- ③ Round 1 done: top bar + ← 이전 체인 (done1 → composer1 → camera → splash) ---
    page.locator('.ob-sample[data-key="park"]').click()
    wait_step(page, 'r1-compose', timeout=3000)
    page.locator('#obTitle').fill('뒤로가기 발견')
    page.locator('#obMemo').fill('뒤로가기 메모')
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r1-done', timeout=3000)
    page.wait_for_timeout(500)
    ob_check_top_bar(page, 'r1-done')
    page.locator('#obOverlay .ob-back').click()
    wait_step(page, 'r1-compose', timeout=2000)
    page.wait_for_timeout(200)
    kept1 = page.evaluate("() => ({title: (document.getElementById('obTitle')||{}).value, memo: (document.getElementById('obMemo')||{}).value})")
    check('← 이전 at Round 1 celebration → Round 1 composer with typed title/memo kept',
          kept1['title'] == '뒤로가기 발견' and kept1['memo'] == '뒤로가기 메모' and ob_now(page)['step'] == 'r1-compose', kept1)
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r1-done', timeout=3000)
    page.wait_for_timeout(400)
    page.locator('[data-action="ob-to-prophet"]').click()
    wait_step(page, 'r2-picker', timeout=3000)
    page.wait_for_timeout(200)
    ob_check_top_bar(page, 'r2-picker')
    page.locator('#obOverlay .ob-back').click()
    wait_step(page, 'r1-done', timeout=2000)
    page.wait_for_timeout(450)
    restored = page.evaluate("""() => ({text: document.querySelector('#obOverlay [data-ob-step="r1-done"]').innerText.replace(/\\n/g, ' | '), step: window.__dhk.ob.step})""")
    rgbg = ob_bg_check(page) or {}
    check('← 이전 at Round 2 picker → Round 1 celebration with round-1 photo & preview restored',
          restored['step'] == 'r1-done' and '뒤로가기 발견' in restored['text'] and '뒤로가기 메모' in restored['text'] and
          (rgbg.get('img') or {}).get('tail', '').endswith(SAMPLE_FILES['park']), {'restored': restored, 'bg': rgbg})
    page.locator('#obOverlay .ob-back').click()
    wait_step(page, 'r1-compose', timeout=2000)
    page.wait_for_timeout(200)
    r1c_val = page.evaluate("() => (document.getElementById('obTitle')||{}).value")
    check('← 이전 at Round 1 celebration → Round 1 composer (round-1 typed title kept)',
          ob_now(page)['step'] == 'r1-compose' and r1c_val == '뒤로가기 발견', r1c_val)
    page.locator('#obOverlay .ob-back').click()
    wait_step(page, 'r1-camera', timeout=2000)
    page.wait_for_timeout(150)
    check('← 이전 at Round 1 composer → Round 1 camera', ob_now(page)['step'] == 'r1-camera', ob_now(page))
    page.locator('#obOverlay .ob-back').click()
    wait_step(page, 'splash', timeout=2000)
    page.wait_for_timeout(120)
    n_s2 = ob_now(page)
    check('← 이전 at Round 1 camera → paused Splash', n_s2['step'] == 'splash' and n_s2['splashTimer'] is None, n_s2)
    page.locator('.ob-splash').click(position={'x': 30, 'y': 320})
    wait_step(page, 'r1-camera', timeout=1500)
    page.wait_for_timeout(150)

    # --- ④ Round 2 composer/done top bar + full ← 이전 chain (done2 → composer2 → picker2 → done1 → composer1 → camera → splash) ---
    page.locator('.ob-sample[data-key="park"]').click()
    wait_step(page, 'r1-compose', timeout=3000)
    page.locator('#obTitle').fill('R1 제목')
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r1-done', timeout=3000)
    page.wait_for_timeout(300)
    page.locator('[data-action="ob-to-prophet"]').click()
    wait_step(page, 'r2-picker', timeout=3000)
    page.wait_for_timeout(150)
    page.locator('.ob-sample[data-key="bridge"]').click()
    wait_step(page, 'r2-compose', timeout=3000)
    page.wait_for_timeout(200)
    repick = page.evaluate("() => ({back: (document.querySelector('#obOverlay .ob-back')||{}).textContent, repick: (document.querySelector('#obOverlay .ob-textbtn')||{}).textContent})")
    check('Round 2 composer: ← 이전 in top bar + 다시 고르기 kept', repick['back'] is not None and repick['back'].strip() == '← 이전' and repick['repick'] == '다시 고르기', repick)
    ob_check_top_bar(page, 'r2-compose')
    page.locator('#obTitle').fill('R2 제목')
    page.locator('#obMemo').fill('R2 메모')
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r2-done', timeout=3000)
    page.wait_for_timeout(500)
    ob_check_top_bar(page, 'r2-done')
    expect_chain = [
        ('r2-compose', '← 이전 at Round 2 celebration → Round 2 composer (typed R2 title/memo kept)'),
        ('r2-picker', '← 이전 at Round 2 composer → Round 2 picker'),
        ('r1-done', '← 이전 at Round 2 picker → Round 1 celebration (round-1 preview R1 제목 restored)'),
        ('r1-compose', '← 이전 at Round 1 celebration → Round 1 composer (R1 제목 kept)'),
        ('r1-camera', '← 이전 at Round 1 composer → Round 1 camera'),
        ('splash', '← 이전 at Round 1 camera → paused Splash (auto-timer paused)'),
    ]
    for exp_step, desc in expect_chain:
        page.locator('#obOverlay .ob-back').click()
        wait_step(page, exp_step, timeout=2500)
        page.wait_for_timeout(260)
        n = ob_now(page)
        extra = {}
        ok = (n['step'] == exp_step and n['domStep'] == exp_step and n['url'] == base_url_before and n['mark'] == 'same-doc' and n['hidden'] is False and n['active'] is True)
        if exp_step == 'r2-compose':
            extra = page.evaluate("() => ({title: (document.getElementById('obTitle')||{}).value, memo: (document.getElementById('obMemo')||{}).value})")
            ok = ok and extra['title'] == 'R2 제목' and extra['memo'] == 'R2 메모'
        elif exp_step == 'r1-done':
            extra = page.evaluate("() => document.querySelector('#obOverlay [data-ob-step=\"r1-done\"]').innerText")
            ok = ok and 'R1 제목' in extra and 'R2 제목' not in extra
        elif exp_step == 'r1-compose':
            extra = page.evaluate("() => ({title: (document.getElementById('obTitle')||{}).value})")
            ok = ok and extra['title'] == 'R1 제목'
        elif exp_step == 'splash':
            ok = ok and n['splashTimer'] is None
        check(desc, ok, {'now': n, 'extra': extra})

    # --- ⑤ Android hardware / gesture Back (popstate): page.go_back() steps back without leaving one-cut ---
    page.locator('.ob-splash').click(position={'x': 30, 'y': 320})
    wait_step(page, 'r1-camera', timeout=1500)
    page.wait_for_timeout(150)
    page.locator('.ob-sample[data-key="park"]').click()
    wait_step(page, 'r1-compose', timeout=3000)
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r1-done', timeout=3000)
    page.wait_for_timeout(200)
    page.locator('[data-action="ob-to-prophet"]').click()
    wait_step(page, 'r2-picker', timeout=3000)
    page.wait_for_timeout(150)
    page.locator('.ob-sample[data-key="alley"]').click()
    wait_step(page, 'r2-compose', timeout=3000)
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r2-done', timeout=3000)
    page.wait_for_timeout(350)
    cur = ob_now(page)
    check('hardware Back setup: back at Round 2 celebration on the same document', cur['step'] == 'r2-done' and cur['mark'] == 'same-doc' and cur['url'] == base_url_before, cur)
    back_seq = ['r2-compose', 'r2-picker', 'r1-done', 'r1-compose', 'r1-camera', 'splash']
    for i, exp_step in enumerate(back_seq):
        page.go_back()
        page.wait_for_timeout(280)
        n = ob_now(page)
        ok = (n['step'] == exp_step and n['domStep'] == exp_step and n['url'] == base_url_before and
              n['mark'] == 'same-doc' and n['hidden'] is False and n['active'] is True)
        check('hardware Back %d/6: %s → %s (stays on one-cut, same document, overlay open)' % (i + 1, 'r2-done' if i == 0 else back_seq[i - 1], exp_step), ok, n)
    page.wait_for_timeout(2500)
    nsp = ob_now(page)
    check('hardware Back to Splash: auto-timer paused (stays on splash after 2.5s)', nsp['step'] == 'splash' and nsp['splashTimer'] is None, nsp)
    page.go_back()
    page.wait_for_timeout(450)
    nc = ob_now(page)
    nc_state = ob_state(page)
    check('hardware Back on Splash → onboarding closes cleanly to the map (stays on one-cut, no redirect loop, state untouched)',
          nc['hidden'] is True and nc['active'] is False and nc['step'] == 'idle' and nc['domStep'] is None and
          nc['url'] == base_url_before and nc['mark'] == 'same-doc' and nc_state['done'] == '1' and nc_state['spots'] == 10 and nc_state['xp'] == 0,
          {'now': nc, 'state': nc_state})
    page.locator('.topbar [data-action="ob-open"]').click()
    wait_step(page, 'splash', timeout=3000)
    page.wait_for_timeout(150)
    re_open = ob_now(page)
    page.go_back()
    page.wait_for_timeout(450)
    re_closed = ob_now(page)
    check('re-open after hardware Back: sentinel history re-armed (Back on Splash closes again, URL unchanged)',
          re_open['step'] == 'splash' and re_open['active'] is True and re_closed['hidden'] is True and re_closed['active'] is False and
          re_closed['url'] == base_url_before and re_closed['mark'] == 'same-doc', {'open': re_open, 'closed': re_closed})
    ctx.close()

    # =====================================================================
    # PART B — 기존 핵심 메커니즘 회귀 + 리플레이 진행 보존 (완료 상태로 시작)
    # =====================================================================
    ctx, page = new_ctx(preset_done=True)
    page.goto(BASE, wait_until='domcontentloaded', timeout=60000)
    page.wait_for_selector('.leaflet-container', timeout=20000)
    wait_tiles(page)
    page.wait_for_timeout(1400)
    check('returning user (dhk2:obDone=1) → no splash/overlay on load',
          page.evaluate("() => document.getElementById('obOverlay').hidden === true && !window.__dhk.ob.active"))

    tiles = map_tiles(page)
    check('real map tiles loaded (OSM 4/4, complete && naturalWidth>0)', tiles['tileCount'] >= 4 and tiles['loaded'] == tiles['tileCount'] and tiles['broken'] == 0, tiles)

    layout = page.evaluate("""() => ({
      innerWidth: window.innerWidth, scrollWidth: document.documentElement.scrollWidth,
      bodyScrollWidth: document.body.scrollWidth, innerHeight: window.innerHeight,
      mapZoom: window.__dhk.map.getZoom(),
      pins: document.querySelectorAll('.dhk-pin').length,
      lockedPins: document.querySelectorAll('.dhk-pin.is-locked').length,
      mapClasses: document.getElementById('map').className,
      attrib: (document.querySelector('.leaflet-control-attribution') || {}).textContent || ''
    })""")
    check('zero horizontal overflow at 390px', layout['scrollWidth'] <= 390 and layout['bodyScrollWidth'] <= 390, layout['scrollWidth'])
    check('10 pins rendered on real map', layout['pins'] == 10, layout['pins'])
    check('5 locked pins (평산 2 + 서창 3; 소주·기장·울주 5곳은 항상 열림)', layout['lockedPins'] == 5, layout['lockedPins'])
    check('initial: 덕계 open / 평산·서창 locked', 'locked-deokgye' not in layout['mapClasses'] and 'locked-pyeongsan' in layout['mapClasses'] and 'locked-seochang' in layout['mapClasses'], layout['mapClasses'])
    check('initial zoom 11 (covers V2 웅상권 10 spots — 회야댐~병산저수지)', layout['mapZoom'] == 11, layout['mapZoom'])
    vb = page.evaluate("""() => { const b = window.__dhk.map.getBounds(); return window.__dhk.state.spots.every(s => b.contains([s.lat, s.lng])); }""")
    check('initial map bounds contain all 10 V2 spot coordinates', vb is True, vb)
    check('OSM attribution shown', 'OpenStreetMap' in layout['attrib'], layout['attrib'])
    res['layout'] = layout
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-ob-map-clean.png'))

    # 🔒 배지 ↔ 한글 라벨 겹침 0 (기하 검사)
    ll = lock_label_clear(page)
    hits = [x for x in ll if x['hit']]
    check('locked pin 🔒 badges do not overlap any Korean label (5 locked pins)', len(ll) == 5 and len(hits) == 0, {'checked': len(ll), 'hits': hits})

    # 360×780 좁은 화면: 넘침 0 + 헤더 ? 체험 pill이 화면 안에
    page.set_viewport_size({'width': 360, 'height': 780})
    page.wait_for_timeout(500)
    lay360 = page.evaluate("""() => ({iw: window.innerWidth, sw: document.documentElement.scrollWidth, bsw: document.body.scrollWidth,
      pill: (() => { const b = document.querySelector('.topbar [data-action="ob-open"]'); const r = b.getBoundingClientRect(); return {l: r.left, r: r.right, t: r.top, b: r.bottom}; })(),
      topbar: (() => { const h = document.querySelector('.topbar'); return {sw: h.scrollWidth, cw: h.clientWidth}; })()})""")
    check('zero horizontal overflow at 360px, header ? 체험 pill inside viewport',
          lay360['sw'] <= 360 and lay360['bsw'] <= 360 and lay360['pill']['r'] <= 360 and lay360['pill']['l'] >= 0 and lay360['topbar']['sw'] <= lay360['topbar']['cw'], lay360)
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-map-360.png'))
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(500)

    # ---- V2 (2026-12-22): 360×800 primary — overflow 0, map-hint sits above tabbar, mentions 예시 샘플 ----
    page.set_viewport_size({'width': 360, 'height': 800})
    page.wait_for_timeout(500)
    lay800 = page.evaluate("""() => {
      const h = document.querySelector('.map-hint').getBoundingClientRect();
      const t = document.querySelector('.tabbar').getBoundingClientRect();
      return {iw: window.innerWidth, sw: document.documentElement.scrollWidth, bsw: document.body.scrollWidth,
              hint: {t: h.top, b: h.bottom}, tabTop: t.top, gap: t.top - h.bottom,
              sampleHint: document.querySelector('.map-hint').textContent.includes('예시 샘플'),
              pins: document.querySelectorAll('.dhk-pin').length};
    }""")
    check('V2 360×800: zero horizontal overflow, 10 pins, map-hint fully above tabbar (gap > 0) and mentions 예시 샘플',
          lay800['sw'] <= 360 and lay800['bsw'] <= 360 and lay800['gap'] > 0 and lay800['sampleHint'] and lay800['pins'] == 10, lay800)
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-v2-map-360x800.png'))
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(500)

    # ---- V2: 스팟 상세 카드 — 좋아요/현직 영주/원조 한 번만 + 예시 샘플/좌표 확인 예정 배지 + 주소·주의·출처 ----
    def sheet_v2(pg):
        return pg.evaluate("""() => {
          const sh = document.querySelector('#sheetRoot .sheet');
          if (!sh) return null;
          const labels = Array.from(sh.querySelectorAll('.stat-box .k, .lord-cap')).map(e => e.textContent.trim());
          return {title: (sh.querySelector('.sheet-title') || {}).textContent || '',
                  zone: (sh.querySelector('.zone-chip') || {}).textContent || '',
                  chips: Array.from(sh.querySelectorAll('.sheet-chips .tag')).map(e => e.textContent.trim()),
                  sampleTag: (sh.querySelector('.tag-sample') || {}).textContent || '',
                  pendingTag: (sh.querySelector('.tag-pending') || {}).textContent || '',
                  statRows: sh.querySelectorAll('.stat-row').length,
                  lordBoxes: sh.querySelectorAll('.lord-box').length,
                  labels: labels,
                  meta: !!sh.querySelector('.sheet-meta'),
                  memo: (sh.querySelector('.sheet-memo') || {}).textContent || '',
                  facts: !!sh.querySelector('.spot-facts'),
                  factText: (sh.querySelector('.spot-facts') || {}).innerText || '',
                  sampleNote: (sh.querySelector('.sheet-sample-note') || {}).textContent || '',
                  banner: (sh.querySelector('.lock-banner') || {}).textContent || '',
                  sw: document.documentElement.scrollWidth};
        }""")

    page.locator('.dhk-pin[data-spot="w08"]').click(force=True)
    page.wait_for_selector('#sheetRoot .sheet', timeout=5000)
    page.wait_for_timeout(450)
    w08 = sheet_v2(page)
    check('V2 w08 detail (unlocked pioneer, 기장 정관): 좋아요/현직 영주/원조 stat-row 1회만 · lord-box 0 · meta 줄 없음 (중복 제거)',
          w08['title'] == '병산저수지 벚·물·곰 테마길' and w08['zone'] == '기장 정관' and w08['statRows'] == 1 and w08['lordBoxes'] == 0 and
          w08['labels'] == ['좋아요', '현직 영주', '원조'] and w08['meta'] is False and w08['banner'] == '' and w08['sw'] <= 390, w08)
    check('V2 w08 detail: 예시 샘플 배지 · 좌표 확인 예정 없음( PDF 좌표) · 주소/주의/출처 facts 표시',
          w08['sampleTag'] == '예시 샘플' and w08['pendingTag'] == '' and w08['facts'] and
          '기장군 정관읍 병산리 589-3' in w08['factText'] and 'V2 PDF 좌표 확인' in w08['factText'] and '예시 샘플' in w08['sampleNote'], w08)
    page.locator('#sheetRoot .sheet-close').click()
    page.wait_for_timeout(300)

    page.locator('.dhk-pin[data-spot="w02"]').click(force=True)
    page.wait_for_selector('#sheetRoot .sheet', timeout=5000)
    page.wait_for_timeout(450)
    w02 = sheet_v2(page)
    check('V2 w02 detail (locked lord, 서창동): stat-row 1회만 · lord-box 0 · 서창동 잠김 banner · 예시 샘플 + 좌표 확인 예정 배지',
          w02['title'] == '명곡소류지·시명골 출렁다리' and w02['zone'] == '서창동 · 🔒' and w02['statRows'] == 1 and w02['lordBoxes'] == 0 and
          w02['labels'] == ['좋아요', '현직 영주', '원조'] and w02['meta'] is False and '서창동 잠김' in w02['banner'] and
          w02['sampleTag'] == '예시 샘플' and w02['pendingTag'] == '좌표 확인 예정' and
          '지번 주소 지오코딩' in w02['factText'] and '지번 주소 지오코딩' in w02['sampleNote'], w02)
    page.locator('#sheetRoot .sheet-close').click()
    page.wait_for_timeout(300)

    # quest tab: V2 prophet list + sample badges
    page.locator('.tab-btn[data-tab="quest"]').click()
    page.wait_for_timeout(400)
    qt = page.evaluate("""() => ({cards: document.querySelectorAll('#questBody .quest-card').length,
        sampleTags: document.querySelectorAll('#questBody .tag-sample').length,
        titles: Array.from(document.querySelectorAll('#questBody .quest-title')).map(e => e.textContent),
        text: document.getElementById('questBody').innerText})""")
    check('V2 quest tab 내 동네: 회야댐(w10)·미타암(w01) 2 cards with 예시 샘플 badges',
          qt['cards'] == 2 and qt['sampleTags'] == 2 and any('천성산 미타암 전망대' in t for t in qt['titles']) and
          any('회야댐' in t for t in qt['titles']), qt)
    page.locator('.seg-btn[data-filter="locked"]').click()
    page.wait_for_timeout(300)
    ql = page.evaluate("""() => ({cards: document.querySelectorAll('#questBody .quest-card').length,
        sampleTags: document.querySelectorAll('#questBody .tag-sample').length,
        text: document.getElementById('questBody').innerText})""")
    check('V2 quest tab 잠긴 동네 구경: 당촌교(w03·서창)·장흥저수지(w05·평산) 2 cards with 예시 샘플 badges',
          ql['cards'] == 2 and ql['sampleTags'] == 2 and '당촌교' in ql['text'] and '장흥저수지' in ql['text'], ql)
    page.locator('.tab-btn[data-tab="map"]').click()
    page.wait_for_timeout(350)

    # locked pin view-only
    page.locator('.dhk-pin[data-spot="w05"]').click(force=True)
    page.wait_for_selector('#sheetRoot .sheet', timeout=5000)
    page.wait_for_timeout(450)
    locked = page.evaluate("""() => ({
      banner: (document.querySelector('#sheetRoot .lock-banner') || {}).textContent || '',
      disabledBtns: document.querySelectorAll('#sheetRoot .lock-btns button:disabled').length,
      title: (document.querySelector('#sheetRoot .sheet-title') || {}).textContent || ''
    })""")
    check('locked spot opens (구경 OK) with lock banner + disabled activity buttons',
          '평산동 잠김' in locked['banner'] and 'Lv.2' in locked['banner'] and locked['disabledBtns'] >= 1, locked)
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-%s-spot.png' % TAG))
    page.locator('#sheetRoot .sheet-close').click()
    page.wait_for_timeout(300)

    # w01 천성산 미타암 전망대 → 공감 +1 → 콜럼버스 (+50)
    page.locator('.dhk-pin[data-spot="w01"]').click(force=True)
    page.wait_for_selector('#sheetRoot [data-action="concede"]', timeout=5000)
    page.wait_for_timeout(300)
    w01s = sheet_v2(page)
    check('V2 w01 detail: 소주동 · 예시 샘플(좌표 확인 예정 없음) · prophet meta 줄 · V2 PDF 좌표 출처',
          w01s['title'] == '천성산 미타암 전망대' and w01s['zone'] == '소주동' and w01s['sampleTag'] == '예시 샘플' and w01s['pendingTag'] == '' and
          w01s['meta'] is True and 'V2 PDF 좌표 확인' in w01s['factText'] and w01s['banner'] == '', w01s)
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

    # ★ 리플레이 진행 보존: 실제 진행(+50 XP, d1 콜럼버스) 상태에서 '? 체험' 전체 리플레이 → 진행 그대로
    before_replay = page.evaluate("""() => { const s = window.__dhk.state; const d1 = s.spots.find(x => x.id === 'w01');
      return {xp: s.xp, spots: s.spots.length, d1role: d1.role, d1mine: d1.myRole, unlocked: s.unlocked.slice(),
              mySpots: s.spots.filter(x => x.myRole).length, pins: document.querySelectorAll('.dhk-pin').length, keys: Object.keys(localStorage).sort()}; }""")
    page.locator('.topbar [data-action="ob-open"]').click()
    wait_step(page, 'splash', timeout=3000)
    page.locator('.ob-splash').click(position={'x': 30, 'y': 320})
    wait_step(page, 'r1-camera', timeout=1200)
    page.wait_for_timeout(200)
    page.locator('.ob-sample[data-key="park"]').click()
    wait_step(page, 'r1-compose', timeout=3000)
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r1-done', timeout=3000)
    page.locator('[data-action="ob-to-prophet"]').click()
    wait_step(page, 'r2-picker', timeout=3000)
    page.wait_for_timeout(150)
    page.locator('.ob-sample[data-key="alley"]').click()
    wait_step(page, 'r2-compose', timeout=3000)
    page.locator('[data-action="ob-submit"]').click()
    wait_step(page, 'r2-done', timeout=3000)
    page.locator('[data-action="ob-finish"]').click()
    page.wait_for_function("() => document.getElementById('obOverlay').hidden === true", timeout=3000)
    page.wait_for_timeout(500)
    after_replay = page.evaluate("""() => { const s = window.__dhk.state; const d1 = s.spots.find(x => x.id === 'w01');
      return {xp: s.xp, spots: s.spots.length, d1role: d1.role, d1mine: d1.myRole, unlocked: s.unlocked.slice(),
              mySpots: s.spots.filter(x => x.myRole).length, pins: document.querySelectorAll('.dhk-pin').length, keys: Object.keys(localStorage).sort(),
              done: localStorage.getItem('dhk2:obDone')}; }""")
    check('? 체험 full replay on real progress (+50 XP, w01 콜럼버스) does NOT erase or alter progress',
          before_replay['xp'] == 50 and after_replay['xp'] == 50 and after_replay['spots'] == before_replay['spots'] == 10 and
          after_replay['d1role'] == 'columbus' and after_replay['d1mine'] == 'columbus' and after_replay['mySpots'] == 1 and
          after_replay['unlocked'] == before_replay['unlocked'] == ['deokgye'] and after_replay['pins'] == before_replay['pins'] == 10 and
          after_replay['keys'] == before_replay['keys'] and after_replay['done'] == '1', {'before': before_replay, 'after': after_replay})

    # 개척 직찍 (+30) → Lv.2 modal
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

    # unlock 평산동 → fog lifts live
    page.locator('#modalRoot [data-action="unlock-zone"][data-zone="pyeongsan"]').click()
    page.wait_for_timeout(1900)
    unlock = page.evaluate("""() => ({
      classes: document.getElementById('map').className,
      unlocked: window.__dhk.state.unlocked,
      lockedPins: document.querySelectorAll('.dhk-pin.is-locked').length
    })""")
    check('unlock 평산동 → fog lifted live (3 pins still locked in 서창)',
          'locked-pyeongsan' not in unlock['classes'] and 'pyeongsan' in unlock['unlocked'] and unlock['lockedPins'] == 3, unlock)
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-%s-unlocked.png' % TAG))

    # starter switch 서창동
    page.locator('[data-action="set-starter"][data-zone="seochang"]').click()
    page.wait_for_timeout(600)
    sw = page.evaluate("""() => ({
      starter: window.__dhk.state.starter, unlocked: window.__dhk.state.unlocked,
      classes: document.getElementById('map').className,
      lockedPins: document.querySelectorAll('.dhk-pin.is-locked').length
    })""")
    check('starter switch → 서창동', sw['starter'] == 'seochang' and sw['unlocked'] == ['seochang'], sw)
    check('map overlays update live for starter (덕계·평산 locked, 서창 open; 평산 2 + 덕계 테스트 스팟 1 = 3 pins locked)',
          'locked-deokgye' in sw['classes'] and 'locked-pyeongsan' in sw['classes'] and 'locked-seochang' not in sw['classes'] and sw['lockedPins'] == 3, sw)

    # tap on real map to drop a prophecy pin (pick mode)
    page.locator('.map-cta [data-action="open-prophecy"]').click()
    page.wait_for_timeout(350)
    bar_visible = page.evaluate("() => !document.getElementById('pickBar').hidden")
    check('📍 예언 깃발 → map pick bar appears', bar_visible)
    page.locator('.dhk-pin[data-spot="w05"]').click(force=True)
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
      return {id: sp.id, zone: sp.zone, title: sp.title, lat: sp.lat, lng: sp.lng, myRole: sp.myRole, xp: s.xp, pins: document.querySelectorAll('.dhk-pin').length};
    }""")
    check('prophecy pin dropped at tapped real coords',
          pin_new['zone'] == 'seochang' and abs(pin_new['lat'] - 35.4140) < 0.0008 and abs(pin_new['lng'] - 129.1678) < 0.0008 and
          pin_new['myRole'] == 'prophet' and pin_new['pins'] == 12 and pin_new['xp'] == 90, pin_new)

    if page.locator('#sheetRoot .sheet-close').count() > 0:
        page.locator('#sheetRoot .sheet-close').click()
        page.wait_for_timeout(250)

    # 나·루터 4-cut tab
    page.locator('.tab-btn[data-tab="narouter"]').click()
    page.wait_for_timeout(400)
    nr = page.evaluate("""() => ({
      active: document.getElementById('tab-narouter').classList.contains('is-active'),
      cuts: document.querySelectorAll('#cutGrid .cut-card').length,
      sampleBadges: document.querySelectorAll('#cutGrid .cut-sample').length,
      title: (document.querySelector('#narouterBody .nr-title') || {}).textContent || ''
    })""")
    check('나·루터 tab shows 4-cut preview with 예시 샘플 badges on all 4 V2 seed cards',
          nr['active'] and nr['cuts'] == 4 and nr['sampleBadges'] == 4 and '오늘의 나루터' in nr['title'], nr)
    page.locator('#cutGrid .cut-card').first.click()
    page.wait_for_timeout(350)
    check('4-cut card select shows action', page.locator('#cutAction').count() == 1)
    page.screenshot(path=os.path.join(SHOTS, 'one-cut-%s-narouter.png' % TAG))
    ctx.close()

    # =====================================================================
    # PART C — REAL GPS: 📍 내 위치 + 📍 여기에 핀 꽂기 (mocked browser geolocation)
    # =====================================================================
    GEO_MOCK = {'latitude': 35.3730, 'longitude': 129.1593, 'accuracy': 18}
    GPS_UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) '
              'Chrome/120.0.0.0 Mobile Safari/537.36')

    def new_gps_ctx(geo=None, grant=True):
        kwc = dict(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                   is_mobile=True, has_touch=True, locale='ko-KR', timezone_id='Asia/Seoul', user_agent=GPS_UA)
        if geo is not None:
            kwc['geolocation'] = geo
        if grant:
            kwc['permissions'] = ['geolocation']
        c = browser.new_context(**kwc)
        c.add_init_script("try { localStorage.setItem('dhk2:obDone', '1'); } catch (e) {}")
        pg = c.new_page()
        pg.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: page_errors.append(str(e)))
        pg.on('request', lambda r: req_urls.append(r.url))
        pg.on('requestfailed', lambda r: failed_reqs.append({'url': r.url, 'err': (r.failure or '')}))
        pg.on('response', lambda r: bad_resps.append({'url': r.url, 'status': r.status}) if r.status >= 400 else None)
        return c, pg

    def gps_geom(pg):
        return pg.evaluate("""() => {
          const R = (e) => { const b = e.getBoundingClientRect(); return {l: +b.left.toFixed(2), r: +b.right.toFixed(2), t: +b.top.toFixed(2), b: +b.bottom.toFixed(2), w: +b.width.toFixed(2), h: +b.height.toFixed(2)}; };
          const hit = (a, b) => (a.l < b.r - 0.5 && b.l < a.r - 0.5 && a.t < b.b - 0.5 && b.t < a.b - 0.5);
          const btn = document.getElementById('btnLocate'); const chip = document.getElementById('gpsChip');
          const map = R(document.getElementById('map')); const br = R(btn); const cr = R(chip);
          const tab = R(document.querySelector('.tabbar'));
          const ctl = Array.from(document.querySelectorAll('.map-controls button')).map(R);
          const cta = Array.from(document.querySelectorAll('.map-cta .btn')).map(R);
          const hint = document.querySelector('.map-hint');
          const hr = hint ? R(hint) : null;
          const hintVis = !!(hint && getComputedStyle(hint).display !== 'none' && hr.w > 0);
          const overlaps = [];
          if (!chip.hidden) {
            const els = Array.from(document.querySelectorAll('#app button, #app .map-hint, #app .legend, #app .tabbar, #app .btn, #toastRoot .toast'));
            for (const e of els) {
              if (e === chip || chip.contains(e) || e.contains(chip)) continue;
              const cs = getComputedStyle(e);
              if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') continue;
              const rr = R(e);
              if (rr.w <= 0 || rr.h <= 0 || rr.b < 0 || rr.t > window.innerHeight) continue;
              if (hit(cr, rr)) overlaps.push(((e.className || e.tagName) + '').slice(0, 28) + ':' + (e.textContent || '').trim().slice(0, 16));
            }
          }
          return {btn: br, btnText: btn.textContent.trim(), btnHidden: btn.hidden, map, chip: cr, chipHidden: chip.hidden, tab, ctl, cta,
                  hintVis: hintVis, chipHintHit: hintVis && !!hr && hit(cr, hr), overlaps: overlaps,
                  btnCtlHit: ctl.some(c => hit(br, c)), chipTabHit: hit(cr, tab), chipCtaHit: cta.some(c => hit(cr, c)),
                  btnInMap: br.l >= map.l - 0.5 && br.r <= map.r + 0.5 && br.t >= map.t - 0.5 && br.b <= map.b + 0.5,
                  chipInVp: cr.l >= -0.5 && cr.r <= window.innerWidth + 0.5 && cr.t >= 0 && cr.b <= window.innerHeight + 0.5,
                  chipAboveTab: cr.b <= tab.t + 0.5, sw: document.documentElement.scrollWidth, iw: window.innerWidth};
        }""")

    # --- C1. 허용된 GPS: 35.3730, 129.1593 (덕계동 폴리곤 안) ---
    gctx, gpage = new_gps_ctx(GEO_MOCK, grant=True)
    gpage.goto(BASE, wait_until='domcontentloaded', timeout=60000)
    gpage.wait_for_selector('.leaflet-container', timeout=20000)
    wait_tiles(gpage)
    gpage.wait_for_timeout(1400)
    g0 = gps_geom(gpage)
    check('GPS: 📍 내 위치 floating button on map before locating (44px tall, inside map, no overlap with ＋/－/⌖ controls)',
          g0['btnText'] == '📍 내 위치' and not g0['btnHidden'] and g0['btn']['h'] >= 44 and g0['btnInMap'] and not g0['btnCtlHit'] and
          g0['chipHidden'] and gpage.locator('.gps-dot').count() == 0 and gpage.locator('path.gps-accuracy').count() == 0, g0)

    gpage.locator('#btnLocate').click()
    gpage.wait_for_selector('.gps-dot', timeout=8000)
    gpage.wait_for_timeout(1300)
    g1 = gpage.evaluate("""() => {
      const g = window.__dhk.gps; const m = window.__dhk.map; const c = m.getCenter();
      const dot = document.querySelector('.gps-dot');
      const acc = document.querySelector('path.gps-accuracy');
      const ar = acc ? acc.getBoundingClientRect() : null;
      const ll = g.marker ? g.marker.getLatLng() : null;
      const cl = g.circle ? g.circle.getLatLng() : null;
      const chip = document.getElementById('gpsChip');
      const btn = document.getElementById('btnLocate');
      return {active: g.active, lat: g.lat, lng: g.lng, accuracy: g.accuracy, busy: g.busy,
              zoom: m.getZoom(), center: [c.lat, c.lng], markerLL: ll ? [ll.lat, ll.lng] : null,
              circleR: g.circle ? g.circle.getRadius() : null, circleC: cl ? [cl.lat, cl.lng] : null,
              accBox: ar ? [Math.round(ar.width), Math.round(ar.height)] : null, hasPulse: !!document.querySelector('.gps-dot-pulse'),
              hasCore: !!document.querySelector('.gps-dot-core'), dotLabel: dot ? dot.querySelector('.gps-dot-label').textContent : '',
              chipHidden: chip.hidden, chipText: chip.innerText.replace(/\\n/g, ' | '),
              btnText: btn.textContent.trim(), btnLive: btn.classList.contains('is-live'),
              toast: (document.querySelector('#toastRoot .toast') || {}).textContent || ''};
    }""")
    check('GPS: 📍 내 위치 calls navigator.geolocation → locks on mocked 35.3730, 129.1593 (±18m), not busy',
          g1['active'] and abs(g1['lat'] - 35.3730) < 1e-6 and abs(g1['lng'] - 129.1593) < 1e-6 and g1['accuracy'] == 18 and not g1['busy'], g1)
    check('GPS: pulsing blue dot (내 위치) + accuracy circle at exact real coords (L.circle radius 18m, rendered ring ≥ 30px at zoom 17)',
          g1['markerLL'] is not None and abs(g1['markerLL'][0] - 35.3730) < 1e-6 and abs(g1['markerLL'][1] - 129.1593) < 1e-6 and
          g1['hasPulse'] and g1['hasCore'] and g1['dotLabel'] == '내 위치' and
          g1['circleR'] == 18 and g1['circleC'] is not None and abs(g1['circleC'][0] - 35.3730) < 1e-6 and abs(g1['circleC'][1] - 129.1593) < 1e-6 and
          g1['accBox'] is not None and g1['accBox'][0] >= 30 and g1['accBox'][1] >= 30, g1)
    check('GPS: map smoothly flies to real coords (zoom 16~17, centered within 0.0005°)',
          g1['zoom'] in (16, 17) and abs(g1['center'][0] - 35.3730) < 0.0005 and abs(g1['center'][1] - 129.1593) < 0.0005, {'zoom': g1['zoom'], 'center': g1['center']})
    check('GPS: friendly toast 확인 + compact chip 📍 여기에 핀 꽂기 appears above bottom nav with real coords',
          '현재 위치를 찾았어요' in g1['toast'] and '18m' in g1['toast'] and not g1['chipHidden'] and
          g1['chipText'].startswith('📍 여기에 핀 꽂기') and '35.37300, 129.15930' in g1['chipText'] and '±18m' in g1['chipText'] and
          '실제 GPS 좌표 · 로컬 테스트 저장' in g1['chipText'] and g1['btnLive'] and g1['btnText'] == '📍 내 위치', g1)

    gpage.wait_for_timeout(1900)  # let the locate toast fade so the live screenshot shows the clean chip
    g390 = gps_geom(gpage)
    check('GPS 390×844: 📍 내 위치 + chip do not overlap map controls / map-cta / tabbar / any visible text-button, inside viewport, no overflow',
          g390['btnInMap'] and not g390['btnCtlHit'] and not g390['chipTabHit'] and not g390['chipCtaHit'] and not g390['chipHintHit'] and
          len(g390['overlaps']) == 0 and g390['chipAboveTab'] and g390['chipInVp'] and g390['sw'] <= 390, g390)
    shot_gps = os.path.join(SHOTS, 'one-cut-gps-live.png')
    gpage.screenshot(path=shot_gps)
    res['shots']['gps_live'] = shot_gps

    # 360×800 primary (2026-12-22) — bottom floating chip must not overlap map-hint text / buttons / tabbar
    gpage.set_viewport_size({'width': 360, 'height': 800})
    gpage.wait_for_timeout(600)
    g800 = gps_geom(gpage)
    check('GPS 360×800 primary: bottom chip 0 overlap with text/buttons (map-hint hidden while chip on), above tabbar, inside viewport, no overflow',
          g800['btnInMap'] and not g800['btnCtlHit'] and not g800['chipTabHit'] and not g800['chipCtaHit'] and not g800['chipHintHit'] and
          len(g800['overlaps']) == 0 and g800['chipAboveTab'] and g800['chipInVp'] and g800['sw'] <= 360 and
          g800['chip']['t'] >= g800['cta'][0]['b'], g800)
    gpage.screenshot(path=os.path.join(SHOTS, 'one-cut-v2-gps-360x800.png'))

    # 360×780 button overlap check
    gpage.set_viewport_size({'width': 360, 'height': 780})
    gpage.wait_for_timeout(500)
    g360 = gps_geom(gpage)
    check('GPS 360×780: 📍 내 위치 + chip 0 overlap with controls / map-cta / tabbar / text, inside viewport, no overflow',
          g360['btnInMap'] and not g360['btnCtlHit'] and not g360['chipTabHit'] and not g360['chipCtaHit'] and not g360['chipHintHit'] and
          len(g360['overlaps']) == 0 and g360['chipAboveTab'] and g360['chipInVp'] and g360['sw'] <= 360, g360)
    gpage.set_viewport_size({'width': 390, 'height': 844})
    gpage.wait_for_timeout(450)

    # chip → GPS pin modal
    gpage.locator('#gpsChip').click()
    gpage.wait_for_selector('#modalRoot .modal-card', timeout=5000)
    gpage.wait_for_timeout(350)
    gm = gpage.evaluate("""() => ({
      title: (document.querySelector('#modalRoot .modal-title') || {}).textContent || '',
      badge: (document.querySelector('#modalRoot .gps-badge') || {}).textContent || '',
      picked: (document.querySelector('#modalRoot .picked-box') || {}).innerText.replace(/\\n/g, ' | ') || '',
      zoneNote: (document.querySelector('#modalRoot .gps-zone-note') || {}).textContent || '',
      zoneBtns: document.querySelectorAll('#modalRoot .zone-pick').length,
      chipHidden: document.getElementById('gpsChip').hidden
    })""")
    check('GPS pin modal: 📍 여기에 핀 꽂기 pre-filled with real 35.37300, 129.15930 · ±18m + subtle badge 실제 GPS 좌표 · 로컬 테스트 저장',
          gm['title'] == '📍 여기에 핀 꽂기' and gm['badge'] == '📍 실제 GPS 좌표 · 로컬 테스트 저장' and
          '35.37300, 129.15930' in gm['picked'] and '±18m' in gm['picked'] and
          gm['zoneNote'] == '덕계동 · GPS 위치 기준' and gm['zoneBtns'] == 0 and gm['chipHidden'], gm)

    gpage.locator('#modalRoot #fTitle').fill('GPS 테스트 스팟')
    gpage.locator('#modalRoot [data-action="confirm-prophecy"]').click()
    gpage.wait_for_timeout(800)
    gs = gpage.evaluate("""() => {
      const s = window.__dhk.state; const sp = s.spots[s.spots.length - 1];
      const saved = JSON.parse(localStorage.getItem('dhk2:spots') || '{}')[sp.id] || {};
      return {id: sp.id, zone: sp.zone, title: sp.title, lat: sp.lat, lng: sp.lng, gps: sp.gps === true,
              gpsAccuracy: sp.gpsAccuracy, myRole: sp.myRole, xp: s.xp, pins: document.querySelectorAll('.dhk-pin').length,
              savedLat: saved.lat, savedLng: saved.lng, savedGps: saved.gps === true,
              pinExists: !!document.querySelector('.dhk-pin[data-spot="' + sp.id + '"]'),
              sheetOpen: !!document.querySelector('#sheetRoot .sheet'),
              sheetChips: (document.querySelector('#sheetRoot .sheet-chips') || {}).innerText.replace(/\\n/g, ' | ') || '',
              sheetZone: (document.querySelector('#sheetRoot .zone-chip') || {}).textContent || '',
              lockBanner: !!document.querySelector('#sheetRoot .lock-banner'),
              gpsDot: !!document.querySelector('.gps-dot')};
    }""")
    check('GPS pin created: saved spot lat/lng equals mocked 35.3730, 129.1593 exactly (not random pickSlot; localStorage dhk2:spots has gps flag)',
          abs(gs['lat'] - 35.3730) < 1e-9 and abs(gs['lng'] - 129.1593) < 1e-9 and
          abs(gs['savedLat'] - 35.3730) < 1e-9 and abs(gs['savedLng'] - 129.1593) < 1e-9 and
          gs['gps'] and gs['savedGps'] and gs['gpsAccuracy'] == 18 and gs['zone'] == 'deokgye' and gs['myRole'] == 'prophet' and
          gs['xp'] == 10 and gs['pins'] == 11 and gs['pinExists'] and gs['sheetOpen'] and gs['gpsDot'], gs)
    check('GPS pin sheet: zone 덕계동 · not locked · chip 실제 GPS 좌표 · 로컬 테스트 저장',
          gs['sheetZone'] == '덕계동' and not gs['lockBanner'] and '실제 GPS 좌표 · 로컬 테스트 저장' in gs['sheetChips'], gs)

    gpage.locator('#sheetRoot .sheet-close').click()
    gpage.wait_for_timeout(400)
    back = gpage.evaluate("() => ({chipHidden: document.getElementById('gpsChip').hidden, dot: !!document.querySelector('.gps-dot'), acc: !!document.querySelector('path.gps-accuracy')})")
    check('after closing sheet the blue dot, accuracy circle and 📍 여기에 핀 꽂기 chip are still there', (not back['chipHidden']) and back['dot'] and back['acc'], back)
    gctx.close()

    # --- C2. 폴리곤 밖 GPS: 35.3350, 129.0300 → '내 주변' 으로도 꽂힘 ---
    GEO_OUT = {'latitude': 35.3350, 'longitude': 129.0300, 'accuracy': 42}
    octx, opage = new_gps_ctx(GEO_OUT, grant=True)
    opage.goto(BASE, wait_until='domcontentloaded', timeout=60000)
    opage.wait_for_selector('.leaflet-container', timeout=20000)
    wait_tiles(opage)
    opage.wait_for_timeout(1400)
    opage.locator('#btnLocate').click()
    opage.wait_for_selector('.gps-dot', timeout=8000)
    opage.wait_for_timeout(1200)
    og = opage.evaluate("() => { const g = window.__dhk.gps; return {lat: g.lat, lng: g.lng, accuracy: g.accuracy, chip: document.getElementById('gpsChip').innerText.replace(/\\n/g, ' | ')}; }")
    check('GPS outside 덕계·평산·서창 polygon: still locks on mocked 35.3350, 129.0300 (±42m) + chip shows it',
          abs(og['lat'] - 35.3350) < 1e-6 and abs(og['lng'] - 129.0300) < 1e-6 and og['accuracy'] == 42 and '35.33500, 129.03000' in og['chip'] and '±42m' in og['chip'], og)
    opage.locator('#gpsChip').click()
    opage.wait_for_selector('#modalRoot .modal-card', timeout=5000)
    opage.wait_for_timeout(350)
    om = opage.evaluate("() => ({zoneNote: (document.querySelector('#modalRoot .gps-zone-note') || {}).textContent || '', picked: (document.querySelector('#modalRoot .picked-box') || {}).innerText.replace(/\\n/g, ' | ') || ''})")
    check('GPS outside modal: zone marked gracefully as 내 주변 (덕계·평산·서창 밖) with real coords',
          '내 주변' in om['zoneNote'] and '밖' in om['zoneNote'] and '35.33500, 129.03000' in om['picked'], om)
    opage.locator('#modalRoot #fTitle').fill('GPS 내 주변 스팟')
    opage.locator('#modalRoot [data-action="confirm-prophecy"]').click()
    opage.wait_for_timeout(800)
    os_ = opage.evaluate("""() => { const s = window.__dhk.state; const sp = s.spots[s.spots.length - 1];
      return {zone: sp.zone, lat: sp.lat, lng: sp.lng, gps: sp.gps === true, sheetZone: (document.querySelector('#sheetRoot .zone-chip') || {}).textContent || '',
              lockBanner: !!document.querySelector('#sheetRoot .lock-banner'), btns: document.querySelectorAll('#sheetRoot .btn').length, xp: s.xp}; }""")
    check('GPS outside pin created regardless of polygon: zone 내 주변, coords 35.3350/129.0300, active (not locked) +10 XP',
          os_['zone'] == 'nearby' and abs(os_['lat'] - 35.3350) < 1e-9 and abs(os_['lng'] - 129.0300) < 1e-9 and os_['gps'] and
          os_['sheetZone'] == '내 주변' and not os_['lockBanner'] and os_['btns'] >= 1 and os_['xp'] == 10, os_)
    opage.locator('#sheetRoot .sheet-close').click()
    opage.wait_for_timeout(300)
    opage.locator('.tab-btn[data-tab="quest"]').click()
    opage.wait_for_timeout(400)
    qtab = opage.evaluate("() => ({has: document.querySelector('#questBody').innerText.includes('GPS 내 주변 스팟'), chipHidden: document.getElementById('gpsChip').hidden})")
    check('GPS 내 주변 spot appears in quest list under 내 동네; chip hidden on other tabs', qtab['has'] and qtab['chipHidden'], qtab)
    opage.locator('.tab-btn[data-tab="map"]').click()
    opage.wait_for_timeout(350)
    mtab = opage.evaluate("() => ({chipHidden: document.getElementById('gpsChip').hidden, dot: !!document.querySelector('.gps-dot')})")
    check('back on map tab the GPS chip + blue dot are shown again', (not mtab['chipHidden']) and mtab['dot'], mtab)
    octx.close()

    # --- C3. 위치 권한 거부 → 친절한 한국어 토스트, 크래시 없음 ---
    dctx, dpage = new_gps_ctx(None, grant=False)
    dpage.goto(BASE, wait_until='domcontentloaded', timeout=60000)
    dpage.wait_for_selector('.leaflet-container', timeout=20000)
    dpage.wait_for_timeout(1200)
    dpage.locator('#btnLocate').click()
    try:
        dpage.wait_for_function("() => { const t = document.querySelector('#toastRoot .toast'); return !!(t && document.getElementById('toastRoot').classList.contains('show')); }", timeout=12000)
    except Exception:
        pass
    dpage.wait_for_timeout(200)
    dn = dpage.evaluate("""() => ({toast: (document.querySelector('#toastRoot .toast') || {}).textContent || '',
      active: window.__dhk.gps.active, busy: window.__dhk.gps.busy, btn: document.getElementById('btnLocate').textContent.trim(),
      chipHidden: document.getElementById('gpsChip').hidden, dot: !!document.querySelector('.gps-dot'), modalOpen: !document.getElementById('modalRoot').hidden})""")
    check('GPS denied permission: friendly Korean toast (권한 허용 안내), no crash, button resets, no dot/chip',
          '권한' in dn['toast'] and '허용' in dn['toast'] and not dn['active'] and not dn['busy'] and dn['btn'] == '📍 내 위치' and
          dn['chipHidden'] and not dn['dot'] and not dn['modalOpen'], dn)
    dctx.close()

    # 10. errors (every context)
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
