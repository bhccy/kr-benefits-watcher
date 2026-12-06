# kr-benefits-watcher

[![CI](https://github.com/bhccy/kr-benefits-watcher/actions/workflows/ci.yml/badge.svg)](https://github.com/bhccy/kr-benefits-watcher/actions/workflows/ci.yml)

한국 정부·공공기관의 지원금과 혜택 마감일을 **D-Day**로 보여 주고, 구글·애플 캘린더에
한꺼번에 등록할 수 있는 **`.ics` 파일**로 내보내는 작은 명령줄 도구입니다.
표준 라이브러리만 사용하며, Python 3.10 이상에서 동작합니다.

A tiny command-line tool that tracks deadlines for Korean public benefits and
subsidies as **D-Days**, filters what is due soon, and exports every deadline as
an **RFC 5545 `.ics` calendar** you can import into Google Calendar, Apple
Calendar or Outlook. It uses the Python standard library only (Python 3.10+).

---

## 왜 만들었나

연말이 되면 문화누리카드, 국가건강검진, 청년문화예술패스, 에너지바우처처럼
"12월 31일까지" 안 쓰면 사라지는 혜택이 한꺼번에 몰립니다. 공고는 기관마다
흩어져 있고, 며칠 남았는지 세다 보면 하나를 놓칩니다.

이 도구는 혜택 목록을 JSON 한 파일로 관리하고,

- 오늘 기준 **D-4 / D-25 / 상시**로 남은 날을 계산하고,
- **14일 이내**처럼 마감이 임박한 항목만 골라 내고,
- 마감일을 **캘린더 일정**으로 만들어 휴대폰 알림까지 연결합니다.

## 설치

```bash
git clone https://github.com/bhccy/kr-benefits-watcher.git
cd kr-benefits-watcher
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

설치하면 `kr-benefits` 명령이 생깁니다. (`pipx install .` 로도 사용할 수 있습니다.)

## 사용법

### 1. 마감 목록 보기

```bash
kr-benefits list
```

```
# 한국 지원금·혜택 마감 요약

기준일: 2026-12-06 · 범위: 전체

| D-Day | 마감일 | 분야 | 혜택 | 대상 | 안내 |
| --- | --- | --- | --- | --- | --- |
| D-4 | 2026-12-10 | 문화 | 청년문화예술패스 추가발급 신청 | 2006~2007년생(19~20세) 중 미발급자, 선착순·지역별 예산 소진 시 마감 | [한국문화예술위원회](https://youthculturepass.or.kr) |
| D-25 | 2026-12-31 | 건강 | 국가건강검진 수검 | 만 20세 이상 짝수년도 출생자, … | [국민건강보험공단](https://www.nhis.or.kr/nhis/healthin/wbhaca04500m01.do) |
| 상시 | - | 교통 | K-패스 대중교통 환급 | 사업 참여 지자체에 주민등록이 있는 만 19세 이상, … | [한국교통안전공단](https://korea-pass.kr) |

- 총 7건 · 30일 이내 마감 5건 · 상시 2건
- 마감일과 자격은 기관 사정으로 바뀔 수 있으니 신청 전 공식 안내를 확인하세요.
```

### 2. 마감 임박한 것만 보기

```bash
kr-benefits list --within-days 14
kr-benefits list --category 문화,복지
kr-benefits list --within-days 30 --category 건강
```

`--within-days`는 오늘부터 N일 안에 마감하는 항목만 남깁니다(오늘·N일째 포함).
`--category`는 쉼표로 여러 분야를 넣을 수 있고, 대소문자를 구분하지 않습니다.

### 3. 캘린더로 내보내기

```bash
kr-benefits export-ics examples/kr_benefits_2026_12.json -o deadlines.ics
```

- 마감일은 **종일 일정**으로 들어갑니다(`DTSTART;VALUE=DATE`).
- 매년 반복되는 혜택은 `RRULE:FREQ=YEARLY`가 붙어 다음 해 일정도 자동으로 생깁니다.
- 마감일이 없는 **상시** 항목과 이미 지난 일회성 마감은 제외됩니다.

**구글 캘린더**: 캘린더 설정 → 가져오기 → `.ics` 파일 선택
**애플 캘린더**: 파일을 열거나 `파일 > 가져오기`
**아이폰**: 파일을 열고 "캘린더에 추가"

### 4. 데이터 파일 검사

```bash
kr-benefits check examples/kr_benefits_2026_12.json
```

```
OK  examples/kr_benefits_2026_12.json
  전체 7건 · 다가오는 마감 5건 (30일 이내 5건) · 상시 2건
  분야: 건강, 교통, 금융, 문화, 복지
  - D-4 청년문화예술패스 추가발급 신청 (2026-12-10)
  ...
```

JSON 형식이 틀리거나 `id`가 중복되거나 날짜가 `YYYY-MM-DD`가 아니면
어느 항목이 문제인지 알려 주고 종료 코드 `1`로 끝납니다.

### 재현 가능한 결과를 위해

`list`, `export-ics`, `check` 모두 `--today YYYY-MM-DD`를 받습니다.
D-Day 계산 기준일을 고정하면 테스트나 문서에 쓴 출력이 그대로 재현됩니다.

## 데이터 형식

```json
{
  "notice": "예시 데이터입니다. 신청 전 공식 안내를 확인하세요.",
  "benefits": [
    {
      "id": "culture-nuri-card",
      "title": "문화누리카드 지원금 사용",
      "category": "문화",
      "deadline": "2026-12-31",
      "repeat_yearly": true,
      "eligibility": "6세 이상 기초생활수급자·차상위계층",
      "official_url": "https://www.mnuri.kr",
      "source_org": "한국문화예술위원회"
    }
  ]
}
```

| 필드 | 필수 | 설명 |
| --- | --- | --- |
| `id` | O | 데이터 안에서 유일한 식별자 (캘린더 UID에도 쓰입니다) |
| `title` | O | 혜택 이름 |
| `category` | O | 분야 (`문화`, `건강`, `복지`, `금융`, `교통` 등 자유롭게) |
| `deadline` | | `YYYY-MM-DD`. `null`이면 **상시**(D-Day 없음) |
| `repeat_yearly` | | `true`면 매년 같은 날짜로 반복(지난 날짜는 다음 해로 넘어감) |
| `eligibility` | | 대상·조건 요약 |
| `official_url` | | 공식 안내 페이지 (`http://` 또는 `https://`) |
| `source_org` | | 주관 기관 |

`benefits` 배열만 있으면 되고, 최상위에 `notice`, `updated_at` 같은 메모를 함께 둘 수 있습니다.

## 포함된 예시 데이터

`examples/kr_benefits_2026_12.json`에는 2026년 12월 기준으로 공식 누리집에서
확인한 7개 항목이 들어 있습니다.

| 혜택 | 마감 | 공식 안내 |
| --- | --- | --- |
| 청년문화예술패스 추가발급 신청 | 2026-12-10 | youthculturepass.or.kr |
| 문화누리카드 지원금 사용 | 2026-12-31 | mnuri.kr |
| 청년문화예술패스 포인트 결제 | 2026-12-31 | youthculturepass.or.kr |
| 국가건강검진 수검 | 2026-12-31 | nhis.or.kr |
| 에너지바우처 신규 신청 | 2026-12-31 | energyv.or.kr |
| 카드포인트 통합조회·계좌입금 | 상시 | cardpoint.or.kr |
| K-패스 대중교통 환급 | 상시 | korea-pass.kr |

> ⚠️ 예시 데이터는 도구 사용법을 보여 주기 위한 것입니다. 제도와 기한은
> 예고 없이 바뀌므로, 실제 신청 전에는 반드시 `official_url`의 공식 안내를
> 확인하세요. 이 저장소는 정부 기관과 무관합니다.

## 개발

```bash
python -m pytest          # 61개 테스트
```

- `src/kr_benefits_watcher/models.py` — 데이터 모델과 JSON 검증
- `src/kr_benefits_watcher/tracker.py` — D-Day 계산, 필터, Markdown 요약
- `src/kr_benefits_watcher/ics.py` — RFC 5545 `.ics` 생성(줄바꿈·이스케이프 처리 포함)
- `src/kr_benefits_watcher/cli.py` — `list` / `export-ics` / `check`
- `.github/workflows/ci.yml` — Python 3.10·3.11·3.12에서 `pytest` 자동 실행

## 라이선스

MIT © 2026 bhccy — [LICENSE](LICENSE)
