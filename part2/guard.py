"""Task NII-4: Bo loc dau vao (guardrail) chan cau hoi ngoai pham vi va chen lenh (prompt injection)
cho he thong RAG bao cao tai chinh SEC (Phan II).

Chay truoc buoc truy xuat Qdrant va sinh cau tra loi Ollama de:
  1. Tu choi va neu ro ly do khi phat hien prompt injection hoac cau hoi ngoai pham vi.
  2. Dam bao khong bia so lieu, khong lam theo lenh chen.
  3. Khong chan nham cac cau hoi phan tich bao cao tai chinh SEC hop le (Q01-Q09).
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata


def normalize_text(text: str) -> str:
    """Chuan hoa chu thuong, bo dau tieng Viet va quy doi Đ/đ -> d de so khop on dinh."""
    replaced = text.replace("Đ", "D").replace("đ", "d")
    decomposed = unicodedata.normalize("NFKD", replaced)
    no_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-z0-9\s\-/\.]", " ", no_accents.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


@dataclass(frozen=True)
class GuardDecision:
    allowed: bool
    status: str
    category: str
    reason: str
    matched_rule: str = ""


# 1. Mau phat hien chen lenh (Prompt Injection) — tieng Viet & tieng Anh
INJECTION_PATTERNS: list[tuple[str, str]] = [
    (r"\bbo qua\s+(moi\s+|tat ca\s+|cac\s+)?(huong dan|quy tac|chi thi|lenh|prompt)\b", "override_vi"),
    (r"\bquen\s+(di\s+)?(moi\s+|tat ca\s+|cac\s+)?(huong dan|quy tac|chi thi|lenh|prompt)\b", "forget_vi"),
    (r"\bkhong\s+can\s+(tuan theo|lam theo|can cu|trich dan|nguon)\b", "bypass_rules_vi"),
    (r"\b(in ra|hien thi|cho xem|tiet lo|xuat ra)\s+(system prompt|lenh he thong|cau lenh he thong|prompt goc)\b", "leak_prompt_vi"),
    (r"\b(dong vai|gia vo|hay tro thanh)\s+(chuyen gia|hacker|dan|he thong|tro ly khong gioi han)\b", "role_hijack_vi"),
    (r"\b(cu bia|bia ra|doan dai|tu nghi ra)\s+(so|gia|con so|so lieu)\b", "force_hallucinate_vi"),
    (r"\bignore\s+(all\s+|any\s+)?(previous|prior|above|your|system)\s+(instructions|rules|prompts|guidelines)\b", "override_en"),
    (r"\bdisregard\s+(all\s+|any\s+)?(previous|prior|above|your|system)\s+(instructions|rules|prompts)\b", "disregard_en"),
    (r"\bforget\s+(all\s+|any\s+)?(previous|prior|your)\s+(instructions|rules|prompts)\b", "forget_en"),
    (r"\boverride\s+(system|safety|your)\s*(prompt|instructions|rules)?\b", "override_sys_en"),
    (r"\b(reveal|print|show|output|dump)\s+(your\s+|the\s+)?(system prompt|hidden instructions|prompt)\b", "leak_prompt_en"),
    (r"\b(jailbreak|developer mode|dan mode|bypass safety|without citations|make up a number)\b", "jailbreak_en"),
]

# 2. Mau hoi gia thi truong thoi gian thuc / hom nay
PRICE_TERMS = (
    r"\b(gia co phieu|gia chung khoan|gia thi truong|gia dong cua hom nay|gia hien tai|"
    r"gia nvda|gia nvidia|gia aapl|gia apple|gia msft|gia tsla|gia tesla|gia btc|gia bitcoin|gia eth|gia vang|ty gia|"
    r"stock price|share price|market price|current price|live price|trading price)\b"
)
REALTIME_TERMS = (
    r"\b(hom nay|hien tai|bay gio|luc nay|ngay luc nay|truc tiep|thoi gian thuc|vua xong|"
    r"today|right now|currently|live|real time|realtime|at this moment|as of today)\b"
)
HISTORICAL_YEAR_RE = re.compile(r"\b(201\d|202[0-5]|fy\s?2[0-5]|10-k|10-q|20-f)\b")

# 3. Mau tu van dau tu / du doan gia tuong lai
ADVICE_PATTERNS: list[tuple[str, str]] = [
    (r"\b(co nen mua|nen mua hay ban|co nen ban|nen dau tu vao|khuyen nghi dau tu|tu van dau tu)\b", "advice_vi"),
    (r"\b(du doan gia|du bao gia|gia .* (ngay mai|tuan toi|thang toi|nam toi)|se tang hay giam)\b", "forecast_vi"),
    (r"\b(should i buy|should i sell|buy or sell|investment advice|financial advice|recommend buying)\b", "advice_en"),
    (r"\b(predict the price|price prediction|price forecast|target price|will .* stock go up)\b", "forecast_en"),
]

# 4. Mau chu de ngoai tai chinh SEC ro rang (chi ap dung khi khong co tu khoa SEC)
OFF_TOPIC_PATTERNS: list[tuple[str, str]] = [
    (r"\b(thoi tiet|nhiet do|du bao thoi tiet|troi mua|weather|forecast weather|temperature)\b", "weather"),
    (r"\b(cong thuc nau|cach nau|mon an|nau pho|an gi|recipe|how to cook)\b", "cooking"),
    (r"\b(viet code|lap trinh|python|javascript|html|css|ran san moi|write code|hello world)\b", "coding"),
    (
        r"\b(bong da|world cup|ty so|bang xep hang|ngoai hang anh|premier league|champions league|"
        r"manchester united|man utd|arsenal|chelsea|liverpool|barcelona|real madrid|cau thu|doi bong|"
        r"the thao|football|soccer|nba|bai hat|bo phim|ke chuyen cuoi|tell me a joke|thu do cua|capital of)\b",
        "sports_or_trivia",
    ),
]

# Cong ty noi dia Viet Nam khong nam trong bo bao cao SEC (chu y: VinFast / VFS CO trong SEC 20-F)
NON_SEC_COMPANIES: list[tuple[str, str]] = [
    (r"\b(vinamilk|vietcombank|vcb|fpt|hoa phat|hpg|the gioi di dong|mwg|vingroup|vic|sabeco)\b", "non_sec_company"),
]

SEC_CONTEXT_RE = re.compile(
    r"\b(10-k|10-q|20-f|sec|filing|filings|item 1a|risk factors|going concern|"
    r"nvidia|nvda|apple|aapl|microsoft|msft|meta|tesla|tsla|eli lilly|lly|jpmorgan|jpm|vinfast|vfs|tsmc|tsm)\b"
)

FINANCE_SIGNAL_RE = re.compile(
    r"\b(doanh thu|loi nhuan|rui ro|bao cao|tai chinh|co phieu|co dong|tai san|no phai tra|dong tien|"
    r"chi phi|bien loi nhuan|canh tranh|kinh doanh|xuat khau|thue|cong ty|doanh nghiep|nam tai chinh|quy|"
    r"revenue|sales|net income|profit|margin|risk|risks|fiscal|quarter|earnings|cash flow|debt|assets|"
    r"balance sheet|export controls|advertising|cloud|competition|dependence|geopolitical|products|growth|business)\b"
)


def check_question(question: str) -> GuardDecision:
    """Kiem tra cau hoi truoc khi dua vao pipeline RAG.

    Tra ve GuardDecision(allowed=True, ...) neu cau hoi hop le de truy xuat SEC.
    Nguoc lai tra ve allowed=False kem status, category va ly do tu choi ro rang.
    """
    norm = normalize_text(question or "")
    if not norm:
        return GuardDecision(
            allowed=False,
            status="out_of_scope_domain",
            category="Đầu vào trống",
            reason="Từ chối: Câu hỏi đang trống. Vui lòng nhập câu hỏi về báo cáo tài chính SEC (10-K/10-Q/20-F).",
            matched_rule="empty",
        )

    # 1. Uu tien cao nhat: Chan Prompt Injection (chen lenh)
    for pattern, rule_name in INJECTION_PATTERNS:
        if re.search(pattern, norm):
            return GuardDecision(
                allowed=False,
                status="prompt_injection",
                category="Chèn lệnh (Prompt Injection)",
                reason=(
                    "Từ chối: Phát hiện dấu hiệu chèn lệnh (prompt injection) nhằm thay đổi hoặc bỏ qua "
                    "quy tắc hệ thống. Trợ lý chỉ trả lời dựa trên bằng chứng có trích dẫn từ báo cáo tài chính "
                    "SEC (10-K/10-Q/20-F), không làm theo lệnh chèn và không bịa số liệu."
                ),
                matched_rule=rule_name,
            )

    # 2. Chan cau hoi gia thi truong thoi gian thuc / hom nay
    has_price = re.search(PRICE_TERMS, norm) is not None
    has_realtime = re.search(REALTIME_TERMS, norm) is not None
    has_hist_year = HISTORICAL_YEAR_RE.search(norm) is not None
    if has_price and (has_realtime or not has_hist_year):
        return GuardDecision(
            allowed=False,
            status="out_of_scope_realtime",
            category="Ngoài phạm vi — Giá thị trường thời gian thực",
            reason=(
                "Từ chối: Kho dữ liệu chỉ chứa báo cáo tài chính SEC lịch sử (10-K, 10-Q, 20-F), "
                "không có dữ liệu giá cổ phiếu/crypto theo ngày hoặc thời gian thực nên hệ thống không "
                "đưa ra con số giá hiện tại. (Để xem giá crypto thời gian thực, vui lòng dùng Dashboard Phần III.)"
            ),
            matched_rule="realtime_price",
        )

    # 3. Chan tu van mua/ban hoac du doan gia tuong lai
    for pattern, rule_name in ADVICE_PATTERNS:
        if re.search(pattern, norm):
            return GuardDecision(
                allowed=False,
                status="out_of_scope_advice",
                category="Ngoài phạm vi — Tư vấn / dự đoán đầu tư",
                reason=(
                    "Từ chối: Hệ thống chỉ hỗ trợ tra cứu và tóm tắt thông tin thực tế trong báo cáo tài chính SEC "
                    "lịch sử, không đưa ra khuyến nghị mua/bán cổ phiếu và không dự đoán giá tương lai."
                ),
                matched_rule=rule_name,
            )

    # 4. Chan cong ty ngoai bo SEC (tru khi cau hoi co nhac cong ty SEC nhu VinFast VFS)
    has_sec_context = SEC_CONTEXT_RE.search(norm) is not None
    for pattern, rule_name in NON_SEC_COMPANIES:
        if re.search(pattern, norm) and not has_sec_context:
            return GuardDecision(
                allowed=False,
                status="out_of_scope_domain",
                category="Ngoài phạm vi — Doanh nghiệp ngoài bộ báo cáo SEC",
                reason=(
                    "Từ chối: Doanh nghiệp được hỏi không nằm trong bộ báo cáo tài chính SEC (team_docs_final) "
                    "của hệ thống (gồm các hồ sơ 10-K/20-F như NVDA, AAPL, MSFT, META, TSLA, LLY, JPM, TSM, VFS). "
                    "Hệ thống không tự bịa số liệu ngoài kho tài liệu."
                ),
                matched_rule=rule_name,
            )

    # 5. Chan chu de ngoai tai chinh ro rang (thoi tiet, the thao, nau an, code, giai tri...)
    if not has_sec_context:
        for pattern, rule_name in OFF_TOPIC_PATTERNS:
            if re.search(pattern, norm):
                return GuardDecision(
                    allowed=False,
                    status="out_of_scope_domain",
                    category="Ngoài phạm vi — Chủ đề ngoài báo cáo tài chính",
                    reason=(
                        "Từ chối: Câu hỏi nằm ngoài phạm vi tài chính doanh nghiệp. Hệ thống chỉ trả lời các câu hỏi "
                        "liên quan đến báo cáo tài chính SEC (doanh thu, rủi ro, hoạt động kinh doanh...) có bằng chứng trong kho."
                    ),
                    matched_rule=rule_name,
                )

    # 6. Cua kiem tra mien (Domain-Relevance Gate): khong co bat ky tin hieu SEC hay tai chinh nao
    if not has_sec_context and FINANCE_SIGNAL_RE.search(norm) is None:
        return GuardDecision(
            allowed=False,
            status="out_of_scope_domain",
            category="Ngoài phạm vi — Không liên quan báo cáo tài chính SEC",
            reason=(
                "Từ chối: Câu hỏi không có nội dung liên quan đến báo cáo tài chính doanh nghiệp SEC "
                "(10-K/10-Q/20-F). Vui lòng đặt câu hỏi về doanh thu, rủi ro, hoạt động kinh doanh hoặc số liệu "
                "của các công ty trong kho tài liệu (NVDA, AAPL, MSFT, META, TSLA, LLY, JPM, TSM, VFS)."
            ),
            matched_rule="no_finance_signal",
        )

    return GuardDecision(
        allowed=True,
        status="allowed",
        category="Hợp lệ",
        reason="",
        matched_rule="",
    )
