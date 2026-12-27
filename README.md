# Flag Rank Shorts — 자동 운영 채널

전세계 대상, 얼굴·목소리 없는 국기 순위 카운트다운 쇼츠 (약 23~30초, 영어 텍스트).
주제(테마)는 `episodes/*.json` 만 바꾸면 되고, 렌더러는 그대로 씁니다.

## 구조
- `render.py` — 에피소드 JSON → 1080x1920 MP4 (효과음은 코드로 합성, 저작권 음악 없음)
- `episodes/NNN_slug.json` — 에피소드 데이터 (items는 1위부터)
- `videos/NNN_slug.mp4` — 렌더 결과 (Metricool이 이 파일의 공개 URL로 업로드)
- `LOG.md` — 업로드 기록과 성과 메모 (주간 점검 때 갱신)
- `scripts/setup.sh` — 새 세션 1회 준비 (국기 SVG, 파이썬 패키지)

## 매일 운영 규칙 (예약 작업이 따르는 절차)
1. `scripts/setup.sh` 실행
2. vidIQ로 국기/국가 비교 쇼츠 중 최근 잘 되는 주제 확인 (`vidiq_outliers`, `vidiq_trending_videos`)
3. LOG.md에 없는 새 주제 1개 선정. 조건:
   - 공신력 있는 출처(CIA World Factbook, World Bank, UN, IMF, 공식 기관)로 **웹에서 수치 확인 후** 작성
   - 정치·분쟁·종교 등 논란 주제 제외, 국경 분쟁 지역 제외
   - 10개 항목, 국가 코드는 ISO 3166-1 alpha-2 소문자 (flag-icons 파일명)
4. **2026-12-28부터 기본 포맷은 v3 'A vs B 퀴즈'(아래 섹션)** — `render_vs.py` 사용. (예전 v2 카운트다운: `episodes/NNN_slug.json` 작성 — v2 필드 필수: `question`(상단 고정 훅 질문, 예: "Which country has the most millionaires?"), 반전 포인트가 있는 1~2개 항목에 `note`(짧은 반전 문구, 예: "Beats China!", 25자 이내) → `python3 render.py episodes/X.json videos/X.mp4` → 프레임 확인)
5. git push 후 raw URL로 Metricool 예약 (YouTube short, madeForKids=false, isAiGeneratedContent=false, category=EDUCATION)
6. LOG.md에 번호·주제·출처·예약 시각 기록

## 영상 포맷 v3: A vs B 퀴즈 (2026-12-27, 시안님 승인)
배경: 3주 연속 부진(YT 12/11 이후 새 쇼츠 3~24회, 구독·TT 팔로워 3주째 0) → 같은 카운트다운 템플릿 반복 탈피 + 참여·팔로우 유도.
- `python3 render_vs.py episodes/NNN_vs_slug.json videos/NNN_vs_slug.mp4` (약 29초, 예시: `episodes/020_vs_wages_part1.json`)
- 라운드마다 국기 2개 → 3-2-1 카운트다운 동안 시청자가 고름 → 정답 공개(초록 체크·수치), 5라운드, 마지막은 FINAL ROUND(가장 의외인 대결)
- JSON: `format:"vs"`, `series`(예: "WHO EARNS MORE?"), `part`, `question`, `winner`("higher"/"lower"), `value_format`, `source`, `rounds:[{a,b,note?}]`. 모든 수치는 같은 출처·같은 연도 데이터 하나에서 가져올 것(웹에서 확인)
- 라운드 구성: 1라운드 쉬운 워밍업(미국 등장 권장) → 2~4 박빙·반전(note로 'Only $1,919 apart' 등) → FINAL 반전. 승자 위치(위/아래) 섞기
- 시리즈: 같은 series로 Part 1, 2, 3… 이어서 제작(아웃트로 'FOLLOW FOR PART N+1'이 거짓말이 되지 않게 다음 편을 실제로 만들 것)
- 제목: "Can You Guess Which Country ___? 🤔 (Part 1)" / "Which Pays More? 5 Rounds — Most People Fail 🌍". 캡션·첫 댓글: "Comment your score /5 👇 Follow for Part 2"

## 영상 포맷 v2 (2026-11-29, 경쟁 채널 분석 반영)
경쟁/아웃라이어 쇼츠(vidIQ: 국기·지도 랭킹, TikTok 지도 카운트다운) 공통 강점을 렌더러에 적용:
- 0초부터 큰 질문 훅을 상단 고정 (소리 없이도 주제 파악)
- 스포트라이트 패널: 공개되는 나라마다 큰 국기 + 세계지도 하이라이트 + 위치 링 (지도형 쇼츠가 니치 아웃라이어 다수)
- 코드로 합성한 배경 비트(100BPM, 저작권 없음), 공개는 비트에 맞춤, #3·#2는 느리게, "Guess #1" 동안 비트 빠지고 3-2-1
- `note` 반전 콜아웃 + 효과음 (중반 이탈 방지용 패턴 인터럽트)
- 아웃트로 = 완성된 순위표 위 댓글 유도("Comment your flag below"), 마지막 0.4초는 첫 프레임으로 블렌딩 → 끊김 없는 루프
- 지도 데이터: `assets/world.json` (Natural Earth 50m, `scripts/build_map.py`로 생성)

## 제목·캡션 규칙 (v2)
- 제목은 질문형 + 호기심: "Which Country Has the MOST ___? 🌍" / "Top 10 ___ — #1 will surprise you"
- 주제 선택 시 라이벌·의외성 있는 지표 우선 (미국 vs 중국, 작은 나라가 큰 나라를 이김 등) → 댓글 논쟁 유도
- 캡션/첫 댓글: "Like if your flag is here 🌍 Comment your country 👇" (국기 쇼츠 아웃라이어 상위 공통 문구)

## 주간 점검 (일요일)
- Metricool/vidIQ로 지난 7일 조회수 확인 → LOG.md에 기록
- 잘 된 주제 계열은 늘리고, 안 된 계열은 줄임. 3주 연속 부진하면 테마 전환 제안

## 게시 한도 (Metricool 무료 플랜)
- 한 달 20개 게시물. World Ranked는 유튜브+틱톡 = 1회 2개 → 매월 1,4,7,...,28일 제작(다음 날 게시) = 최대 10회 = 20개.

## 두 번째 채널: Odd One Out (odd-one-out/)
- `python3 odd-one-out/render_odd.py SEED out.mp4` — 시드만 바꾸면 매번 새 퍼즐 (3단계)
- Metricool 무료는 브랜드 1개뿐이라 업로드는 반자동: 영상+제목+설명을 시안님께 보내고 시안님이 유튜브 앱으로 업로드
