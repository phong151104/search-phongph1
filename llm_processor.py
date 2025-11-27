"""
LLM Processor Module using Google Gemini
Enhanced version with intent classification, source scoring, and evidence extraction
"""
import re
import json
from typing import List, Dict, Optional, Tuple
import google.generativeai as genai
import config


# Safety settings to prevent blocking - use list format for newer API
SAFETY_SETTINGS = [
    {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
]


def configure_gemini():
    """Configure Gemini API"""
    if not config.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY is not configured. Please set it in .env file")
    genai.configure(api_key=config.GEMINI_API_KEY)


def get_gemini_model():
    """Get Gemini model instance"""
    configure_gemini()
    return genai.GenerativeModel(config.GEMINI_MODEL)


def safe_generate(model, prompt: str, max_tokens: int = 2000, temperature: float = 0.3) -> Optional[str]:
    """Safely generate content with error handling"""
    try:
        response = model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                max_output_tokens=max_tokens,
                temperature=temperature
            ),
            safety_settings=SAFETY_SETTINGS
        )
        
        # Check if response has valid parts
        if response.parts:
            return response.text
        
        # Check for blocking
        if response.prompt_feedback:
            print(f"Prompt feedback: {response.prompt_feedback}")
        
        if hasattr(response, 'candidates') and response.candidates:
            candidate = response.candidates[0]
            if hasattr(candidate, 'finish_reason'):
                print(f"Finish reason: {candidate.finish_reason}")
            if hasattr(candidate, 'safety_ratings'):
                print(f"Safety ratings: {candidate.safety_ratings}")
        
        return None
        
    except Exception as e:
        print(f"Generate error: {e}")
        return None


def safe_json_parse(text: str) -> Optional[Dict]:
    """Safely parse JSON from LLM response"""
    try:
        # Try to find JSON in the response
        text = text.strip()
        
        # Remove markdown code blocks if present
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        
        # Find JSON object or array
        start_obj = text.find('{')
        start_arr = text.find('[')
        
        if start_obj == -1 and start_arr == -1:
            return None
        
        if start_arr != -1 and (start_obj == -1 or start_arr < start_obj):
            # JSON array
            end = text.rfind(']') + 1
            json_str = text[start_arr:end]
        else:
            # JSON object
            end = text.rfind('}') + 1
            json_str = text[start_obj:end]
        
        # Try to fix common JSON issues
        # Fix trailing commas before ] or }
        import re
        json_str = re.sub(r',\s*}', '}', json_str)
        json_str = re.sub(r',\s*]', ']', json_str)
        # Fix missing commas between items (common LLM error)
        json_str = re.sub(r'"\s*\n\s*"', '",\n"', json_str)
        json_str = re.sub(r'}\s*\n\s*{', '},\n{', json_str)
        
        return json.loads(json_str)
    except json.JSONDecodeError as e:
        print(f"JSON parse error: {e}")
        # Try one more fix - replace newlines in strings
        try:
            import re
            fixed = re.sub(r'(?<!\\)\n', ' ', text)
            start = fixed.find('{')
            end = fixed.rfind('}') + 1
            if start >= 0 and end > start:
                return json.loads(fixed[start:end])
        except:
            pass
        return None


# ============== STEP 0: Intent Classification + Query Rewriting ==============

