"""
Web Crawler Module - Enhanced with Fallback Strategy + Content Quality Gate + Concurrent Crawling
"""
import asyncio
import re
import subprocess
import sys
import json
import tempfile
import os
from typing import List, Dict, Optional, Tuple
from bs4 import BeautifulSoup
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import config

# Global debug log for UI
_debug_logs = []

def get_debug_logs() -> List[str]:
    """Get debug logs for UI display"""
    return _debug_logs.copy()

def clear_debug_logs():
    """Clear debug logs"""
    global _debug_logs
    _debug_logs = []

def add_debug_log(message: str):
    """Add a debug log message"""
    global _debug_logs
    _debug_logs.append(message)
    print(f"[CRAWL DEBUG] {message}")


# ============== Content Quality Gate ==============

def assess_content_quality(content: str, url: str) -> Dict:
    """
    Assess the quality of crawled content
    
    Returns:
        Dict with quality assessment
    """
    result = {
        "is_valid": True,
        "quality": "HIGH",
        "issues": [],
        "content_type": "article"
    }
    
    if not content:
        result["is_valid"] = False
        result["quality"] = "NONE"
        result["issues"].append("Empty content")
        return result
    
    content_len = len(content)
    
    # Check minimum length
    if content_len < config.MIN_CONTENT_LENGTH:
        result["is_valid"] = False
        result["quality"] = "LOW"
        result["issues"].append(f"Content too short ({content_len} chars)")
        return result
    
    # Detect paywall indicators
    paywall_indicators = [
        "subscribe to read", "đăng ký để đọc", "premium content",
        "nội dung trả phí", "vui lòng đăng nhập", "please log in",
        "you have reached your limit", "bạn đã hết lượt xem"
    ]
    content_lower = content.lower()
    for indicator in paywall_indicators:
        if indicator in content_lower and content_len < 500:
            result["is_valid"] = False
            result["quality"] = "PAYWALL"
            result["issues"].append("Possible paywall detected")
            return result
    
    # Detect non-article pages
    non_article_indicators = [
        "danh sách bài viết", "xem thêm bài viết", "bài viết liên quan",
        "category:", "tag:", "search results", "kết quả tìm kiếm"
    ]
    non_article_count = sum(1 for ind in non_article_indicators if ind in content_lower)
    if non_article_count >= 2 and content_len < 1000:
        result["content_type"] = "category_page"
        result["quality"] = "MEDIUM"
        result["issues"].append("Possibly a category/tag page")
    
    # Check boilerplate ratio
    boilerplate_patterns = [
        r'cookie', r'privacy policy', r'terms of service',
        r'đăng ký nhận tin', r'newsletter', r'follow us'
    ]
    boilerplate_count = sum(len(re.findall(p, content_lower)) for p in boilerplate_patterns)
    if boilerplate_count > 10:
        result["quality"] = "MEDIUM"
        result["issues"].append("High boilerplate content")
    
    # Check unique word ratio
    words = content_lower.split()
    if words:
        unique_words = set(words)
        unique_ratio = len(unique_words) / len(words)
        result["unique_word_ratio"] = round(unique_ratio, 2)
        
        min_ratio = getattr(config, 'MIN_UNIQUE_WORD_RATIO', 0.3)
        if unique_ratio < min_ratio:
            result["quality"] = "LOW"
            result["issues"].append(f"Low unique word ratio ({unique_ratio:.2f})")
    
    # Estimate main content ratio (heuristic)
    lines = content.split('\n')
    short_lines = sum(1 for l in lines if len(l.strip()) < 50)
    if lines:
        short_ratio = short_lines / len(lines)
        if short_ratio > 0.7:
            result["issues"].append("Many short lines (possible list/nav)")
    
    # Assess quality based on multiple factors
    issue_count = len(result["issues"])
    if issue_count == 0 and content_len > 2000:
        result["quality"] = "HIGH"
    elif issue_count <= 1 and content_len > 500:
        result["quality"] = "MEDIUM"
    elif issue_count > 2 or content_len < 500:
        result["quality"] = "LOW"
    
    # Add metrics
    result["metrics"] = {
        "char_count": content_len,
        "word_count": len(words) if words else 0,
        "unique_word_ratio": result.get("unique_word_ratio", 0),
        "issue_count": issue_count
    }
    
    return result


