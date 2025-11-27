"""
Utility functions for the Web Search Chatbot
"""
import re
from typing import List, Optional


def count_tokens(text: str) -> int:
    """
    Count the number of tokens in a text string (rough estimation)
    
    Args:
        text: Input text
    
    Returns:
        Token count
    """
    # Rough estimation: ~4 characters per token for mixed Vietnamese/English
    return len(text) // 4


def truncate_to_token_limit(text: str, max_tokens: int) -> str:
    """
    Truncate text to fit within token limit
    
    Args:
        text: Input text
        max_tokens: Maximum tokens allowed
    
    Returns:
        Truncated text
    """
    # Character-based truncation (rough estimation: 4 chars per token)
    char_limit = max_tokens * 4
    if len(text) <= char_limit:
        return text
    return text[:char_limit]


def clean_url(url: str) -> str:
    """
    Clean and normalize a URL
    
    Args:
        url: Input URL
    
    Returns:
        Cleaned URL
    """
    # Remove tracking parameters
    tracking_params = ['utm_source', 'utm_medium', 'utm_campaign', 
                       'utm_term', 'utm_content', 'fbclid', 'gclid']
    
    from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
    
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
            parsed.netloc,
            parsed.path,
            parsed.params,
            cleaned_query,
            ''  # Remove fragment
        ))
        
        return cleaned_url
    except Exception:
        return url


def extract_domain(url: str) -> str:
    """
    Extract domain from URL
    
    Args:
        url: Input URL
    
    Returns:
        Domain string
    """
    from urllib.parse import urlparse
    
    try:
        parsed = urlparse(url)
        return parsed.netloc
    except Exception:
        return url


def is_valid_url(url: str) -> bool:
    """
    Check if a string is a valid URL
    
    Args:
        url: String to check
    
    Returns:
        True if valid URL
    """
    url_pattern = re.compile(
        r'^https?://'  # http:// or https://
        r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # domain
        r'localhost|'  # localhost
        r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # ...or ip
        r'(?::\d+)?'  # optional port
        r'(?:/?|[/?]\S+)$', re.IGNORECASE)
    
    return bool(url_pattern.match(url))


def format_number(num: int) -> str:
    """
    Format large numbers with commas
    
    Args:
        num: Number to format
    
    Returns:
        Formatted string
    """
    return f"{num:,}"


def summarize_text(text: str, max_sentences: int = 5) -> str:
    """
    Simple text summarization by extracting first N sentences
    
    Args:
        text: Input text
        max_sentences: Maximum sentences to keep
    
    Returns:
        Summarized text
    """
    # Split into sentences
    sentences = re.split(r'(?<=[.!?])\s+', text)
    
    if len(sentences) <= max_sentences:
        return text
    
    return ' '.join(sentences[:max_sentences])


def remove_html_tags(text: str) -> str:
    """
    Remove HTML tags from text
    
    Args:
        text: Input text with potential HTML
    
    Returns:
        Clean text
    """
    clean = re.compile('<.*?>')
    return re.sub(clean, '', text)


def normalize_whitespace(text: str) -> str:
    """
    Normalize whitespace in text
    
    Args:
        text: Input text
    
    Returns:
        Text with normalized whitespace
    """
    # Replace multiple spaces/tabs with single space
    text = re.sub(r'[ \t]+', ' ', text)
    # Replace multiple newlines with double newline
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def chunk_text(text: str, chunk_size: int = 2000, overlap: int = 200) -> List[str]:
    """
    Split text into overlapping chunks
    
    Args:
        text: Input text
        chunk_size: Size of each chunk
        overlap: Overlap between chunks
    
    Returns:
        List of text chunks
    """
    if len(text) <= chunk_size:
        return [text]
    
    chunks = []
    start = 0
    
    while start < len(text):
        end = start + chunk_size
        
        # Try to end at a sentence boundary
        if end < len(text):
            # Look for sentence end within last 20% of chunk
            search_start = end - int(chunk_size * 0.2)
            chunk_text = text[search_start:end]
            
            # Find last sentence end
            for punct in ['. ', '! ', '? ', '\n\n']:
                last_punct = chunk_text.rfind(punct)
                if last_punct != -1:
                    end = search_start + last_punct + len(punct)
                    break
        
        chunks.append(text[start:end].strip())
        start = end - overlap
    
    return chunks
