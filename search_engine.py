"""
Web Search Module using SerpAPI
Enhanced version with deduplication, normalization, and reranking
Supports query packs with weights and intent-based scoring
"""
from serpapi import GoogleSearch
from typing import List, Dict, Optional, Tuple
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
import re
from collections import defaultdict
from datetime import datetime
import config


# Official/documentation domains for tech queries
OFFICIAL_DOCS_DOMAINS = [
    'docs.python.org', 'developer.mozilla.org', 'docs.microsoft.com',
    'cloud.google.com', 'aws.amazon.com', 'docs.aws.amazon.com',
    'reactjs.org', 'vuejs.org', 'angular.io', 'nodejs.org',
    'docs.docker.com', 'kubernetes.io', 'github.com', 'stackoverflow.com',
    'w3schools.com', 'geeksforgeeks.org', 'tutorialspoint.com',
    'medium.com', 'dev.to', 'hashnode.dev'
]

# News domains for NEWS intent
NEWS_DOMAINS = [
    'vnexpress.net', 'tuoitre.vn', 'thanhnien.vn', 'dantri.com.vn',
    'vietnamnet.vn', 'laodong.vn', 'vtv.vn', 'nhandan.vn',
    'reuters.com', 'bbc.com', 'cnn.com', 'theguardian.com'
]


def search_web(query: str, num_results: int = None, freshness: str = None) -> List[Dict]:
    """
    Search the web using SerpAPI
    
    Args:
        query: Search query string
        num_results: Number of results to return
        freshness: Time filter (REALTIME, RECENT, EVERGREEN)
    
    Returns:
        List of search results with title, link, snippet
    """
    if not config.SERPAPI_KEY:
        raise ValueError("SERPAPI_KEY is not configured. Please set it in .env file")
    
    num_results = num_results or config.MAX_SEARCH_RESULTS
    
    params = {
        "q": query,
        "api_key": config.SERPAPI_KEY,
        "num": min(num_results + 10, 30),  # Get extra for filtering, max 30
        "hl": config.SEARCH_LANGUAGE,
        "gl": "vn"
    }
    
    # Add time filter based on freshness
    if freshness == "REALTIME":
        params["tbs"] = "qdr:d"  # Past day
    elif freshness == "RECENT":
        params["tbs"] = "qdr:m"  # Past month
    
    try:
        search = GoogleSearch(params)
        results = search.get_dict()
        
        organic_results = results.get("organic_results", [])
        
        processed_results = []
        for idx, result in enumerate(organic_results, 1):
            processed_results.append({
                "index": idx,
                "title": result.get("title", ""),
                "link": result.get("link", ""),
                "snippet": result.get("snippet", ""),
                "displayed_link": result.get("displayed_link", ""),
                "date": result.get("date", ""),
            })
        
        return processed_results[:num_results]
    
    except Exception as e:
        print(f"Error searching web: {e}")
        return []


def search_with_query_pack(query_pack: List[Dict], freshness: str = None, max_queries: int = 6) -> List[Dict]:
    """
    Search with weighted query pack and merge results with weighted scoring
    
    Args:
        query_pack: List of {query, weight, type}
        freshness: Time filter
        max_queries: Maximum number of queries to execute (default: 6)
    
    Returns:
        Merged and weighted results with diversity from multiple queries
    """
    all_results = {}  # url -> result with accumulated weight
    queries_executed = []
    min_results_needed = 10
    
    for qp in query_pack[:max_queries]:  # Execute up to max_queries
        query = qp.get("query", "")
        weight = qp.get("weight", 1.0)
        query_type = qp.get("type", "original")
        
        if not query:
            continue
            
        queries_executed.append(query)
        
        # Try with freshness filter first
        results = search_web(query, num_results=15, freshness=freshness)
        
        # If too few results with time filter, try without it
        if len(results) < 5 and freshness in ["REALTIME", "RECENT"]:
            print(f"[Search] Only {len(results)} results with {freshness} filter, trying without filter...")
            more_results = search_web(query, num_results=15, freshness=None)
            # Add new results that weren't in filtered results
            existing_urls = {canonicalize_url(r["link"]) for r in results}
            for r in more_results:
                if canonicalize_url(r["link"]) not in existing_urls:
                    results.append(r)
        
        for r in results:
            canonical_url = canonicalize_url(r["link"])
            
            if canonical_url in all_results:
                # Accumulate weight for repeated results
                all_results[canonical_url]["query_weight"] += weight
                all_results[canonical_url]["matched_queries"].append(query_type)
            else:
                r["canonical_url"] = canonical_url
                r["query_weight"] = weight
                r["matched_queries"] = [query_type]
                all_results[canonical_url] = r
    
    # Convert to list and sort by accumulated weight
    results_list = list(all_results.values())
    results_list.sort(key=lambda x: x.get("query_weight", 0), reverse=True)
    
    # Re-index
    for i, r in enumerate(results_list, 1):
        r["index"] = i
    
    print(f"[Search] Total unique results from {len(queries_executed)} queries: {len(results_list)}")
    
    # Return at least 10 results
    return results_list[:max(min_results_needed, config.MAX_SEARCH_RESULTS)]