def clean_question_for_search(question: str) -> str:
    """Clean conversational question into search-friendly query"""
    import re
    from datetime import datetime
    
    today = datetime.now()
    date_str = today.strftime("%d/%m/%Y")
    
    # Remove conversational patterns - comprehensive list
    remove_patterns = [
        # Question words
        r'\b(thế nào|như thế nào|như nào|ra sao|thế nào rồi|như nào rồi|sao rồi)\b',
        r'\b(có còn không|có không|được không|có phải không|không hả|không nhỉ|còn không)\b',
        r'\b(hay không|hay là|hay sao|hay chưa|chưa nhỉ|rồi nhỉ|rồi không)\b',
        
        # Filler words
        r'\b(đúng không|nhỉ|bạn ơi|giúp tôi|cho tôi hỏi|vậy nhé|vậy bạn|hả bạn ơi|hả|ạ)\b',
        r'\b(cho mình hỏi|mình hỏi|tôi hỏi|em hỏi|anh hỏi|chị hỏi)\b',
        r'\b(bạn có thể|bạn có biết|bạn biết không|bạn check|check giúp)\b',
        r'\b(ơi|à|ừ|ờ|nhé|nha|hen|ha|nè|nghe|xem)\b',
        r'\b(hay dập được|dập được chưa|đã dập|được dập)\b',  # Fire-specific
        
        # Sentence endings
        r'[,?!\.]+',
    ]
    
    clean_q = question.lower()
    for pattern in remove_patterns:
        clean_q = re.sub(pattern, ' ', clean_q, flags=re.IGNORECASE)
    
    # Clean multiple spaces
    clean_q = re.sub(r'\s+', ' ', clean_q).strip()
    
    # Replace time references with actual date
    clean_q = re.sub(r'\bhôm nay\b', date_str, clean_q, flags=re.IGNORECASE)
    clean_q = re.sub(r'\bhôm qua\b', 'hôm qua ' + date_str, clean_q, flags=re.IGNORECASE)
    
    # Capitalize proper nouns
    proper_nouns = ['hong kong', 'việt nam', 'hà nội', 'sài gòn', 'đà nẵng']
    for noun in proper_nouns:
        clean_q = re.sub(rf'\b{noun}\b', noun.title(), clean_q, flags=re.IGNORECASE)
    
    return clean_q


def generate_local_queries(question: str) -> Tuple[str, List[str]]:
    """
    Generate clean primary query and alternatives locally
    
    Returns:
        Tuple of (clean_primary_query, alternative_queries)
    """
    import re
    from datetime import datetime
    
    today = datetime.now()
    date_str = today.strftime("%d/%m/%Y")
    month_year = today.strftime("tháng %m/%Y")
    
    # Clean the question
    clean_q = clean_question_for_search(question)
    
    alternatives = []
    
    # English translation hints
    translations = {
        'mưa lũ': 'flood',
        'lũ lụt': 'flood', 
        'miền trung': 'central Vietnam',
        'miền bắc': 'north Vietnam',
        'miền nam': 'south Vietnam',
        'cháy': 'fire',
        'động đất': 'earthquake',
        'tai nạn': 'accident',
        'là gì': 'what is',
        'tình hình': 'situation',
        'nguy hiểm': 'dangerous',
    }
    
    # Create English variant
    en_q = clean_q
    for vn, en in translations.items():
        if vn in clean_q.lower():
            en_q = re.sub(re.escape(vn), en, en_q, flags=re.IGNORECASE)
    if en_q != clean_q:
        alternatives.append(en_q)
    
    # Add variants
    alternatives.append(f"{clean_q} {month_year}")
    alternatives.append(f"{clean_q} tin mới nhất")
    alternatives.append(f"{clean_q} cập nhật")
    
    return clean_q, alternatives[:4]