# ============== Fallback Crawlers ==============

def crawl_with_requests(url: str) -> Tuple[Optional[str], str]:
    """
    Simple crawler using requests + BeautifulSoup
    """
    add_debug_log(f"  📥 Trying requests crawler...")
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=config.CRAWL_TIMEOUT, verify=False)
        response.raise_for_status()
        
        # Detect encoding
        if response.encoding == 'ISO-8859-1':
            response.encoding = response.apparent_encoding
        
        html = response.text
        content = extract_text_from_html(html)
        
        if content:
            add_debug_log(f"  ✅ Requests: {len(content)} chars extracted")
            return content, "requests"
        else:
            add_debug_log(f"  ⚠️ Requests: No content extracted")
            return None, "requests - no content"
            
    except requests.Timeout:
        add_debug_log(f"  ❌ Requests: Timeout")
        return None, "requests - timeout"
    except Exception as e:
        add_debug_log(f"  ❌ Requests: {type(e).__name__}: {str(e)[:100]}")
        return None, f"requests - {type(e).__name__}"


def crawl_with_crawl4ai(url: str) -> Tuple[Optional[str], str]:
    """
    Crawl using Crawl4AI (headless browser) in subprocess
    """
    add_debug_log(f"  🌐 Trying Crawl4AI (headless browser)...")
    
    # Create temp file for output
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        output_file = f.name
    
    # Escape backslashes for Windows
    output_file_escaped = output_file.replace('\\', '\\\\')
    url_escaped = url.replace('\\', '\\\\')
    
    script = f'''
import asyncio
import sys
import json
import os

class SuppressOutput:
    def __enter__(self):
        self._original_stdout = sys.stdout
        sys.stdout = open(os.devnull, 'w')
        return self
    
    def __exit__(self, *args):
        sys.stdout.close()
        sys.stdout = self._original_stdout

async def crawl(url, output_file):
    debug_info = []
    content = ""
    
    try:
        from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
        debug_info.append("Import OK")
        
        browser_config = BrowserConfig(headless=True, verbose=False)
        crawl_config = CrawlerRunConfig(
            word_count_threshold=10,
            exclude_external_links=True,
            remove_overlay_elements=True,
            process_iframes=False,
            verbose=False
        )
        
        with SuppressOutput():
            async with AsyncWebCrawler(config=browser_config) as crawler:
                result = await crawler.arun(url=url, config=crawl_config)
        
        if result.success:
            if result.markdown:
                content = result.markdown
            elif hasattr(result, 'markdown_v2') and result.markdown_v2:
                content = result.markdown_v2.raw_markdown if hasattr(result.markdown_v2, 'raw_markdown') else str(result.markdown_v2)
            elif result.extracted_content:
                content = result.extracted_content
            debug_info.append(f"Success: {{len(content)}} chars")
        else:
            debug_info.append("Crawl failed")
                    
    except ImportError as e:
        debug_info.append(f"Import error: {{e}}")
    except Exception as e:
        debug_info.append(f"Error: {{type(e).__name__}}: {{e}}")
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump({{"content": content, "debug": debug_info}}, f, ensure_ascii=False)

asyncio.run(crawl("{url_escaped}", "{output_file_escaped}"))
'''
    
    try:
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            timeout=config.CRAWL_TIMEOUT + 30,
            encoding='utf-8',
            errors='replace'
        )
        
        # Read output from file
        try:
            with open(output_file, 'r', encoding='utf-8') as f:
                output = json.load(f)
            
            content = output.get("content", "")
            debug = output.get("debug", [])
            
            for d in debug:
                add_debug_log(f"    {d}")
            
            if content:
                cleaned = clean_content(content)
                add_debug_log(f"  ✅ Crawl4AI: {len(cleaned)} chars after clean")
                return cleaned, "crawl4ai"
            else:
                add_debug_log(f"  ⚠️ Crawl4AI: No content")
                return None, "crawl4ai - no content"
                
        except FileNotFoundError:
            add_debug_log(f"  ❌ Crawl4AI: Output file not found")
            return None, "crawl4ai - file not found"
        except json.JSONDecodeError:
            add_debug_log(f"  ❌ Crawl4AI: JSON parse error")
            return None, "crawl4ai - json error"
            
    except subprocess.TimeoutExpired:
        add_debug_log(f"  ❌ Crawl4AI: Timeout")
        return None, "crawl4ai - timeout"
    except Exception as e:
        add_debug_log(f"  ❌ Crawl4AI: {type(e).__name__}")
        return None, f"crawl4ai - {type(e).__name__}"
    finally:
        try:
            os.unlink(output_file)
        except:
            pass


