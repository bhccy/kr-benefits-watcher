# kr-benefits-watcher

한국 정부·공공기관의 지원금과 혜택 마감일을 **D-Day**로 보여 주고, 구글·애플 캘린더에
한꺼번에 등록할 수 있는 **`.ics` 파일**이나 스크립트에 물릴 **JSON·Markdown**, Excel에서 바로 열 **CSV**로
내보내는 작은 명령줄 도구입니다. 표준 라이브러리만 사용하며, Python 3.10 이상에서
동작합니다.

A tiny command-line tool that tracks deadlines for Korean public benefits and
subsidies as **D-Days**, filters what is due soon (by days left, category or a
keyword), and exports the result as an **RFC 5545 `.ics` calendar** (for
Google/Apple Calendar or Outlook) with optional pre-deadline reminders, or as
**JSON/Markdown/CSV** for scripts, notes and spreadsheets. `check` validates a
dataset and reports suspicious entries as warnings. It uses the Python standard
library only (Python 3.10+).

---

## 왜 만들었나

연말이 되면 문화누리카드, 국가건강검진, 청년문화예술패스, 에너지바우처처럼
"12월 31일까지" 안 쓰면 사라지는 혜택이 한꺼번에 몰립니다. 공고는 기관마다
흩어져 있고, 며칠 남았는지 세다 보면 하나를 놓칩니다.

이 도구는 혜택 목록을 JSON 한 파일로 관리하고,

- 오늘 기준 **D-4 / D-23 / 상시**로 남은 날을 계산하고,
- **14일 이내**처럼 마감이 임박한 항목만 골라 내고,
- **"청년"·"에너지"** 처럼 이름·분야·대상에 든 말로 찾아 내고,
- 마감일을 **캘린더 일정**으로 만들고 **마감 N일 전 알림**까지 붙이고,
- 같은 결과를 **JSON**·**CSV**로 받아 알림 스크립트·표·스프레드시트에 그대로 넘기고,
- **`check`**로 데이터의 빠진 링크·오타 난 필드·반복 설정 실수를 미리 잡습니다.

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

기준일: 2026-12-08 · 범위: 전체

