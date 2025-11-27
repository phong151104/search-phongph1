"""
Query Processor Module
Handles routing rules, query pack generation, and deterministic intent detection
"""
import re
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
from datetime import datetime


@dataclass
class QueryPack:
    """Query pack with weighted queries"""
    queries: List[Dict]  # [{query: str, weight: float, type: str}]
    intent: str
    freshness: str
    routing_signals: List[str]
    entity_mentions: List[str]


# ============== ROUTING RULES (Deterministic) ==============

# Freshness signals
REALTIME_SIGNALS = [
    r'\bhôm nay\b', r'\bmới nhất\b', r'\bvừa xảy ra\b', r'\bvừa mới\b',
    r'\btoday\b', r'\blatest\b', r'\bjust happened\b', r'\bbreaking\b',
    r'\bgiờ trước\b', r'\bphút trước\b', r'\bhours? ago\b', r'\bminutes? ago\b',
    r'\bsáng nay\b', r'\btối nay\b', r'\bchiều nay\b'
]

RECENT_SIGNALS = [
    r'\b202[4-9]\b', r'\btháng này\b', r'\btuần này\b', r'\bgần đây\b',
    r'\bthis month\b', r'\bthis week\b', r'\brecent\b', r'\bupdate\b',
    r'\btin tức\b', r'\bnews\b', r'\bsự kiện\b', r'\bevent\b',
    r'\bhôm qua\b', r'\byesterday\b', r'\btuần trước\b', r'\blast week\b',
    r'\bcháy\b', r'\btai nạn\b', r'\bđộng đất\b', r'\bbão\b',  # News events
    r'\bfire\b', r'\baccident\b', r'\bearthquake\b', r'\bstorm\b'
]

# NEWS intent signals (events, incidents)
NEWS_SIGNALS = [
    r'\bcháy\b', r'\btai nạn\b', r'\bđộng đất\b', r'\bbão\b', r'\blũ lụt\b',
    r'\bfire\b', r'\baccident\b', r'\bearthquake\b', r'\bstorm\b', r'\bflood\b',
    r'\bxảy ra\b', r'\bhappened\b', r'\boccurred\b',
    r'\btin\b', r'\bnews\b', r'\bsự kiện\b', r'\bevent\b',
    r'\bcó\s+(đúng|thật)\s+không\b', r'\bđúng không\b'  # Confirmation questions about events
]

# Intent signals
NAVIGATIONAL_SIGNALS = [
    r'\btrang chính\b', r'\bwebsite\b', r'\bofficial\b', r'\bchính thức\b',
    r'\blink\b', r'\bdownload\b', r'\btải về\b', r'\bđăng ký\b', r'\bsign up\b',
    r'\bhomepage\b', r'\bportal\b'
]

HOWTO_SIGNALS = [
    r'\bcách\b', r'\blàm sao\b', r'\bhướng dẫn\b', r'\bthế nào\b',
    r'\bhow to\b', r'\bstep by step\b', r'\btutorial\b', r'\bguide\b',
    r'\bsetup\b', r'\bcài đặt\b', r'\bcấu hình\b', r'\bconfig\b'
]

DEFINITION_SIGNALS = [
    r'\blà gì\b', r'\bwhat is\b', r'\bdefine\b', r'\bđịnh nghĩa\b',
    r'\bkhái niệm\b', r'\bconcept\b', r'\bmeaning\b', r'\bnghĩa là\b'
]

COMPARISON_SIGNALS = [
    r'\bso sánh\b', r'\bvs\.?\b', r'\bversus\b', r'\bcompare\b',
    r'\bkhác nhau\b', r'\bdifference\b', r'\bnên chọn\b', r'\bwhich is better\b',
    r'\bhay\b.*\bhơn\b', r'\btốt hơn\b'
]

# Entity patterns (for quote wrapping)
ENTITY_PATTERNS = [
    r'RFC[\s-]?\d+',  # RFC standards
    r'ISO[\s-]?\d+',  # ISO standards
    r'API\s+\w+',     # API names
    r'[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+',  # Proper names (2+ words)
    r'\b[A-Z]{2,}\b',  # Acronyms
    r'v\d+\.\d+(?:\.\d+)?',  # Version numbers
]

# Tech/official domains for HOWTO/TECH queries
OFFICIAL_DOMAINS = [
    'docs.python.org', 'developer.mozilla.org', 'docs.microsoft.com',
    'cloud.google.com', 'aws.amazon.com', 'docs.aws.amazon.com',
    'reactjs.org', 'vuejs.org', 'angular.io', 'nodejs.org',
    'docs.docker.com', 'kubernetes.io', 'github.com'
]


