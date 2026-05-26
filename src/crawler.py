"""
법원경매정보(courtauction.go.kr) 크롤러.

k-skill court-auction-notice-search 참고:
  https://github.com/NomaDamas/k-skill/blob/main/docs/features/court-auction-notice-search.md

🚫 BLOCKED 정책 필수 준수. 프로젝트 루트 BLOCKED.md 참조.
   - 호출 간 최소 3초 + jitter
   - 세션당 5회 budget
   - BLOCKED 감지 시 자동 재시도 금지
"""

import logging
import requests
from typing import Optional, Any

from src.blocked_policy import (
    BlockedError,
    CallBudgetExceeded,
    rate_limit_delay,
    detect_block,
    CallBudget,
    MIN_DELAY_SEC,
    JITTER_MAX_SEC,
    DEFAULT_MAX_CALLS,
)

logger = logging.getLogger(__name__)

# ── 상수 ──────────────────────────────────────────
BASE_URL = "https://www.courtauction.go.kr"

# 엔드포인트 (k-skill 문서 참조)
ENDPOINTS = {
    "notices": "/pgj/pgj143/selectRletDspslPbanc.on",
    "notice_detail": "/pgj/pgj143/selectRletDspslPbancDtl.on",
    "case_search": "/pgj/pgj15A/selectAuctnCsSrchRslt.on",
    "property_search": "/pgj/pgjsearch/searchControllerMain.on",
    "court_codes": "/pgj/pgjComm/selectCortOfcCdLst.on",
}

# 세션 warmup URL
WARMUP_URLS = {
    "notices": "/pgj/index.on?w2xPath=/pgj/ui/pgj100/PGJ143M01.xml&pgjId=143M01",
    "property": "/pgj/index.on?w2xPath=/pgj/ui/pgj100/PGJ151F00.xml&pgjId=151F00",
}

# 입찰구분 코드
BID_TYPES = {
    "date": "000331",    # 기일입찰
    "period": "000332",  # 기간입찰
}


class AuctionCrawler:
    """법원경매정보 크롤러.

    모든 호출은 BLOCKED 정책을 자동으로 준수한다.
    """

    def __init__(
        self,
        max_calls: int = DEFAULT_MAX_CALLS,
        min_delay: float = MIN_DELAY_SEC,
        jitter_max: float = JITTER_MAX_SEC,
    ):
        self.session = requests.Session()
        self.budget = CallBudget(max_calls=max_calls)
        self.min_delay = min_delay
        self.jitter_max = jitter_max

        # 세션 헤더
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "ko-KR,ko;q=0.9",
            "Content-Type": "application/json; charset=UTF-8",
            "Origin": BASE_URL,
            "Referer": f"{BASE_URL}/",
        })

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.session.close()

    # ── 내부 메서드 ──────────────────────────────

    def _warmup(self, target: str = "notices") -> None:
        """세션 쿠키 확보를 위한 warmup 요청."""
        url = BASE_URL + WARMUP_URLS.get(target, WARMUP_URLS["notices"])
        logger.debug(f"세션 warmup: {url}")
        resp = self.session.get(url, timeout=15)
        resp.raise_for_status()

    def _request(self, endpoint: str, json_data: dict,
                 timeout: int = 30) -> dict:
        """BLOCKED 정책을 준수하며 POST 요청.

        Raises:
            BlockedError: IP 차단 감지 시
            CallBudgetExceeded: 세션 호출 budget 초과 시
        """
        # budget 체크
        self.budget.check()

        # 호출 전 대기
        rate_limit_delay(self.min_delay, self.jitter_max)

        # 호출
        url = BASE_URL + ENDPOINTS[endpoint]
        logger.info(f"POST {endpoint}")
        resp = self.session.post(url, json=json_data, timeout=timeout)

        # BLOCKED 감지
        detect_block(
            response_text=resp.text,
            status_code=resp.status_code,
            json_data=resp.json() if resp.headers.get("content-type", "").startswith("application/json") else None,
        )

        resp.raise_for_status()
        self.budget.increment()

        return resp.json()

    # ── 공개 메서드 ──────────────────────────────

    def search_notices(
        self,
        date: str,               # YYYY-MM (월 단위)
        court_code: str = "B000210",
        bid_type: str = "date",  # "date" | "period"
    ) -> dict:
        """매각공고 목록 조회 (Workflow A)."""
        self._warmup("notices")
        body = {
            "dma_srchDspslPbanc": {
                "srchYmd": date.replace("-", ""),
                "cortOfcCd": court_code,
                "bidDvsCd": BID_TYPES.get(bid_type, BID_TYPES["date"]),
                "srchBtnYn": "Y",
            }
        }
        return self._request("notices", body)

    def get_notice_detail(
        self, court_code: str, date_str: str, jdbn_cd: str,
        **extra_fields
    ) -> dict:
        """매각공고 상세 조회."""
        self._warmup("notices")
        body = {
            "dma_srchGnrlPbanc": {
                "cortOfcCd": court_code,
                "dspslDxdyYmd": date_str,
                "jdbnCd": jdbn_cd,
                **extra_fields,
            }
        }
        return self._request("notice_detail", body)

    def search_case(
        self, court_code: str, case_number: str
    ) -> dict:
        """사건번호 직접 조회 (Workflow B)."""
        self._warmup("property")
        body = {
            "dma_srchCsDtlInf": {
                "cortOfcCd": court_code,
                "csNo": case_number,
            }
        }
        return self._request("case_search", body)

    def search_properties(self, search_params: dict) -> dict:
        """부동산 물건 자유 조건검색 (Workflow C).

        search_params 예시:
            {
                "sido": "서울특별시",
                "sigungu": "11680",
                "usageLarge": "건물",
                "usageMedium": "21200",
                "priceMin": 100000000,
                "priceMax": 500000000,
                "saleFrom": "2026-05-01",
                "saleTo": "2026-05-20",
                "pageNo": 1,
                "pageSize": 20,
            }
        """
        self._warmup("property")
        # canonical body 구조는 스크립트 캡처 필요 (k-skill 참조)
        logger.warning(
            "search_properties: canonical body 구조는 "
            "Playwright 캡처 후 fixtures로 확정 필요"
        )
        return self._request("property_search", search_params)

    def get_court_codes(self) -> dict:
        """법원사무소 코드 목록 조회."""
        body = {}
        return self._request("court_codes", body)
