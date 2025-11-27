"""
Caching utilities for search and crawl results
"""
import hashlib
import json
import time
from typing import Dict, Optional, Any
from datetime import datetime
import config


# Simple in-memory cache
_cache: Dict[str, Dict] = {}


def get_cache_ttl(freshness: str) -> int:
    """Get TTL based on freshness requirement"""
    ttl_map = {
        "REALTIME": getattr(config, 'CACHE_TTL_REALTIME', 300),
        "RECENT": getattr(config, 'CACHE_TTL_RECENT', 3600),
        "EVERGREEN": getattr(config, 'CACHE_TTL_EVERGREEN', 86400 * 7)
    }
    return ttl_map.get(freshness, 3600)


def make_cache_key(prefix: str, *args) -> str:
    """Create a cache key from prefix and arguments"""
    key_data = f"{prefix}:" + ":".join(str(arg) for arg in args)
    return hashlib.md5(key_data.encode()).hexdigest()


def get_cached(key: str) -> Optional[Any]:
    """Get item from cache if not expired"""
    if key in _cache:
        entry = _cache[key]
        if time.time() < entry.get("expires_at", 0):
            entry["hits"] = entry.get("hits", 0) + 1
            return entry.get("value")
        else:
            # Expired, remove
            del _cache[key]
    return None


def set_cached(key: str, value: Any, ttl: int = 3600):
    """Set item in cache with TTL"""
    _cache[key] = {
        "value": value,
        "created_at": time.time(),
        "expires_at": time.time() + ttl,
        "hits": 0
    }


def cached_search(query: str, freshness: str = "EVERGREEN"):
    """
    Decorator/wrapper for caching search results
    """
    key = make_cache_key("search", query, freshness)
    cached = get_cached(key)
    if cached:
        return cached, True  # Return cached + hit flag
    return None, False


def cache_search_result(query: str, freshness: str, results: Any):
    """Store search results in cache"""
    key = make_cache_key("search", query, freshness)
    ttl = get_cache_ttl(freshness)
    set_cached(key, results, ttl)


def cached_crawl(url: str):
    """Get cached crawl result for URL"""
    key = make_cache_key("crawl", url)
    return get_cached(key)


def cache_crawl_result(url: str, content: str, freshness: str = "EVERGREEN"):
    """Store crawl result in cache"""
    key = make_cache_key("crawl", url)
    ttl = get_cache_ttl(freshness)
    set_cached(key, content, ttl)


def get_cache_stats() -> Dict:
    """Get cache statistics"""
    now = time.time()
    valid_entries = sum(1 for e in _cache.values() if now < e.get("expires_at", 0))
    total_hits = sum(e.get("hits", 0) for e in _cache.values())
    
    return {
        "total_entries": len(_cache),
        "valid_entries": valid_entries,
        "expired_entries": len(_cache) - valid_entries,
        "total_hits": total_hits
    }


def clear_cache():
    """Clear all cache"""
    _cache.clear()


def cleanup_expired():
    """Remove expired entries"""
    now = time.time()
    expired_keys = [k for k, v in _cache.items() if now >= v.get("expires_at", 0)]
    for key in expired_keys:
        del _cache[key]
    return len(expired_keys)

