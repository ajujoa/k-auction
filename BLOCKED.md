# 🚫 차단(BLOCKED) 정책 — courtauction.go.kr

> **⚠️ 프로젝트 수정/업데이트 시 이 파일을 반드시 먼저 읽을 것.**
> 이 정책을 무시한 코드 변경은 IP 차단(약 1시간)을 초래하며, 자동 재시도는 차단을 연장시킨다.

---

## 대상 사이트

- **법원경매정보**: `https://www.courtauction.go.kr`
- 자동화 호출에 매우 민감함 (안티봇 가드 `data.ipcheck`)

---

## 필수 규칙

### 1. 호출 간 대기 (Rate Limiting)

| 항목 | 값 | 비고 |
|------|-----|------|
| 최소 대기 | **2초** | `--min-delay-ms 3000` 권장 |
| Jitter | **0~1초** | 랜덤 지연 추가 |
| 권장 설정 | **3초 + jitter** | 보수적 운영 |

```python
# crawler.py 내 구현 예시
import time
import random

MIN_DELAY = 3.0        # 초
JITTER_MAX = 1.0       # 초

def respect_rate_limit():
    delay = MIN_DELAY + random.uniform(0, JITTER_MAX)
    time.sleep(delay)
```

### 2. 세션 호출 Budget

| 항목 | 값 |
|------|-----|
| 기본 budget | **10회/세션** |
| 보수적 운영 | **5회/세션** |

```python
class CallBudgetExceeded(Exception):
    pass

class AuctionCrawler:
    def __init__(self, max_calls: int = 5):
        self.max_calls = max_calls
        self.call_count = 0

    def _check_budget(self):
        if self.call_count >= self.max_calls:
            raise CallBudgetExceeded(
                f"세션 호출 budget 초과: {self.max_calls}회"
            )
```

### 3. BLOCKED 감지 및 처리

**다음 조건 중 하나라도 만족하면 즉시 BLOCKED:**

| 조건 | 감지 방법 |
|------|-----------|
| `data.ipcheck === false` | JSON 응답의 `ipcheck` 필드 확인 |
| 응답에 "차단" 문자열 포함 | 응답 본문/text 검사 |
| HTTP 403 / 429 | 상태 코드 확인 |

```python
class BlockedError(Exception):
    """IP가 차단됨. 자동 재시도 금지. 약 1시간 대기 필요."""
    pass

def detect_block(response) -> None:
    # 조건 1: ipcheck 필드
    try:
        data = response.json()
        if data.get("ipcheck") is False:
            raise BlockedError("IP 차단 감지: ipcheck=false")
    except (ValueError, AttributeError):
        pass

    # 조건 2: "차단" 문자열
    if "차단" in response.text:
        raise BlockedError("IP 차단 감지: 응답에 '차단' 포함")

    # 조건 3: HTTP 상태 코드
    if response.status_code in (403, 429):
        raise BlockedError(f"IP 차단 감지: HTTP {response.status_code}")
```

### 4. 차단 시 행동

```python
# ✅ 올바른 처리
try:
    result = crawler.search_notices(...)
except BlockedError:
    logger.error("BLOCKED: courtauction.go.kr IP 차단. 약 1시간 대기 필요.")
    # 자동 재시도 하지 않음
    raise  # 또는 크론 알림 후 graceful exit

# ❌ 절대 금지: 자동 재시도
# except BlockedError:
#     time.sleep(60)
#     retry()  # 차단 연장됨!
```

---

## 차단 복구

- 같은 IP로 약 **1시간** 대기
- 다른 IP로 전환하거나
- 직접 브라우저로 `courtauction.go.kr` 접속 → 차단 해제 화면 통과

---

## 프로젝트 변경 시 체크리스트

코드 변경/기능 추가 시 다음을 확인:

- [ ] 호출 간 대기가 2초 미만으로 줄어들지 않았는가?
- [ ] 세션 budget이 우회되지 않는가?
- [ ] BLOCKED 감지 로직이 모든 응답 경로에 적용되었는가?
- [ ] BLOCKED 시 자동 재시도가 발생하지 않는가?
- [ ] 병렬 호출이 도입되지 않았는가? (동시 요청 = 즉시 차단)

---

## 근거

[k-skill court-auction-notice-search](https://github.com/NomaDamas/k-skill/blob/main/docs/features/court-auction-notice-search.md)

> `courtauction.go.kr` 은 자동화 호출에 매우 민감해서 빠른 연속 조회 시 IP가 약 1시간 차단됩니다.