def search_multiple_queries(queries: List[str], freshness: str = None) -> List[Dict]:
    """
    Search with multiple query variants and merge results
    """
    all_results = []
    seen_urls = set()
    
    for query in queries[:3]:  # Limit to 3 queries
        results = search_web(query, freshness=freshness)
        for r in results:
            canonical_url = canonicalize_url(r["link"])
            if canonical_url not in seen_urls:
                seen_urls.add(canonical_url)
                r["canonical_url"] = canonical_url
                all_results.append(r)
    
    # Re-index
    for i, r in enumerate(all_results, 1):
        r["index"] = i
    
    return all_results[:config.MAX_SEARCH_RESULTS]


# ============== URL Normalization ==============

def canonicalize_url(url: str) -> str:
    """
    Canonicalize URL by removing tracking params and normalizing
    """
    tracking_params = [
        'utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content',
        'fbclid', 'gclid', 'ref', 'source', 'mc_cid', 'mc_eid', '_ga'
    ]
    
    try:
        parsed = urlparse(url)
        query_params = parse_qs(parsed.query)
        
        # Remove tracking params
        cleaned_params = {k: v for k, v in query_params.items() 
                         if k.lower() not in tracking_params}
        
        # Rebuild URL
        cleaned_query = urlencode(cleaned_params, doseq=True)
        cleaned_url = urlunparse((
            parsed.scheme,
            parsed.netloc.lower(),  # Lowercase domain
            parsed.path.rstrip('/'),  # Remove trailing slash
            '',
            cleaned_query,
            ''
        ))
        
        return cleaned_url
    except Exception:
        return url


def extract_domain(url: str) -> str:
    """Extract domain from URL"""
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        # Remove www.
        if domain.startswith('www.'):
            domain = domain[4:]
        return domain
    except Exception:
        return url


# ============== Deduplication ==============

def deduplicate_results(results: List[Dict], max_per_domain: int = None) -> List[Dict]:
    """
    Remove duplicates and limit results per domain
    """
    max_per_domain = max_per_domain or config.MAX_LINKS_PER_DOMAIN
    
    seen_urls = set()
    domain_count = defaultdict(int)
    deduplicated = []
    
    for r in results:
        url = r.get("canonical_url", canonicalize_url(r["link"]))
        domain = extract_domain(r["link"])
        
        # Skip if URL already seen
        if url in seen_urls:
            continue
        
        # Skip if domain limit reached (unless it's a trusted domain)
        is_trusted = any(td in domain for td in config.TRUSTED_DOMAINS)
        if domain_count[domain] >= max_per_domain and not is_trusted:
            continue
        
        # Skip low quality domains
        is_low_quality = any(ld in domain for ld in config.LOW_QUALITY_DOMAINS)
        if is_low_quality:
            continue
        
        seen_urls.add(url)
        domain_count[domain] += 1
        r["domain"] = domain
        r["is_trusted"] = is_trusted
        deduplicated.append(r)
    
    return deduplicated