# ============== HTML Processing ==============

def extract_text_from_html(html: str) -> str:
    """Extract clean text from HTML using BeautifulSoup"""
    soup = BeautifulSoup(html, 'html.parser')
    
    # Remove unwanted elements
    for element in soup(['script', 'style', 'nav', 'footer', 'header', 
                         'aside', 'form', 'noscript', 'iframe', 'svg',
                         'button', 'input', 'select', 'textarea']):
        element.decompose()
    
    # Remove elements by class/id patterns
    for element in soup.find_all(class_=re.compile(r'(ad|ads|advertisement|sidebar|menu|nav|footer|comment|social|share|related)', re.I)):
        element.decompose()
    
    # Try to find main content
    main_content = (
        soup.find('main') or 
        soup.find('article') or 
        soup.find('div', {'class': re.compile(r'(content|article|post|entry|main)', re.I)}) or
        soup.find('div', {'id': re.compile(r'(content|article|post|entry|main)', re.I)}) or
        soup.body or
        soup
    )
    
    # Get text with structure preserved
    text = main_content.get_text(separator='\n', strip=True)
    return clean_content(text)


def clean_content(content: str) -> str:
    """Clean and normalize content"""
    if not content:
        return ""
    
    # Remove excessive whitespace
    content = re.sub(r'\n{3,}', '\n\n', content)
    content = re.sub(r'[ \t]+', ' ', content)
    
    # Remove common noise
    noise_patterns = [
        r'Bài viết liên quan.*?(?=\n|$)',
        r'Xem thêm:.*?(?=\n|$)',
        r'Tags?:.*?(?=\n|$)',
        r'Share on.*?(?=\n|$)',
        r'Chia sẻ.*?(?=\n|$)',
    ]
    
    for pattern in noise_patterns:
        content = re.sub(pattern, '', content, flags=re.IGNORECASE)
    
    # Trim to max length
    if len(content) > config.MAX_CONTENT_LENGTH:
        content = content[:config.MAX_CONTENT_LENGTH]
        last_period = content.rfind('.')
        if last_period > config.MAX_CONTENT_LENGTH * 0.8:
            content = content[:last_period + 1]
    
    return content.strip()


# ============== Main Crawling Functions ==============

def crawl_url_sync(url: str) -> Dict:
    """
    Crawl a single URL with fallback ladder:
    1. requests + BeautifulSoup (fast, works for most sites)
    2. Crawl4AI headless browser (for JS-heavy sites)
    """
    add_debug_log(f"🚀 Crawling: {url}")
    
    content = None
    method = None
    
    # Fallback 1: requests (fast)
    content, method = crawl_with_requests(url)
    
    # Check content quality
    if content:
        quality = assess_content_quality(content, url)
        if not quality["is_valid"]:
            add_debug_log(f"  ⚠️ Content quality issue: {quality['issues']}")
            content = None  # Try next fallback
    
    # Fallback 2: Crawl4AI (for JS sites)
    if not content:
        content, method = crawl_with_crawl4ai(url)
    
    # Final quality check
    quality = assess_content_quality(content, url) if content else {"is_valid": False, "quality": "NONE", "issues": ["No content"]}
    
    if content and quality["is_valid"]:
        add_debug_log(f"✅ Success: {len(content)} chars, quality={quality['quality']}, method={method}")
    else:
        add_debug_log(f"❌ Failed: {quality['issues']}")
    
    return {
        "url": url,
        "content": content or "Không thể crawl nội dung từ trang này.",
        "success": bool(content) and quality["is_valid"],
        "method": method,
        "quality": quality,
        "debug_info": "\n".join(get_debug_logs()[-10:])  # Last 10 logs
    }


