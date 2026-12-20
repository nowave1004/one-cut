#!/usr/bin/env bash
# 동네 한 컷 · one-cut 실제 지도(+2라운드 감성 온보딩) 웹앱 배포 스크립트
# 전제: nowave1004/one-cut 저장소가 PUBLIC으로 있고 main 브랜치가 푸시되어 있을 것.
# 사용: bash tools/deploy.sh
set -u
cd "$(dirname "$0")/.."
REPO="nowave1004/one-cut"
URL="https://nowave1004.github.io/one-cut/"

echo "== 1) push main + tags =="
git push -u origin main --tags || { echo "PUSH_FAILED — 저장소/권한을 확인하세요"; exit 1; }
git rev-parse HEAD
git tag -l

echo "== 2) enable GitHub Pages (main / root) =="
if gh api "repos/$REPO/pages" >/dev/null 2>&1; then
  echo "pages already enabled"
else
  gh api --method POST "repos/$REPO/pages" -f 'source[branch]=main' -f 'source[path]=/' >/dev/null 2>&1 \
    && echo "pages enabled via API" \
    || echo "PAGES_API_FORBIDDEN — GitHub 저장소 Settings > Pages > Deploy from a branch > main > / (root) > Save 를 직접 눌러야 합니다"
fi

echo "== 3) wait for Pages built + HTTP 200 =="
for i in $(seq 1 40); do
  st=$(gh api "repos/$REPO/pages" --jq '.status' 2>/dev/null || echo "none")
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 15 "$URL" || echo "000")
  echo "[$i] pages=$st http=$code"
  if [ "$st" = "built" ] && [ "$code" = "200" ]; then
    echo "LIVE_OK $URL"
    break
  fi
  sleep 12
done

echo "== 4) live verify (Playwright 390x844 — onboarding + regression) =="
python3 tools/verify_live.py "$URL" /workspace/downloads live
