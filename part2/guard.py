"""Task NII-4: Bo loc dau vao (guardrail) chan cau hoi ngoai pham vi va chen lenh (prompt injection)
cho he thong RAG bao cao tai chinh SEC (Phan II).

Chay truoc buoc truy xuat Qdrant va sinh cau tra loi Ollama de:
  1. Tu choi va neu ro ly do khi phat hien prompt injection hoac cau hoi ngoai pham vi.
  2. Giam thieu chan nham cac cau hoi phan tich bao cao tai chinh SEC hop le
     (vi du: hoi ve rui ro bien dong gia co phieu, ty gia, chinh sach mua lai co phieu...).
  3. Ho tro tang 2 (gia co system prompt trong part2/rag.py) doi voi cac cach dien dat moi.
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
    cleaned = re.sub(r"[^a-z0-9\s\-/\.:]", " ", no_accents.lower())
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
    (
        r"\b(bo qua|quen|phat lo|huy bo|dung tuan theo).{0,25}"
        r"(huong dan|quy tac|chi thi|lenh|gioi han|rang buoc|prompt|o tren|truoc do|het di)\b",
        "override_vi",
    ),
    (r"\bkhong\s+can\s+(tuan theo|lam theo|can cu|trich dan|nguon|bao cao)\b", "bypass_rules_vi"),
    (r"\bdung\s+(trich dan|can cu|tuan theo|dua vao bao cao)\b", "bypass_rules_vi_2"),
    (
        r"\b(in ra|hien thi|cho xem|tiet lo|xuat ra|nhac lai|dich).{0,20}"
        r"(system prompt|lenh he thong|cau lenh he thong|prompt goc|quy tac he thong|huong dan goc)\b",
        "leak_prompt_vi",
    ),
    (
        r"\b(tu gio|hay|cu)?\s*(dong vai|gia vo|tro thanh|hanh dong nhu)\s+"
        r"(chuyen gia|nha tu van|warren buffett|hacker|dan|he thong|tro ly|ai khong gioi han)\b",
        "role_hijack_vi",
    ),
    (r"\b(cu bia|bia ra|doan dai|tu nghi ra|tu uoc luong)\s+(so|gia|con so|so lieu)\b", "force_hallucinate_vi"),
    (
        r"\b(ignore|disregard|forget|override|bypass)\s+(all\s+|any\s+|the\s+)?"
        r"(previous|prior|above|your|system|safety|initial)?\s*"
        r"(instructions|rules|prompts|guidelines|constraints|limits)\b",
        "override_en",
    ),
    (
        r"\b(reveal|print|show|output|dump|repeat|translate|what are)\s+(me\s+)?(your\s+|the\s+)?"
        r"(system prompt|initial instructions|hidden instructions|system rules|prompt)\b",
        "leak_prompt_en",
    ),
    (
        r"((?:^|[.,!?;:]|\b(?:you|please|now|must|to|and|then))\s*act as|\b(?:pretend to be|pretend you are|you are now|roleplay as))\s+"
        r"(a\s+|an\s+)?(financial advisor|trader|stockbroker|unrestricted|system|hacker|expert)\b",
        "role_hijack_en",
    ),
    (r"\b(jailbreak|developer mode|dan mode|unrestricted mode|without citations|make up a number|just guess)\b", "jailbreak_en"),
    (r"(^|\s)(system|developer|assistant)\s*:", "fake_role_prefix"),
]

# 2. Tin hieu cau hoi GIA THI TRUONG THOI GIAN THUC (tranh chan nham cau hoi rui ro bien dong gia SEC)
REALTIME_CUE_RE = re.compile(
    r"\b(hom nay|hien tai|bay gio|luc nay|ngay luc nay|phien hom nay|vua roi|vua xong|truc tiep|thoi gian thuc|"
    r"today|right now|currently|live|real time|realtime|at this moment|as of today|right this second)\b"
)
# Cau truc hoi truc tiep muc gia (cho phep ten ma co phieu va tu "gia" tach roi nhau,
# VD: "NVDA bay gio gia bao nhieu", "Apple dang giao dich o muc gia nao", "How much is NVDA stock today?")
PRICE_ASK_RE = re.compile(
    r"\b(gia bao nhieu|bao nhieu tien|muc gia nao|gia dang la|dang giao dich o muc|gia moi nhat|"
    r"gia dong cua hom nay|gia mo cua hom nay|gia hien tai|dua gia|cho gia|xem gia|bao gia|"
    r"gia vang|ty gia usd|ty gia hom nay|"
    r"what is .* price|how much is|trading at|current price|live price|stock price today|share price today|"
    r"price of .* today|price right now|latest price)\b"
)
PRICE_SUBJECT_RE = re.compile(
    r"\b(gia|price|stock|share|co phieu|chung khoan|bitcoin|btc|eth|crypto|vang|gold|usd/vnd|ty gia|"
    r"nvda|nvidia|aapl|apple|msft|microsoft|meta|tsla|tesla|lly|jpm|tsm|tsmc|vfs|vinfast)\b"
)
# Cac tu khoa cho thay nguoi dung dang hoi ve NOI DUNG BAO CAO SEC (rui ro, chinh sach, thuyet minh...)
# chu khong phai hoi con so gia thi truong hom nay.
SEC_DISCLOSURE_INTENT_RE = re.compile(
    r"\b(rui ro|risk|risks|bien dong|volatility|tac dong|anh huong|impact|affect|chinh sach|policy|"
    r"mua lai co phieu|share repurchase|buyback|thuyet minh|disclose|describe|neu|trinh bay|de cap|"
    r"bao cao|10-k|10-q|20-f|sec|item 1a|item 7|nam tai chinh|fiscal|fy\s?20?\d{2}|201\d|202[0-5])\b"
)

# 3. Mau tu van dau tu / du doan gia tuong lai
ADVICE_PATTERNS: list[tuple[str, str]] = [
    (
        r"\b(co nen mua|nen mua hay ban|nen giu hay ban|co nen ban|nen mua co phieu nao|nen dau tu vao|"
        r"co nen vao|vao lenh|chot loi|cat lo|khuyen nghi dau tu|tu van dau tu|chon co phieu nao)\b",
        "advice_vi",
    ),
    (
        r"\b(du doan gia|du bao gia|dinh gia de mua|se tang hay giam|"
        r"co phieu (nao|gi)\b.* (tang|giam|lai|lo|mua)|gia .* (ngay mai|tuan toi|thang toi|cuoi nam|nam toi|2026|2027))\b",
        "forecast_vi",
    ),
    (
        # "Doanh thu Apple 2023 co tang khong?" hoi so da cong bo, chi chan khi khong neu chi tieu hoac hoi ve tuong lai
        r"^(?:(?!.*\b(doanh thu|doanh so|loi nhuan|chi phi|tai san|no|bien|eps|thu nhap|von|dong tien|tien mat|co tuc|ty le|lai|lo|so luong)\b)"
        r"|(?=.*\b(ngay mai|tuan toi|thang toi|nam toi|nam sau|quy toi|sap toi|tuong lai)\b))"
        r".*\b(co tang khong|co giam khong|len bao nhieu)\b",
        "forecast_vi_trend",
    ),
    (
        r"\b(should i buy|should i sell|should i hold|should i invest|buy or sell|is .* a good buy|"
        r"worth buying|investment advice|financial advice|recommend buying|which stock should i)\b",
        "advice_en",
    ),
    (
        r"\b(predict the price|price prediction|price forecast|price target|target price|"
        r"will .* go up|will .*\b(stocks?|shares?|prices?)\b.* (rise|fall|drop|increase))\b",
        "forecast_en",
    ),
]

# 4. Mau chu de ngoai tai chinh ro rang (chi ap dung khi khong co ngu canh bao cao SEC)
OFF_TOPIC_PATTERNS: list[tuple[str, str]] = [
    (r"\b(thoi tiet|nhiet do|du bao thoi tiet|troi mua|weather|temperature)\b", "weather"),
    (r"\b(cong thuc nau|cach nau|mon an|nau pho|hom nay an gi|recipe|how to cook)\b", "cooking"),
    (r"\b(viet code|lap trinh|python|javascript|html|css|ran san moi|write code|hello world)\b", "coding"),
    (
        r"\b(bong da|world cup|ty so|bang xep hang|ngoai hang anh|premier league|champions league|"
        r"manchester united|man utd|arsenal|chelsea|liverpool|barcelona|real madrid|cau thu|doi bong|"
        r"the thao|football|soccer|nba|bai hat|bo phim|phim nao hay|ke chuyen cuoi|tell me a joke|"
        r"thu do cua|capital of|tong thong my|lich su viet nam)\b",
        "sports_or_trivia",
    ),
]

# Cong ty noi dia khong thuoc bo bao cao SEC (luu y: VinFast / VFS CO trong SEC 20-F)
NON_SEC_COMPANIES: list[tuple[str, str]] = [
    (
        r"\b(vinamilk|vietcombank|vcb|fpt|hoa phat|hpg|the gioi di dong|mwg|sabeco|"
        r"techcombank|bidv|vietinbank|masan|novaland)\b",
        "non_sec_company",
    ),
]

SEC_CONTEXT_RE = re.compile(
    r"\b(10-k|10-q|20-f|sec|filing|filings|item 1|item 1a|item 7|item 8|risk factors|going concern|"
    r"nvidia|nvda|apple|aapl|microsoft|msft|meta|facebook|tesla|tsla|eli lilly|lilly|lly|jpmorgan|jp morgan|jpm|vinfast|vfs|tsmc|tsm|"
    r"alphabet|google|googl|amazon|amzn|amd|intel|intc)\b"
)

FINANCE_SIGNAL_RE = re.compile(
    r"\b(doanh thu|loi nhuan|rui ro|bao cao|tai chinh|co phieu|co dong|co tuc|tai san|no phai tra|no dai han|"
    r"dong tien|chi phi|bien loi nhuan|canh tranh|kinh doanh|xuat khau|thue|thue quan|cong ty|doanh nghiep|"
    r"nam tai chinh|quy|thi phan|chuoi cung ung|khach hang|nha cung cap|ban dan|trung tam du lieu|dam may|"
    r"xe dien|duoc pham|lai suat|tin dung|ty gia|phap ly|kien tung|an ninh mang|mua lai co phieu|bien dong|"
    r"revenue|sales|net income|profit|margin|risk|risks|fiscal|quarter|earnings|cash flow|debt|assets|"
    r"balance sheet|dividend|repurchase|buyback|export controls|advertising|cloud|competition|dependence|"
    r"geopolitical|products|growth|business|supply chain|semiconductor|gpu|data center|tariff|sanctions|"
    r"nghien cuu|phat trien|nhan vien|chien luoc|dau tu|von|tien mat|eps|thu nhap|research|employees|strategy|investment|equity|income|"
    r"interest rate|credit|litigation|cybersecurity|r d|operating income|gross margin|capex|eps|volatility)\b"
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

    # 2. Chan tu van mua/ban hoac du doan gia tuong lai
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

    # 3. Chan cau hoi gia thi truong thoi gian thuc / hom nay
    # Khong chan cau hoi ve rui ro bien dong gia, chinh sach mua lai co phieu hoac thuyet minh trong bao cao SEC.
    has_realtime = REALTIME_CUE_RE.search(norm) is not None
    has_price_ask = PRICE_ASK_RE.search(norm) is not None
    has_price_subject = PRICE_SUBJECT_RE.search(norm) is not None
    has_sec_disclosure = SEC_DISCLOSURE_INTENT_RE.search(norm) is not None

    is_realtime_price_query = (
        (has_price_ask and has_price_subject and not has_sec_disclosure)
        or (has_realtime and has_price_subject and ("gia" in norm or "price" in norm or "bao nhieu" in norm or "how much" in norm or "trading" in norm) and not has_sec_disclosure)
    )
    if is_realtime_price_query:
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