def crawl_multiple_urls_sync(urls: List[str], concurrent: bool = True) -> List[Dict]:
    """
    Crawl multiple URLs with optional concurrent execution
    
    Args:
        urls: List of URLs to crawl
        concurrent: Whether to use concurrent crawling (default: True)
    """
    clear_debug_logs()
    start_time = datetime.now()
    urls_to_crawl = urls[:config.MAX_URLS_TO_CRAWL]
    add_debug_log(f"🔄 Starting crawl of {len(urls_to_crawl)} URLs (concurrent={concurrent})")
    
    if concurrent and len(urls_to_crawl) > 1:
        # Concurrent crawling with ThreadPoolExecutor (5 workers for faster crawling)
        results = [None] * len(urls_to_crawl)
        
        with ThreadPoolExecutor(max_workers=min(5, len(urls_to_crawl))) as executor:
            future_to_idx = {
                executor.submit(crawl_url_sync, url): i 
                for i, url in enumerate(urls_to_crawl)
            }
            
            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                try:
                    results[idx] = future.result()
                except Exception as e:
                    add_debug_log(f"❌ Concurrent crawl error for URL {idx}: {e}")
                    results[idx] = {
                        "url": urls_to_crawl[idx],
                        "content": "Lỗi crawl",
                        "success": False,
                        "method": "error",
                        "quality": {"is_valid": False, "issues": [str(e)]}
                    }
        
        # Filter None results
        results = [r for r in results if r is not None]
    else:
        # Sequential crawling
        results = []
        for i, url in enumerate(urls_to_crawl, 1):
            add_debug_log(f"\n{'='*50}")
            add_debug_log(f"📄 URL {i}/{len(urls_to_crawl)}")
            add_debug_log(f"{'='*50}")
            result = crawl_url_sync(url)
            results.append(result)
    
    # Calculate stats
    elapsed = (datetime.now() - start_time).total_seconds()
    successful = sum(1 for r in results if r.get("success", False))
    add_debug_log(f"\n🏁 Done: {successful}/{len(results)} successful in {elapsed:.1f}s")
    
    return results


async def crawl_multiple_urls(urls: List[str]) -> List[Dict]:
    """Async wrapper with concurrent crawling"""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, lambda: crawl_multiple_urls_sync(urls, concurrent=True))


# ============== Content Chunking ==============

def chunk_content(content: str, query: str, chunk_size: int = 2000) -> List[Dict]:
    """
    Split content into chunks, prioritizing chunks with query keywords
    """
    if len(content) <= chunk_size:
        return [{"text": content, "relevance": 1.0, "position": 0}]
    
    # Split into paragraphs
    paragraphs = content.split('\n\n')
    
    chunks = []
    current_chunk = ""
    
    for para in paragraphs:
        if len(current_chunk) + len(para) <= chunk_size:
            current_chunk += para + "\n\n"
        else:
            if current_chunk:
                chunks.append(current_chunk.strip())
            current_chunk = para + "\n\n"
    
    if current_chunk:
        chunks.append(current_chunk.strip())
    
    # Score chunks by keyword relevance
    query_terms = set(query.lower().split())
    scored_chunks = []
    
    for i, chunk in enumerate(chunks):
        chunk_lower = chunk.lower()
        matches = sum(1 for term in query_terms if term in chunk_lower)
        relevance = matches / len(query_terms) if query_terms else 0
        
        scored_chunks.append({
            "text": chunk,
            "relevance": relevance,
            "position": i
        })
    
    # Sort by relevance, keeping some positional diversity
    scored_chunks.sort(key=lambda x: (x["relevance"], -x["position"]), reverse=True)
    
    return scored_chunks


# ============== Formatting ==============

def format_crawled_content(results: List[Dict]) -> str:
    """Format crawled content for LLM processing"""
    formatted = []
    for i, result in enumerate(results, 1):
        if result["success"]:
            quality = result.get("quality", {}).get("quality", "UNKNOWN")
            formatted.append(
                f"--- Nguồn {i}: {result['url']} ---\n"
                f"[Chất lượng: {quality}]\n"
                f"{result['content']}\n"
            )
    
    if not formatted:
        return "Không thể lấy nội dung từ bất kỳ nguồn nào."
    
    return "\n".join(formatted)


def crawl_urls_sync(urls: List[str]) -> List[Dict]:
    """Synchronous wrapper"""
    return crawl_multiple_urls_sync(urls)