def analyze_intent_and_rewrite(question: str) -> Dict:
    """
    Analyze user intent and generate optimized search queries
    
    Returns:
        Dict with intent, freshness, queries, and strategy
    """
    from datetime import datetime
    
    model = get_gemini_model()
    today = datetime.now().strftime("%d/%m/%Y")
    prompt = config.INTENT_QUERY_PROMPT.format(question=question, today=today)
    
    # ALWAYS generate clean local query first
    clean_primary, local_alternatives = generate_local_queries(question)
    
    default_result = {
        "intent": "FACTUAL",
        "freshness": "EVERGREEN",
        "primary_query": clean_primary,  # Use cleaned query, NOT original question
        "alternative_queries": local_alternatives,
        "required_keywords": [],
        "exclude_keywords": [],
        "preferred_sites": [],
        "reasoning": "Local query generation"
    }
    
    try:
        print(f"[Intent LLM] Calling Gemini for: {question[:50]}...")
        response_text = safe_generate(model, prompt, max_tokens=500, temperature=0.2)
        
        if response_text:
            print(f"[Intent LLM] Got response ({len(response_text)} chars): {response_text[:300]}...")
            result = safe_json_parse(response_text)
            if result:
                print(f"[Intent LLM] Parsed JSON successfully: {list(result.keys())}")
                # ALWAYS clean the primary_query from LLM too
                llm_primary = result.get("primary_query", "")
                if llm_primary:
                    # Check if LLM returned a clean query (shorter than original)
                    if len(llm_primary) < len(question) * 0.8:
                        result["primary_query"] = llm_primary
                    else:
                        # LLM didn't clean properly, use our clean version
                        result["primary_query"] = clean_primary
                        print(f"[Intent LLM] LLM query too long, using local: {clean_primary}")
                else:
                    result["primary_query"] = clean_primary
                
                # Ensure alternative_queries exists and has items
                if not result.get("alternative_queries") or len(result.get("alternative_queries", [])) < 2:
                    result["alternative_queries"] = local_alternatives
                    result["reasoning"] = result.get("reasoning", "") + " (local queries added)"
                
                # Merge with defaults
                for key in default_result:
                    if key not in result:
                        result[key] = default_result[key]
                
                print(f"[Intent LLM] Final: intent={result.get('intent')}, primary={result.get('primary_query')}")
                return result
            else:
                print("[Intent LLM] JSON parse failed, using local queries")
        else:
            print("[Intent LLM] No response, using local queries")
    except Exception as e:
        print(f"[Intent LLM] Error: {e}, using local queries")
    
    print(f"[Intent LOCAL] Using clean query: {clean_primary}")
    return default_result


# ============== STEP 2: Source Scoring with Reasoning ==============

def score_and_select_sources(
    question: str,
    intent: str,
    freshness: str,
    search_results: str,
    max_urls: int = None,
    max_per_domain: int = None
) -> Dict:
    """
    Score and select sources with detailed reasoning
    
    Returns:
        Dict with selected_sources and rejected_sources
    """
    max_urls = max_urls or config.MAX_URLS_TO_CRAWL
    max_per_domain = max_per_domain or config.MAX_LINKS_PER_DOMAIN
    
    model = get_gemini_model()
    prompt = config.SOURCE_SCORING_PROMPT.format(
        question=question,
        intent=intent,
        freshness=freshness,
        search_results=search_results,
        max_urls=max_urls,
        max_per_domain=max_per_domain
    )
    
    default_result = {
        "selected_sources": [],
        "rejected_sources": []
    }
    
    response_text = safe_generate(model, prompt, max_tokens=2000, temperature=0.3)
    
    if response_text:
        result = safe_json_parse(response_text)
        if result and "selected_sources" in result:
            # Apply score threshold
            min_score = getattr(config, 'MIN_SOURCE_SCORE', 5.0)
            selected = result.get("selected_sources", [])
            
            # Filter by minimum score
            filtered = [s for s in selected if s.get("score", 0) >= min_score]
            
            if filtered:
                result["selected_sources"] = filtered[:max_urls]
                return result
            else:
                print(f"No sources above threshold {min_score}, using fallback")
    
    # Fallback: select first max_urls indices based on BM25/trust ranking
    print("Fallback to BM25-ranked selection")
    fallback_sources = []
    for i in range(1, min(max_urls + 1, 6)):
        fallback_sources.append({
            "index": i, 
            "score": 6, 
            "source_type": "unknown",
            "reason": "BM25 fallback selection",
            "risk_flags": []
        })
    
    return {"selected_sources": fallback_sources, "rejected_sources": []}


def get_selected_urls_from_scores(scored_results: Dict, search_results: List[Dict]) -> List[str]:
    """Extract URLs from scored results"""
    urls = []
    selected = scored_results.get("selected_sources", [])
    
    for source in selected:
        idx = source.get("index", 0)
        # Find matching result
        for result in search_results:
            if result.get("index") == idx:
                urls.append(result["link"])
                break
    
    return urls


# ============== STEP 3.5: Evidence Extraction ==============