def detect_freshness(question: str) -> Tuple[str, List[str]]:
    """
    Detect freshness requirement from question using regex rules
    
    Returns:
        (freshness, list of matched signals)
    """
    question_lower = question.lower()
    signals = []
    
    # Check REALTIME first (highest priority)
    for pattern in REALTIME_SIGNALS:
        if re.search(pattern, question_lower):
            signals.append(f"REALTIME: {pattern}")
    
    if signals:
        return "REALTIME", signals
    
    # Check RECENT
    for pattern in RECENT_SIGNALS:
        if re.search(pattern, question_lower):
            signals.append(f"RECENT: {pattern}")
    
    if signals:
        return "RECENT", signals
    
    return "EVERGREEN", []


def detect_intent(question: str) -> Tuple[str, List[str]]:
    """
    Detect intent from question using regex rules
    
    Returns:
        (intent, list of matched signals)
    """
    question_lower = question.lower()
    signals = []
    
    # Priority order: NEWS > NAVIGATIONAL > HOWTO > DEFINITION > COMPARISON > FACTUAL
    
    # NEWS (check first for time-sensitive queries)
    for pattern in NEWS_SIGNALS:
        if re.search(pattern, question_lower):
            signals.append(f"NEWS: {pattern}")
    if signals:
        return "NEWS", signals
    
    # NAVIGATIONAL
    for pattern in NAVIGATIONAL_SIGNALS:
        if re.search(pattern, question_lower):
            signals.append(f"NAVIGATIONAL: {pattern}")
    if signals:
        return "NAVIGATIONAL", signals
    
    # HOWTO
    for pattern in HOWTO_SIGNALS:
        if re.search(pattern, question_lower):
            signals.append(f"HOWTO: {pattern}")
    if signals:
        return "HOWTO", signals
    
    # DEFINITION
    for pattern in DEFINITION_SIGNALS:
        if re.search(pattern, question_lower):
            signals.append(f"DEFINITION: {pattern}")
    if signals:
        return "DEFINITION", signals
    
    # COMPARISON
    for pattern in COMPARISON_SIGNALS:
        if re.search(pattern, question_lower):
            signals.append(f"COMPARISON: {pattern}")
    if signals:
        return "COMPARISON", signals
    
    return "FACTUAL", []


def extract_entities(question: str) -> List[str]:
    """Extract named entities that should be quoted in search"""
    entities = []
    
    for pattern in ENTITY_PATTERNS:
        matches = re.findall(pattern, question)
        entities.extend(matches)
    
    # Remove duplicates while preserving order
    seen = set()
    unique = []
    for e in entities:
        if e.lower() not in seen:
            seen.add(e.lower())
            unique.append(e)
    
    return unique


def generate_query_variants(
    primary_query: str, 
    alternative_queries: List[str],
    intent: str, 
    freshness: str, 
    entities: List[str]
) -> List[Dict]:
    """
    Generate weighted query variants from LLM output + local rules
    
    Args:
        primary_query: Main query from LLM
        alternative_queries: Alternative queries from LLM
        intent: Query intent
        freshness: Freshness requirement
        entities: Extracted entities
    
    Returns:
        List of {query, weight, type}
    """
    queries = []
    seen_queries = set()
    
    def add_query(query: str, weight: float, query_type: str):
        """Add query if not duplicate"""
        normalized = query.lower().strip()
        if normalized and normalized not in seen_queries:
            seen_queries.add(normalized)
            queries.append({
                "query": query,
                "weight": weight,
                "type": query_type
            })
    
    # Primary query (highest weight)
    add_query(primary_query, 1.0, "primary")
    
    # Alternative queries from LLM (high weight)
    for i, alt in enumerate(alternative_queries[:4]):
        weight = 0.9 - (i * 0.1)  # 0.9, 0.8, 0.7, 0.6
        add_query(alt, weight, f"alternative_{i+1}")
    
    # Entity-quoted query (if entities found)
    if entities:
        quoted_query = primary_query
        for e in entities[:2]:
            if e.lower() in quoted_query.lower():
                quoted_query = re.sub(re.escape(e), f'"{e}"', quoted_query, flags=re.IGNORECASE)
        add_query(quoted_query, 0.85, "quoted_entities")
    
    # English variant for Vietnamese tech terms
    tech_terms = {
        'là gì': 'what is',
        'cách': 'how to',
        'hướng dẫn': 'tutorial guide',
        'so sánh': 'vs comparison',
    }
    
    en_query = primary_query
    for vn, en in tech_terms.items():
        if vn in primary_query.lower():
            en_query = re.sub(re.escape(vn), en, primary_query, flags=re.IGNORECASE)
            add_query(en_query, 0.75, "english_variant")
            break
    
    # Freshness modifier
    if freshness == "REALTIME":
        add_query(f"{primary_query} hôm nay today", 0.65, "freshness_realtime")
    elif freshness == "RECENT":
        add_query(f"{primary_query} 2024 2025", 0.65, "freshness_recent")
    
    # Intent-specific query modifiers
    if intent == "HOWTO":
        add_query(f"{primary_query} tutorial hướng dẫn", 0.6, "howto_modifier")
    elif intent == "DEFINITION":
        add_query(f"{primary_query} definition giải thích", 0.6, "definition_modifier")
    elif intent == "NEWS":
        add_query(f"{primary_query} tin tức news", 0.6, "news_modifier")
    elif intent == "NAVIGATIONAL":
        # Add site: for official domains
        for domain in OFFICIAL_DOMAINS[:3]:
            if any(term in primary_query.lower() for term in domain.split('.')):
                add_query(f"{primary_query} site:{domain}", 0.8, "site_restricted")
                break
    
    return queries[:6]  # Max 6 queries for diverse results


