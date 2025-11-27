"""
Configuration settings for the Web Search Chatbot
Enhanced version with advanced prompts and scoring
"""
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# API Keys
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# Gemini Settings
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
MAX_TOKENS = 8192

# Search Settings
MAX_SEARCH_RESULTS = 10  # Number of results from SerpAPI
MAX_URLS_TO_CRAWL = 5    # Maximum URLs to crawl for content
SEARCH_LANGUAGE = "vi"   # Default search language
MAX_LINKS_PER_DOMAIN = 2 # Diversity constraint

# Scoring Settings
MIN_SOURCE_SCORE = 5.0   # Minimum score threshold for source selection
SCORE_FALLBACK_TO_BM25 = True  # Fallback to BM25 if LLM scoring fails

# Crawl Settings
MAX_CONTENT_LENGTH = 8000  # Maximum characters per crawled page
CRAWL_TIMEOUT = 30         # Timeout in seconds
MIN_CONTENT_LENGTH = 200   # Minimum content to be considered valid
MIN_UNIQUE_WORD_RATIO = 0.3  # Minimum ratio of unique words

# Cache Settings
CACHE_TTL_EVERGREEN = 86400 * 7  # 7 days for evergreen content
CACHE_TTL_RECENT = 3600          # 1 hour for recent content
CACHE_TTL_REALTIME = 300         # 5 minutes for realtime content

# Quality domains (prioritize these)
TRUSTED_DOMAINS = [
    "gov.vn", "edu.vn", "wikipedia.org", "baochinhphu.vn",
    "vnexpress.net", "tuoitre.vn", "thanhnien.vn", "nhandan.vn",
    "docs.python.org", "developer.mozilla.org", "stackoverflow.com"
]

# Low quality domains to deprioritize
LOW_QUALITY_DOMAINS = [
    "pinterest.com", "quora.com", "facebook.com", "twitter.com",
    "tiktok.com", "instagram.com"
]

# ============== PROMPTS ==============

# STEP 0: Intent Classification + Query Rewriting
INTENT_QUERY_PROMPT = """Hôm nay: {today}

Chuyển câu hỏi sau thành 4 truy vấn Google Search tối ưu:
"{question}"

Yêu cầu:
- Loại bỏ: "thế nào", "như nào", "có không", "đúng không", "nhỉ", "bạn ơi"
- Giữ lại: từ khóa chính + địa điểm + thời gian
- Tạo 4 biến thể khác nhau

Trả về JSON duy nhất (không giải thích):
{{"intent":"NEWS/FACTUAL/HOWTO/DEFINITION","freshness":"REALTIME/RECENT/EVERGREEN","primary_query":"query ngắn gọn tiếng Việt","alternative_queries":["query tiếng Anh","query + thời gian","query + chi tiết"]}}"""

# STEP 2: Source Scoring with strict schema
SOURCE_SCORING_PROMPT = """Đánh giá và chọn {max_urls} nguồn tốt nhất.

Câu hỏi: {question}
Loại: {intent} | {freshness}

Kết quả:
{search_results}

Yêu cầu:
- Chấm điểm 1-10 cho mỗi nguồn
- Chỉ chọn nguồn có score >= 5
- Tối đa {max_per_domain} nguồn/domain
- source_type: official/news/blog/forum/docs

Trả về JSON:
{{"selected_sources": [{{"index": 1, "score": 8, "source_type": "docs", "reason": "lý do", "risk_flags": []}}], "rejected_sources": [{{"index": 2, "reason": "..."}}]}}"""

# STEP 3.5: Evidence Extraction with short quotes
EVIDENCE_EXTRACTION_PROMPT = """Trích xuất bằng chứng từ nội dung để trả lời câu hỏi.

Câu hỏi: {question}
Nguồn {source_index}: {source_url}

Nội dung:
{content}

Yêu cầu:
- Trích 3-5 điểm chính
- Quote ngắn gọn (max 100 ký tự)
- Đánh giá confidence: HIGH/MEDIUM/LOW

Trả về JSON:
{{"source_url": "{source_url}", "source_quality": "HIGH/MEDIUM/LOW", "evidence": [{{"claim": "thông tin", "quote": "trích dẫn ngắn", "confidence": "HIGH"}}], "source_summary": "tóm tắt 1-2 câu"}}"""

# STEP 4: Citation-aware Answer with coverage check
ANSWER_GENERATION_PROMPT = """Trả lời câu hỏi dựa trên thông tin được cung cấp.

CÁCH VIẾT:
- Viết TỰ NHIÊN, đi thẳng vào nội dung
- Trích dẫn: dùng [1] [2] RIÊNG BIỆT, KHÔNG gộp [1, 2]
- KHÔNG viết: "Theo mình", "Mình xem các nguồn", "Nguồn X cho biết"

VÍ DỤ ĐÚNG:
"Vụ cháy vẫn chưa được dập tắt hoàn toàn [1]. Đã có 4 người thiệt mạng [2] [3]. Nguyên nhân đang được điều tra [1]."

VÍ DỤ SAI:
"Theo nguồn 1 thì... Nguồn 2 cho biết..." hoặc "[1, 2, 3]"

Câu hỏi: {question}

Thông tin:
{evidence_set}

Trả lời:"""

# Legacy prompt
LINK_SELECTION_PROMPT = """Chọn tối đa {max_urls} URL phù hợp nhất.

Câu hỏi: {question}

Kết quả:
{search_results}

Trả về các số thứ tự, ví dụ: 1, 3, 5"""
