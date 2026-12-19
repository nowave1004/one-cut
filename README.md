# 동네 한 컷 · 베타 프로토 (실제 지도)

양산시 덕계동 · 평산동 · 서창동 실제 지도(Leaflet 1.9.4 + OpenStreetMap 타일) 위에서
예언자 · 콜럼버스 · 개척자 · 영주 4역할 게임 루프를 체험하는 모바일 웹앱입니다.

- 라이브(목표): https://nowave1004.github.io/dongnae-hankut/
- 안전 지점 태그: `safe-20261220-base` (실제 지도 업그레이드 직전 기본본)
- 원본 미니앱: `apps/dongnae-hankut-proto/index.html` (손대지 않음)

## 실제 지도 업그레이드 요약

- Leaflet 1.9.4 (unpkg CDN + SRI, 실패 시 jsDelivr 폴백) / OSM 표준 타일
  `https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png` + 저작권 표시(© OpenStreetMap contributors).
- 타일 로드 실패가 누적되면 지도 위에 안내 배너(`#tileNote`), Leaflet 자체를 못 불러오면 대체 안내(`#mapFallback`).
- 10개 시드 스팟 좌표: Kakao/Google 지도 geocode 기준 실제 덕계동·평산동·서창동 좌표
  (외산어린이공원 35.37302,129.15934 / 덕계천 35.37761,129.15736 / 외산육교 35.37443,129.16401 /
  평산근린공원 35.38581,129.14189 / 평산동 일대 35.37990,129.14620 · 35.38390,129.14900 등).
  `스마트도서관·고양이 쉼터·벽돌 계단·토끼·감나무·포장마차`처럼 이야기용 스팟은 해당 동네 실제 좌표 위에
  배치한 근사 위치입니다.
- 동네 폴리곤: 덕계동(열림 민트)·평산동/서창동(잠김 안개 슬레이트 + `🔒 Lv.2` 배지) — Lv.2 해제·친구 초대·
  출발 동네 변경 시 폴리곤 색과 핀 잠금 아이콘이 라이브로 바뀝니다.
- 커스텀 HTML 핀 마커(`L.divIcon`)와 `📍 + 예언 깃발` → 지도 위 원하는 곳 탭해 꽂기(취소 바 포함).
- localStorage 키는 `dhk2:*`로 분리(구 `dhk1:*` 저장값과 충돌 없음).

## 검증

```bash
# 로컬
cd work/dongnae-hankut && python3 -m http.server 8765 --bind 127.0.0.1 &
python3 tools/verify_live.py http://127.0.0.1:8765/ /workspace/tmp/dhk/shots local

# 라이브
python3 tools/verify_live.py https://nowave1004.github.io/dongnae-hankut/ /workspace/downloads live
```

`tools/verify_live.py`는 390×844 모바일 뷰포트에서 타일 로드, 콘솔/요청 오류 0건, 가로 넘침 0,
잠긴 핀 구경, 공감 +1 → 콜럼버스 +50 XP → 개척 직찍 +30 XP → Lv.2 모달 → 평산동 안개 해제 →
출발 동네 서창동 전환 → 지도 탭 예언 꽂기 → 나·루터 4컷 탭까지 검사하고 스크린샷을 저장합니다.