def extract_evidence(question: str, source_index: int, source_url: str, content: str) -> Dict:
    """
    Extract key evidence/claims from crawled content
    
    Returns:
        Dict with evidence list and source summary
    """
    model = get_gemini_model()
    
    # Truncate content if too long
    max_content = 6000
    if len(content) > max_content:
        content = content[:max_content] + "\n...[truncated]"
    
    prompt = config.EVIDENCE_EXTRACTION_PROMPT.format(
        question=question,
        source_index=source_index,
        source_url=source_url,
        content=content
    )
    
    default_result = {
        "source_url": source_url,
        "source_quality": "MEDIUM",
        "evidence": [],
        "source_summary": "Không thể trích xuất bằng chứng",
        "limitations": "Lỗi xử lý"
    }
    
    response_text = safe_generate(model, prompt, max_tokens=2000, temperature=0.3)
    
    if response_text:
        result = safe_json_parse(response_text)
        if result and "evidence" in result:
            result["source_url"] = source_url
            return result
    
    return default_result


def cluster_similar_claims(evidence_list: List[Dict]) -> List[Dict]:
    """
    Cluster similar claims from multiple sources to reduce redundancy
    
    Returns:
        Evidence list with clustered claims
    """
    if len(evidence_list) <= 1:
        return evidence_list
    
    # Collect all claims with source info
    all_claims = []
    for i, ev in enumerate(evidence_list, 1):
        for claim in ev.get("evidence", []):
            all_claims.append({
                "source_index": i,
                "source_url": ev.get("source_url", ""),
                "claim": claim.get("claim", ""),
                "quote": claim.get("quote", ""),
                "confidence": claim.get("confidence", "MEDIUM")
            })
    
    # Simple clustering by word overlap
    clustered = []
    used = set()
    
    for i, claim1 in enumerate(all_claims):
        if i in used:
            continue
        
        cluster = {
            "primary_claim": claim1["claim"],
            "sources": [claim1["source_index"]],
            "quotes": {claim1["source_index"]: claim1["quote"]},
            "confidence": claim1["confidence"]
        }
        
        # Find similar claims
        claim1_words = set(claim1["claim"].lower().split())
        for j, claim2 in enumerate(all_claims[i+1:], i+1):
            if j in used:
                continue
            
            claim2_words = set(claim2["claim"].lower().split())
            if claim1_words and claim2_words:
                overlap = len(claim1_words & claim2_words) / len(claim1_words | claim2_words)
                if overlap > 0.5:  # 50% word overlap = similar
                    cluster["sources"].append(claim2["source_index"])
                    cluster["quotes"][claim2["source_index"]] = claim2["quote"]
                    used.add(j)
        
        used.add(i)
        clustered.append(cluster)
    
    # Update evidence_list with clustering info
    for ev in evidence_list:
        ev["claims_clustered"] = len(clustered) < len(all_claims)
    
    return evidence_list


def format_evidence_set(evidence_list: List[Dict]) -> str:
    """Format all evidence for answer generation - simplified for natural writing"""
    # Cluster similar claims first
    evidence_list = cluster_similar_claims(evidence_list)
    
    formatted = []
    
    for i, ev in enumerate(evidence_list, 1):
        source_url = ev.get("source_url", "Unknown")
        summary = ev.get("source_summary", "")
        
        # Simple format: [1] Source info
        formatted.append(f"[{i}] {source_url}")
        if summary:
            formatted.append(f"    Tóm tắt: {summary}")
        
        # List key claims
        claims = ev.get("evidence", [])
        if claims:
            formatted.append("    Thông tin chính:")
            for evidence in claims[:5]:  # Max 5 claims per source
                claim = evidence.get("claim", "")
                if claim:
                    formatted.append(f"    - {claim}")
        
        formatted.append("")
    
    return "\n".join(formatted)


# ============== STEP 4: Citation-aware Answer Generation ==============

def validate_answer_coverage(answer: str, evidence_count: int) -> Dict:
    """
    Validate that the answer has proper citation coverage
    
    Returns:
        Dict with validation results
    """
    import re
    
    # Count citations in answer
    citations = re.findall(r'\[Nguồn\s*\d+\]', answer, re.IGNORECASE)
    unique_citations = set(citations)
    
    # Check for "không tìm thấy" phrase
    has_no_evidence_phrase = any(phrase in answer.lower() for phrase in [
        "không tìm thấy thông tin",
        "không có bằng chứng", 
        "không tìm thấy bằng chứng"
    ])
    
    # Validation
    coverage_ratio = len(unique_citations) / max(evidence_count, 1)
    
    return {
        "citation_count": len(citations),
        "unique_citations": len(unique_citations),
        "evidence_count": evidence_count,
        "coverage_ratio": round(coverage_ratio, 2),
        "has_no_evidence_phrase": has_no_evidence_phrase,
        "is_valid": coverage_ratio >= 0.3 or has_no_evidence_phrase or evidence_count == 0
    }