def deduplicate_by_title_similarity(results: List[Dict], threshold: float = 0.8) -> List[Dict]:
    """
    Remove results with very similar titles
    """
    deduplicated = []
    seen_titles = []
    
    for r in results:
        title = r.get("title", "").lower()
        
        # Check similarity with existing titles
        is_duplicate = False
        for seen_title in seen_titles:
            similarity = simple_similarity(title, seen_title)
            if similarity > threshold:
                is_duplicate = True
                break
        
        if not is_duplicate:
            seen_titles.append(title)
            deduplicated.append(r)
    
    return deduplicated


def simple_similarity(s1: str, s2: str) -> float:
    """Calculate simple word overlap similarity"""
    words1 = set(s1.split())
    words2 = set(s2.split())
    
    if not words1 or not words2:
        return 0.0
    
    intersection = words1 & words2
    union = words1 | words2
    
    return len(intersection) / len(union)


# ============== Reranking ==============

def calculate_bm25_score(query: str, title: str, snippet: str, k1: float = 1.5, b: float = 0.75) -> float:
    """
    Calculate simple BM25-like relevance score
    """
    query_terms = set(query.lower().split())
    doc = (title + " " + snippet).lower()
    doc_terms = doc.split()
    
    if not query_terms or not doc_terms:
        return 0.0
    
    score = 0.0
    doc_len = len(doc_terms)
    avg_doc_len = 100  # Assume average
    
    for term in query_terms:
        tf = doc.count(term)
        if tf > 0:
            # Simplified BM25 formula
            tf_component = (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * doc_len / avg_doc_len))
            score += tf_component
    
    return score


def rerank_results(results: List[Dict], query: str, intent: str = "FACTUAL", freshness: str = "EVERGREEN") -> List[Dict]:
    """
    Rerank results using BM25, trust signals, and intent-based scoring
    
    Args:
        results: Search results
        query: Search query
        intent: Query intent (NEWS, HOWTO, DEFINITION, etc.)
        freshness: Freshness requirement
    """
    for r in results:
        domain = r.get("domain", extract_domain(r.get("link", "")))
        
        # Base BM25 score
        bm25_score = calculate_bm25_score(query, r.get("title", ""), r.get("snippet", ""))
        
        # Trust bonus (general)
        trust_bonus = 2.0 if r.get("is_trusted", False) else 0.0
        
        # Intent-specific scoring
        intent_bonus = 0.0
        source_type = "general"
        
        if intent == "NEWS":
            # For NEWS: boost news domains and fresh content
            if any(nd in domain for nd in NEWS_DOMAINS):
                intent_bonus = 3.0
                source_type = "news"
        
        elif intent in ["HOWTO", "DEFINITION"]:
            # For HOWTO/DEFINITION: boost official docs and tutorial sites
            if any(od in domain for od in OFFICIAL_DOCS_DOMAINS):
                intent_bonus = 3.0
                source_type = "official_docs"
            elif "stackoverflow" in domain or "github" in domain:
                intent_bonus = 2.0
                source_type = "community"
        
        elif intent == "NAVIGATIONAL":
            # For NAVIGATIONAL: boost exact domain matches
            if any(od in domain for od in OFFICIAL_DOCS_DOMAINS):
                intent_bonus = 4.0
                source_type = "official"
        
        # Freshness bonus (weighted by freshness requirement)
        freshness_bonus = 0.0
        date = r.get("date", "")
        
        if freshness in ["REALTIME", "RECENT"]:
            # Higher freshness bonus when freshness is important
            multiplier = 2.0 if freshness == "REALTIME" else 1.5
            
            if date:
                if any(x in date.lower() for x in ["hôm nay", "today", "giờ", "hour", "phút", "minute"]):
                    freshness_bonus = 3.0 * multiplier
                elif any(x in date.lower() for x in ["hôm qua", "yesterday"]):
                    freshness_bonus = 2.0 * multiplier
                elif any(x in date.lower() for x in ["ngày", "day", "tuần", "week"]):
                    freshness_bonus = 1.0 * multiplier
        else:
            # Standard freshness bonus for EVERGREEN
            if date and any(x in date.lower() for x in ["hôm nay", "today"]):
                freshness_bonus = 1.0
        
        # Query weight bonus (from query pack matching)
        query_weight_bonus = (r.get("query_weight", 1.0) - 1.0) * 2.0
        
        # Total score
        r["relevance_score"] = bm25_score + trust_bonus + intent_bonus + freshness_bonus + query_weight_bonus
        r["source_type"] = source_type
        r["score_breakdown"] = {
            "bm25": round(bm25_score, 2),
            "trust": trust_bonus,
            "intent": intent_bonus,
            "freshness": freshness_bonus,
            "query_weight": query_weight_bonus
        }
    
    # Sort by score descending
    results.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
    
    # Re-index after sorting
    for i, r in enumerate(results, 1):
        r["index"] = i
    
    return results