| D-Day | 마감일 | 분야 | 혜택 | 대상 | 안내 |
| --- | --- | --- | --- | --- | --- |
| D-2 | 2026-12-10 | 문화 | 청년문화예술패스 추가발급 신청 | 2006~2007년생(19~20세) 중 미발급자, 선착순·지역별 예산 소진 시 마감 | [한국문화예술위원회](https://youthculturepass.or.kr) |
| D-23 | 2026-12-31 | 건강 | 국가건강검진 수검 | 만 20세 이상 짝수년도 출생자, … | [국민건강보험공단](https://www.nhis.or.kr/nhis/healthin/wbhaca04500m01.do) |
| D-23 | 2026-12-31 | 고용 | 국민내일배움카드 훈련비 지원 | 국민 누구나 상시 신청, 발급일부터 5년간 300만원(최대 500만원) | [고용노동부](https://www.work24.go.kr/hr/h/a/1100/selectIssuGudn.do) |
| 상시 | - | 교통 | K-패스 대중교통 환급 | 사업 참여 지자체에 주민등록이 있는 만 19세 이상, … | [한국교통안전공단](https://korea-pass.kr) |

- 총 10건 · 30일 이내 마감 7건 · 상시 3건
- 마감일과 자격은 기관 사정으로 바뀔 수 있으니 신청 전 공식 안내를 확인하세요.
```

### 2. 마감 임박한 것만 보기

```bash
kr-benefits list --within-days 14
kr-benefits list --category 문화,복지
kr-benefits list --within-days 30 --category 건강
kr-benefits list -q 청년
kr-benefits list --search "에너지 신청" --category 복지,에너지
kr-benefits list --include-expired
```

`--within-days`는 오늘부터 N일 안에 마감하는 항목만 남깁니다(오늘·N일째 포함).
`--category`는 쉼표로 여러 분야를 넣을 수 있고, 대소문자를 구분하지 않습니다.

`--search`(짧게 `-q`)는 **이름·분야·대상·주관 기관·id**에 든 말로 찾습니다.
공백으로 여러 말을 주면 **모든 말이 들어간 항목만** 남습니다(`"에너지 신청"`).
대소문자는 구분하지 않아 `-q k-pass`도 됩니다.

`--include-expired`는 이미 지난 일회성 마감까지 함께 보여 줍니다(지난 것은 `D+6`처럼
표기). `--within-days`를 같이 쓰면 창 안의 마감만 남고 지난 마감은 빠집니다.

데이터 파일은 `export-ics`·`check`처럼 위치 인자로도 줄 수 있습니다(`kr-benefits list data.json`).
`--input data.json`과 같으며, 둘을 서로 다른 파일로 함께 주면 오류입니다.

세 옵션은 `export-ics`에도 그대로 쓸 수 있습니다. `--category`에 데이터에 없는
분야를 적으면 화면 대신 표준 오류로 `경고: 데이터에 없는 분야입니다: … (사용 가능: …)`를
알려 주므로, 오타로 빈 표를 받고 헤매지 않아도 됩니다.

### 3. 캘린더로 내보내기

```bash
kr-benefits export-ics examples/kr_benefits_2026_12.json -o deadlines.ics
kr-benefits export-ics -o deadlines.ics          # 데이터 파일 없이 내장 예시로
```

- 마감일은 **종일 일정**으로 들어갑니다(`DTSTART;VALUE=DATE`).
- 매년 반복되는 혜택은 `RRULE:FREQ=YEARLY`가 붙어 다음 해 일정도 자동으로 생깁니다.
- 마감일이 없는 **상시** 항목과 이미 지난 일회성 마감은 제외됩니다.

`--remind-days N`을 주면 각 일정에 **마감 N일 전 알림**(`VALARM`)이 붙습니다.
여러 번 적을 수 있고, `0`은 마감 당일입니다. 대부분의 캘린더 앱이 가져온 뒤
그 시각에 휴대폰 알림을 보내 줍니다.

```bash
# 마감 7일 전과 1일 전에 알림
kr-benefits export-ics -o deadlines.ics --remind-days 7 --remind-days 1
```

`list`와 같은 필터로 **필요한 일정만** 담을 수 있습니다. 연말에 몰린 마감만
휴대폰 캘린더에 넣고 싶다면 이렇게 합니다.

```bash
# 이번 달 안에 끝나는 마감만
export-ics examples/kr_benefits_2026_12.json -o year-end.ics --within-days 30

# 분야로 좁히고, 이름도 따로
export-ics examples/kr_benefits_2026_12.json -o culture.ics --category 문화 --calendar-name "문화 혜택"

# 지금 신청할 수 있는 "청년" 혜택만, 마감 3일 전 알림과 함께
export-ics -o youth.ics -q 청년 --remind-days 3

# 이미 지난 마감까지 한꺼번에 (기록용)
export-ics examples/kr_benefits_2026_12.json -o all.ics --include-expired
```

`--include-expired`는 `--within-days`의 창을 넓히지 않습니다. 두 옵션을 함께 쓰면
창 안의 마감만 남고, 지난 마감은 날짜와 상관없이 빠집니다(창 밖이므로).
지난 마감을 기록으로 남기려면 `--within-days` 없이 `--include-expired`만 씁니다.

**구글 캘린더**: 캘린더 설정 → 가져오기 → `.ics` 파일 선택
**애플 캘린더**: 파일을 열거나 `파일 > 가져오기`
**아이폰**: 파일을 열고 "캘린더에 추가"

### 4. JSON·Markdown·CSV로 내보내기

`list`는 화면에 보여 주는 대신 파일로 저장할 수 있고, `--format json`·`--format csv`로
기계·스프레드시트가 읽기 좋은 형태를 고를 수 있습니다.

```bash
kr-benefits list --format json -o deadlines.json
kr-benefits list --format json --within-days 30 | jq '.benefits[] | "\(.d_day) \(.title)"'
kr-benefits list -o 이번달.md --within-days 30
kr-benefits list --format csv -o deadlines.csv
kr-benefits list data.json --format csv --category 문화 --today 2026-12-06 -o culture.csv
```

JSON은 데이터의 필드를 그대로 담으면서 계산 결과를 덧붙입니다.

```json
{
  "title": "한국 지원금·혜택 마감 요약",
  "generated_at": "2026-12-08",
  "within_days": null,
  "search": null,
  "include_expired": false,
  "count": 10,
  "benefits": [
    {
      "id": "youth-culture-pass-signup",
      "title": "청년문화예술패스 추가발급 신청",
      "category": "문화",
      "deadline": "2026-12-10",
      "repeat_yearly": false,
      "eligibility": "2006~2007년생(19~20세) 중 미발급자, …",
      "official_url": "https://youthculturepass.or.kr",
      "source_org": "한국문화예술위원회",
      "effective_deadline": "2026-12-10",
      "days_left": 2,
      "d_day": "D-2"
    }
  ]
}
```

- `effective_deadline`은 매년 반복 혜택의 날짜를 올해로 넘긴 결과이고,
  `days_left`·`d_day`는 `--today`(기본: 오늘) 기준입니다. 상시 항목은 셋 다 `null`/`상시`입니다.
- `search`는 `--search`로 준 검색어(없으면 `null`)라, 어떤 조건으로 만든 결과인지 남습니다.
- `include_expired`는 `--include-expired`로 지난 마감까지 넣었는지 여부입니다.
- 내보낸 JSON은 그대로 `--input`에 다시 넣을 수 있어, 받은 목록을 손봐서
  다시 캘린더로 만드는 흐름이 됩니다(`effective_deadline`·`days_left`·`d_day`는 다시 읽을 때
  계산 값으로 보고 무시합니다).

**CSV**(`--format csv`)는 Excel·Numbers·구글 시트에서 바로 열어 정렬·필터하려는 때 씁니다.

- 파일 맨 앞에 **UTF-8 BOM**을 붙여 Excel에서 한글이 깨지지 않고, 줄바꿈은 CRLF(RFC 4180)입니다.
- 열은 `D-Day, 마감일, 분야, 혜택, 대상, 주관, 공식 안내, id` 순서입니다.
- 상시 항목은 D-Day와 마감일 칸이 비어 있습니다.
- 쉼표·따옴표·줄바꿈이 든 값은 따옴표로 감쌉니다. `--within-days`·`--category`·`--search`·`--today` 필터가 그대로 적용됩니다.

```csv
D-Day,마감일,분야,혜택,대상,주관,공식 안내,id
D-4,2026-12-10,문화,청년문화예술패스 추가발급 신청,2006~2007년생(19~20세) 중 미발급자…,한국문화예술위원회,https://youthculturepass.or.kr,youth-culture-pass-signup
상시,,교통,K-패스 대중교통 환급,…,한국교통안전공단,https://korea-pass.kr,k-pass
```

### 5. 데이터 파일 검사

```bash
kr-benefits check examples/kr_benefits_2026_12.json
kr-benefits check          # 내장 예시 데이터
```

```
OK  examples/kr_benefits_2026_12.json
  전체 10건 · 다가오는 마감 7건 (30일 이내 7건) · 상시 3건
  분야: 건강, 고용, 교통, 금융, 문화, 복지, 에너지
  - D-2 청년문화예술패스 추가발급 신청 (2026-12-10)
  - D-23 국가건강검진 수검 (2026-12-31, 매년 반복)
  ...
```

- 다가오는 마감은 **D-Day가 가까운 순서**로 보여 줍니다.
- 지난 일회성 마감은 `마감 지남 N건: id (마감일)`로 따로 모아 보여 줍니다.
- D-Day와 마감일은 `list`와 같은 규칙입니다. 매년 반복하는 혜택은 파일에 적힌 지난
  날짜 대신 **올해(또는 다음 회차) 날짜**를 보여 주고 `, 매년 반복`을 덧붙입니다.
  마감 당일은 `D-Day`입니다.

`--json`을 붙이면 같은 내용을 JSON 한 덩어리로 내보냅니다. `ok`, `count`,
`upcoming`, `soon`, `ongoing`, `categories`, `expired[]`, `soon_items[]`와 함께
`warning_count`, `warnings[]`가 들어 있어 스크립트나 표에서 바로 받아 쓰기 좋습니다.

```bash
kr-benefits check data.json --json | jq '.soon_items[] | "\(.d_day) \(.title)"'
kr-benefits check data.json --json | jq '.expired | length'
```

#### 경고 항목

데이터를 읽을 수는 있어도 아래 경우는 `check`가 **경고**로 알려 줍니다. 경고만 있으면
종료 코드는 0이고, `--strict`를 주면 경고가 하나라도 있을 때 종료 코드 1로 끝납니다.

| 경고 코드 | 뜻 |
| --- | --- |
| `missing-official-url` | `official_url`이 비어 있어 목록에 공식 안내 링크가 없습니다 |
| `repeat-yearly-without-deadline` | `repeat_yearly`가 `true`인데 `deadline`이 없어 반복이 쓰이지 않습니다 |
| `duplicate-title` | 제목이 같은 항목이 여러 건입니다(공백·대소문자 무시) |

```
  경고 2건
    - [missing-official-url] nuri: 공식 안내 주소(official_url)가 비어 있습니다
    - [duplicate-title] 제목이 같은 항목이 2건 있습니다: 같은 이름 (dup1, dup2)
```

`--json`에서는 각 경고가 `{"code", "id", "message"}` 객체로 `warnings[]`에 들어갑니다.

JSON 형식이 틀리거나 `id`가 중복되거나 날짜가 `YYYY-MM-DD`가 아니거나 정의되지 않은
필드가 있으면 어느 항목이 문제인지 알려 주고 종료 코드 `1`로 끝납니다(오류 메시지는 표준 오류).
날짜는 **`2026-12-31` 꼴만** 받습니다. `20261231`이나 `2026-12-31T00:00:00`은 Python
버전에 따라 읽히기도 하고 안 읽히기도 해서, 어디서든 같은 결과가 나오도록 막습니다.
Excel·메모장에서 저장한 **BOM이 붙은 UTF-8** 파일은 그대로 읽힙니다.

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
| `deadline` | | `YYYY-MM-DD`. `null`이면 **상시**(D-Day 없음). `20261231` 같은 다른 표기는 거부됩니다 |
| `repeat_yearly` | | `true`면 매년 같은 날짜로 반복(지난 날짜는 다음 해로 넘어감). `true`/`false` 또는 정수 `0`/`1`만 받습니다 |
| `eligibility` | | 대상·조건 요약 |
| `official_url` | | 공식 안내 페이지 (`http://` 또는 `https://`) |
| `source_org` | | 주관 기관 |

`benefits` 배열만 있으면 되고, 최상위에 `notice`, `updated_at` 같은 메모를 함께 둘 수 있습니다.
파일은 UTF-8로 저장하세요(BOM이 붙어도 읽힙니다).

위 표에 없는 필드는 조용히 무시하지 않고 오류로 거부합니다. `deadLine`·`repeatYearly`처럼
오타가 난 키가 상시 혜택으로 바뀌어 사라지는 일을 막기 위해서이고, 비슷한 필드가 있으면
`unknown field: 'deadLine' (did you mean 'deadline'?)`처럼 고칠 이름을 알려 줍니다.
`list --format json`이 덧붙이는 `effective_deadline`·`days_left`·`d_day`는 다시 읽을 때
계산 값으로 보고 무시하므로, 내보낸 JSON을 그대로 `--input`에 넣어도 됩니다.

## 포함된 예시 데이터

`examples/kr_benefits_2026_12.json`에는 2026년 12월 기준으로 공식 누리집에서
확인한 10개 항목이 들어 있습니다. 새로 넣은 항목은 2026년 12월 8일에
정부24 혜택알리미·소관 기관 누리집에서 신청 기간과 대상을 다시 확인했습니다.

| 혜택 | 분야 | 마감 | 공식 안내 |
| --- | --- | --- | --- |
| 청년문화예술패스 추가발급 신청 | 문화 | 2026-12-10 | youthculturepass.or.kr |
| 문화누리카드 지원금 사용 | 문화 | 2026-12-31 | mnuri.kr |
| 청년문화예술패스 포인트 결제 | 문화 | 2026-12-31 | youthculturepass.or.kr |
| 국가건강검진 수검 | 건강 | 2026-12-31 | nhis.or.kr |
| 에너지바우처 신규 신청 | 복지 | 2026-12-31 | energyv.or.kr |
| 소상공인·자영업자 새출발기금 채무조정 | 금융 | 2026-12-31 | newstartfund.or.kr |
| 복지할인 고효율가전 구매비용 지원 | 에너지 | 2026-12-31 | en-ter.co.kr |
| 국민내일배움카드 훈련비 지원 | 고용 | 상시 | work24.go.kr |
| 카드포인트 통합조회·계좌입금 | 금융 | 상시 | cardpoint.or.kr |
| K-패스 대중교통 환급 | 교통 | 상시 | korea-pass.kr |

> ⚠️ 예시 데이터는 도구 사용법을 보여 주기 위한 것입니다. 제도와 기한은
> 예고 없이 바뀌므로, 실제 신청 전에는 반드시 `official_url`의 공식 안내를
> 확인하세요. 이 저장소는 정부 기관과 무관합니다.

## 개발

```bash
python -m pytest          # 185개 테스트
```

- `src/kr_benefits_watcher/models.py` — 데이터 모델과 JSON 검증(엄격한 `YYYY-MM-DD`, BOM 허용, 모르는 필드 거부와 오타 제안)
- `src/kr_benefits_watcher/tracker.py` — D-Day 계산, 필터·검색, Markdown·JSON·CSV 요약, 경고 점검(`lint_benefits`)
- `src/kr_benefits_watcher/ics.py` — RFC 5545 `.ics` 생성(줄바꿈·이스케이프·`VALARM` 알림 포함)
- `src/kr_benefits_watcher/cli.py` — `list` / `export-ics` / `check`

테스트는 의존성 없이 로컬에서 돌아갑니다(`pytest`만 필요). `tests/test_models.py`는
데이터 검증과 날짜 파싱, `test_tracker.py`는 D-Day·필터·검색·CSV·경고, `test_ics.py`는
캘린더 형식과 알림, `test_cli.py`·`test_export.py`는 명령줄 동작을 확인합니다.
CI는 아직 포함되어 있지 않으니, 필요하면 `.github/workflows/ci.yml`에 Python
3.10·3.11·3.12 매트릭스로 `python -m pytest`를 실행하는 워크플로를 추가하면 됩니다.

## 라이선스

MIT © 2026 bhccy — [LICENSE](LICENSE)