def generate_answer_with_citations(question: str, intent: str, evidence_set: str, evidence_count: int = 0) -> str:
    """
    Generate answer with proper citations, coverage check, and contradiction handling
    """
    model = get_gemini_model()
    
    prompt = config.ANSWER_GENERATION_PROMPT.format(
        question=question,
        intent=intent,
        evidence_set=evidence_set
    )
    
    response_text = safe_generate(model, prompt, max_tokens=config.MAX_TOKENS, temperature=0.5)
    
    if response_text:
        answer = response_text.strip()
        
        # Validate coverage
        validation = validate_answer_coverage(answer, evidence_count)
        
        # If not valid and we have evidence, regenerate with stronger prompt
        if not validation["is_valid"] and evidence_count > 0:
            print(f"Coverage validation failed: {validation}, regenerating...")
            stronger_prompt = prompt + "\n\nLƯU Ý: Bạn PHẢI trích dẫn [Nguồn X] cho mỗi thông tin. Đây là yêu cầu bắt buộc."
            response_text = safe_generate(model, stronger_prompt, max_tokens=config.MAX_TOKENS, temperature=0.3)
            if response_text:
                answer = response_text.strip()
        
        return answer
    
    return "Xin lỗi, không thể tạo câu trả lời. Vui lòng thử lại."


# ============== Legacy Functions (for backward compatibility) ==============

def select_relevant_links(question: str, search_results: str, max_urls: int = None) -> List[int]:
    """
    Legacy: Use LLM to select the most relevant links from search results
    """
    max_urls = max_urls or config.MAX_URLS_TO_CRAWL
    model = get_gemini_model()
    
    prompt = config.LINK_SELECTION_PROMPT.format(
        max_urls=max_urls,
        question=question,
        search_results=search_results
    )
    
    response_text = safe_generate(model, prompt, max_tokens=100, temperature=0.3)
    
    if response_text:
        indices = parse_indices(response_text, max_urls)
        return indices
    
    # Fallback to first max_urls
    return list(range(1, max_urls + 1))


def parse_indices(response: str, max_count: int) -> List[int]:
    """Parse LLM response to extract valid indices"""
    numbers = re.findall(r'\d+', response)
    indices = []
    
    for num_str in numbers:
        try:
            num = int(num_str)
            if 1 <= num <= 10 and num not in indices:
                indices.append(num)
                if len(indices) >= max_count:
                    break
        except ValueError:
            continue
    
    return indices if indices else [1]


def generate_answer(question: str, web_content: str) -> str:
    """Legacy: Generate final answer"""
    model = get_gemini_model()
    
    prompt = f"""Bạn là một trợ lý AI thông minh, chuyên tổng hợp thông tin từ nhiều nguồn web.
Dựa trên nội dung đã crawl được từ các trang web, hãy trả lời câu hỏi của người dùng một cách chi tiết và chính xác.

Câu hỏi: {question}

Nội dung từ các nguồn web:
{web_content}

Hướng dẫn:
1. Tổng hợp thông tin từ tất cả các nguồn
2. Trả lời chi tiết, có cấu trúc rõ ràng
3. Nếu có thông tin mâu thuẫn, hãy chỉ ra
4. Trích dẫn nguồn khi cần thiết (Nguồn 1, Nguồn 2,...)
5. Nếu không tìm thấy thông tin phù hợp, hãy nói rõ

Trả lời:"""
    
    response_text = safe_generate(model, prompt, max_tokens=config.MAX_TOKENS, temperature=0.7)
    
    if response_text:
        return response_text.strip()
    
    return "Xin lỗi, không thể tạo câu trả lời. Vui lòng thử lại."


def estimate_tokens(text: str) -> int:
    """Estimate token count for a text"""
    return len(text) // 4