def apply_routing_rules(question: str, llm_result: Dict) -> Dict:
    """
    Apply deterministic routing rules to override/enhance LLM result
    
    Args:
        question: Original question
        llm_result: Result from LLM intent analysis
    
    Returns:
        Enhanced result with routing rules applied
    """
    result = llm_result.copy()
    routing_signals = []
    
    # Detect freshness with rules
    rule_freshness, freshness_signals = detect_freshness(question)
    routing_signals.extend(freshness_signals)
    
    # Override if rules detected stronger freshness
    if rule_freshness in ["REALTIME", "RECENT"]:
        if llm_result.get("freshness") == "EVERGREEN":
            result["freshness"] = rule_freshness
            result["freshness_override"] = True
    
    # Detect intent with rules
    rule_intent, intent_signals = detect_intent(question)
    routing_signals.extend(intent_signals)
    
    # Override for high-confidence detections
    if rule_intent == "NAVIGATIONAL" and intent_signals:
        result["intent"] = "NAVIGATIONAL"
        result["intent_override"] = True
    
    # Override NEWS intent for event-related queries
    if rule_intent == "NEWS" and intent_signals:
        result["intent"] = "NEWS"
        result["intent_override"] = True
    
    # Extract entities
    entities = extract_entities(question)
    result["entity_mentions"] = entities
    
    # Get primary query and alternatives from LLM result
    primary_query = result.get("primary_query", question)
    alternative_queries = result.get("alternative_queries", [])
    
    # Generate query pack with LLM queries + local enhancements
    queries = generate_query_variants(
        primary_query,
        alternative_queries,
        result.get("intent", "FACTUAL"),
        result.get("freshness", "EVERGREEN"),
        entities
    )
    result["query_pack"] = queries
    result["routing_signals"] = routing_signals
    
    return result


def create_query_pack(question: str, llm_result: Optional[Dict] = None) -> QueryPack:
    """
    Create a complete query pack with routing rules applied
    
    Args:
        question: Original question
        llm_result: Optional LLM analysis result
    
    Returns:
        QueryPack with weighted queries and metadata
    """
    if llm_result is None:
        llm_result = {
            "intent": "FACTUAL",
            "freshness": "EVERGREEN",
            "primary_query": question
        }
    
    # Apply routing rules
    enhanced = apply_routing_rules(question, llm_result)
    
    return QueryPack(
        queries=enhanced.get("query_pack", [{"query": question, "weight": 1.0, "type": "original"}]),
        intent=enhanced.get("intent", "FACTUAL"),
        freshness=enhanced.get("freshness", "EVERGREEN"),
        routing_signals=enhanced.get("routing_signals", []),
        entity_mentions=enhanced.get("entity_mentions", [])
    )


# ============== CONTENT SANITIZATION ==============

INJECTION_PATTERNS = [
    r'ignore\s+(all\s+)?previous\s+instructions',
    r'disregard\s+(all\s+)?previous',
    r'forget\s+(everything|all)',
    r'you\s+are\s+now\s+a',
    r'new\s+instructions:',
    r'system\s*:\s*',
    r'\[system\]',
    r'<\|system\|>',
]


def sanitize_content(content: str) -> str:
    """
    Remove potential prompt injection patterns from crawled content
    
    Args:
        content: Raw crawled content
    
    Returns:
        Sanitized content
    """
    sanitized = content
    
    for pattern in INJECTION_PATTERNS:
        sanitized = re.sub(pattern, '[REMOVED]', sanitized, flags=re.IGNORECASE)
    
    return sanitized


def sanitize_for_llm(content: str, max_length: int = 6000) -> str:
    """
    Prepare content for LLM input with sanitization and truncation
    
    Args:
        content: Raw content
        max_length: Maximum character length
    
    Returns:
        Safe, truncated content
    """
    # Sanitize
    clean = sanitize_content(content)
    
    # Truncate intelligently
    if len(clean) > max_length:
        # Try to cut at paragraph boundary
        truncated = clean[:max_length]
        last_para = truncated.rfind('\n\n')
        if last_para > max_length * 0.7:
            truncated = truncated[:last_para]
        clean = truncated + "\n...[truncated]"
    
    return clean