# ============== Main Processing Pipeline ==============

def ensure_diversity(results: List[Dict], intent: str) -> List[Dict]:
    """
    Ensure diversity in results - at least 1 official/primary source if available
    """
    has_official = any(r.get("source_type") in ["official", "official_docs", "news"] for r in results[:5])
    
    if not has_official and len(results) > 5:
        # Find an official source in remaining results
        for i, r in enumerate(results[5:], 5):
            if r.get("source_type") in ["official", "official_docs", "news"]:
                # Swap with position 4 (5th result)
                results[4], results[i] = results[i], results[4]
                break
    
    # Re-index
    for i, r in enumerate(results, 1):
        r["index"] = i
    
    return results


def process_search_results(
    query: str,
    results: List[Dict],
    intent: str = "FACTUAL",
    freshness: str = "EVERGREEN",
    required_keywords: List[str] = None,
    exclude_keywords: List[str] = None
) -> List[Dict]:
    """
    Full processing pipeline: filter, dedupe, rerank with intent-awareness
    """
    # Filter by keywords
    if required_keywords:
        results = [r for r in results if any(
            kw.lower() in (r.get("title", "") + " " + r.get("snippet", "")).lower()
            for kw in required_keywords
        )]
    
    if exclude_keywords:
        results = [r for r in results if not any(
            kw.lower() in (r.get("title", "") + " " + r.get("snippet", "")).lower()
            for kw in exclude_keywords
        )]
    
    # Deduplicate
    results = deduplicate_results(results)
    results = deduplicate_by_title_similarity(results)
    
    # Rerank with intent awareness
    results = rerank_results(results, query, intent=intent, freshness=freshness)
    
    # Ensure diversity
    results = ensure_diversity(results, intent)
    
    return results


# ============== Formatting Functions ==============

def format_search_results(results: List[Dict]) -> str:
    """Format search results for display or LLM processing"""
    if not results:
        return "Không tìm thấy kết quả nào."
    
    formatted = []
    for r in results:
        domain = r.get("domain", extract_domain(r["link"]))
        trust_marker = "⭐" if r.get("is_trusted", False) else ""
        score = r.get("relevance_score", 0)
        date = r.get("date", "")
        
        entry = f"{r['index']}. {trust_marker}**{r['title']}**\n"
        entry += f"   Domain: {domain} | Score: {score:.1f}"
        if date:
            entry += f" | Date: {date}"
        entry += f"\n   URL: {r['link']}\n"
        entry += f"   Mô tả: {r['snippet']}\n"
        
        formatted.append(entry)
    
    return "\n".join(formatted)


def format_search_results_simple(results: List[Dict]) -> str:
    """Simple format for backward compatibility"""
    if not results:
        return "Không tìm thấy kết quả nào."
    
    formatted = []
    for r in results:
        formatted.append(
            f"{r['index']}. **{r['title']}**\n"
            f"   URL: {r['link']}\n"
            f"   Mô tả: {r['snippet']}\n"
        )
    
    return "\n".join(formatted)


def get_urls_by_indices(results: List[Dict], indices: List[int]) -> List[str]:
    """Get URLs from search results by their indices"""
    urls = []
    for idx in indices:
        for result in results:
            if result["index"] == idx:
                urls.append(result["link"])
                break
    return urls


def get_urls_from_scored_sources(scored_sources: List[Dict], search_results: List[Dict]) -> List[str]:
    """Get URLs from scored source selection"""
    urls = []
    for source in scored_sources:
        idx = source.get("index", 0)
        for result in search_results:
            if result["index"] == idx:
                urls.append(result["link"])
                break
    return urls
