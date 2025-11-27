"""
Web Search Chatbot - Main Streamlit Application
Enhanced version with advanced pipeline: Intent → Search → Score → Crawl → Evidence → Answer
"""
import streamlit as st
import asyncio
import re
from datetime import datetime
from typing import List, Dict

# Import custom modules
import config


def make_citations_clickable(answer: str, sources: List) -> str:
    """
    Convert [1], [2], etc. in answer to clickable links
    
    Args:
        answer: The answer text with [1], [2] citations
        sources: List of source dicts or strings with 'url' and 'title'
    
    Returns:
        Answer with clickable citation links
    """
    if not sources:
        return answer
    
    # Build source URL map
    source_urls = {}
    for i, source in enumerate(sources, 1):
        # Handle both dict and string sources
        if isinstance(source, dict):
            url = source.get("url", source.get("link", "#"))
            title = source.get("title", f"Nguồn {i}")
        elif isinstance(source, str):
            url = source
            title = f"Nguồn {i}"
        else:
            continue
        
        # Escape title for HTML
        title = str(title).replace('"', '&quot;').replace('<', '&lt;').replace('>', '&gt;')
        source_urls[i] = (url, title)
    
    def replace_citation(match):
        num = int(match.group(1))
        if num in source_urls:
            url, title = source_urls[num]
            return f'<a href="{url}" target="_blank" title="{title}" style="color: #4ecdc4; text-decoration: none; font-weight: bold;">[{num}]</a>'
        return match.group(0)
    
    # First, split combined citations like [1, 2, 3] into [1] [2] [3]
    def split_combined(match):
        nums = re.findall(r'\d+', match.group(0))
        return ' '.join(f'[{n}]' for n in nums)
    
    result = answer
    # Handle [1, 2, 3] or [1,2,3] format
    result = re.sub(r'\[[\d,\s]+\]', split_combined, result)
    
    # Replace individual [1], [2], etc.
    result = re.sub(r'\[(\d+)\]', replace_citation, result)
    # Also handle [Nguồn 1], [Nguồn 2]
    result = re.sub(r'\[Nguồn\s*(\d+)\]', replace_citation, result, flags=re.IGNORECASE)
    
    return result
from search_engine import (
    search_web, search_with_query_pack, format_search_results, 
    format_search_results_simple, get_urls_by_indices, 
    process_search_results, get_urls_from_scored_sources
)
from web_crawler import crawl_multiple_urls, format_crawled_content
from llm_processor import (
    analyze_intent_and_rewrite, score_and_select_sources,
    extract_evidence, format_evidence_set, generate_answer_with_citations,
    select_relevant_links, generate_answer
)
from query_processor import (
    apply_routing_rules, create_query_pack, sanitize_for_llm
)


# Page configuration
st.set_page_config(
    page_title="Web Search Chatbot",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for better UI - Dark Theme
st.markdown("""
<style>
    /* Main container */
    .main .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
        max-width: 100%;
    }
    
    /* Chat messages */
    .stChatMessage {
        background-color: transparent !important;
    }
    
    /* User message */
    [data-testid="stChatMessageContent"] {
        border-radius: 15px;
        padding: 10px 15px;
    }
    
    /* Title styling - Dark theme */
    .main-title {
        text-align: center;
        padding: 1rem 0;
        color: #ffffff;
        font-size: 2.5rem;
        font-weight: bold;
        margin-bottom: 0.5rem;
    }
    
    .subtitle {
        text-align: center;
        color: #888;
        margin-bottom: 2rem;
    }
    
    /* Log entry styling - Dark theme */
    .log-entry {
        padding: 8px 12px;
        margin: 4px 0;
        border-radius: 8px;
        font-size: 0.85rem;
        border-left: 3px solid;
        color: #fff;
    }
    
    .log-info {
        background-color: #1a3a5c;
        border-left-color: #00d4ff;
    }
    
    .log-success {
        background-color: #1a3d1a;
        border-left-color: #4caf50;
    }
    
    .log-warning {
        background-color: #3d3a1a;
        border-left-color: #ff9800;
    }
    
    .log-error {
        background-color: #3d1a1a;
        border-left-color: #f44336;
    }
    
    .log-time {
        color: #aaa;
        font-size: 0.75rem;
    }
    
    /* Source box - Dark theme */
    .source-item {
        background: #1e2a3a;
        padding: 10px 15px;
        margin: 5px 0;
        border-radius: 8px;
        border-left: 3px solid #00d4ff;
    }
    
    .source-item a {
        color: #00d4ff;
        text-decoration: none;
    }
    
    .source-item a:hover {
        text-decoration: underline;
    }
    
    /* Empty log state - Dark theme */
    .empty-log {
        text-align: center;
        padding: 30px;
        color: #666;
    }
    
    /* Sidebar styling - Dark theme */
    [data-testid="stSidebar"] {
        background-color: #0e1117;
    }
    
    [data-testid="stSidebar"] .block-container {
        padding-top: 1rem;
    }
    
    /* Button styling */
    .stButton > button {
        border-radius: 10px;
        padding: 0.5rem 1rem;
        width: 100%;
    }
    
    /* Slider styling */
    .stSlider > div > div > div > div {
        background-color: #ff4b4b;
    }
    
    /* API status - Dark theme */
    .api-status-ok {
        background: #1a3d1a;
        padding: 10px;
        border-radius: 8px;
        margin: 10px 0;
        border-left: 3px solid #4caf50;
        color: #fff;
    }
    
    /* Expander styling */
    .streamlit-expanderHeader {
        background-color: #1e2a3a !important;
        border-radius: 8px;
    }
    
    /* Help icon tooltip - Dark theme */
    .help-icon {
        color: #888;
        cursor: help;
    }
</style>
""", unsafe_allow_html=True)


# Initialize session state
def init_session_state():
    """Initialize all session state variables"""
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "search_history" not in st.session_state:
        st.session_state.search_history = []
    if "logs" not in st.session_state:
        st.session_state.logs = []
    if "current_step" not in st.session_state:
        st.session_state.current_step = ""
    if "step_logs" not in st.session_state:
        # Enhanced organized logs by step
        st.session_state.step_logs = {
            "intent": {"title": "🎯 Phân tích ý định", "status": "pending", "logs": []},
            "search": {"title": "🔍 Tìm kiếm", "status": "pending", "logs": []},
            "score": {"title": "⭐ Chấm điểm nguồn", "status": "pending", "logs": []},
            "crawl": {"title": "📄 Crawl", "status": "pending", "logs": []},
            "evidence": {"title": "📋 Trích xuất bằng chứng", "status": "pending", "logs": []},
            "generate": {"title": "💡 Tạo câu trả lời", "status": "pending", "logs": []}
        }
    if "use_enhanced_pipeline" not in st.session_state:
        st.session_state.use_enhanced_pipeline = True


def add_log(message: str, level: str = "info", step: str = None, details: str = None, data: dict = None):
    """Add a log entry with timestamp to a specific step"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    log_entry = {
        "time": timestamp,
        "message": message,
        "level": level,
        "details": details,
        "data": data
    }
    
    st.session_state.logs.append(log_entry)
    
    if step and step in st.session_state.step_logs:
        st.session_state.step_logs[step]["logs"].append(log_entry)


def update_step_status(step: str, status: str):
    """Update the status of a step: pending, running, success, error"""
    if step in st.session_state.step_logs:
        st.session_state.step_logs[step]["status"] = status


def clear_logs():
    """Clear all logs"""
    st.session_state.logs = []
    st.session_state.step_logs = {
        "intent": {"title": "🎯 Phân tích ý định", "status": "pending", "logs": []},
        "search": {"title": "🔍 Tìm kiếm", "status": "pending", "logs": []},
        "score": {"title": "⭐ Chấm điểm nguồn", "status": "pending", "logs": []},
        "crawl": {"title": "📄 Crawl", "status": "pending", "logs": []},
        "evidence": {"title": "📋 Trích xuất bằng chứng", "status": "pending", "logs": []},
        "generate": {"title": "💡 Tạo câu trả lời", "status": "pending", "logs": []}
    }


def check_api_keys() -> tuple[bool, str]:
    """Check if required API keys are configured"""
    missing = []
    if not config.SERPAPI_KEY:
        missing.append("SERPAPI_KEY")
    if not config.GEMINI_API_KEY:
        missing.append("GEMINI_API_KEY")
    
    if missing:
        return False, f"Thiếu API keys: {', '.join(missing)}"
    return True, ""


# ============== ENHANCED PIPELINE ==============

async def process_question_enhanced(question: str, log_container) -> Dict:
    """
    Enhanced pipeline: Intent → Search → Score → Crawl → Evidence → Answer
    """
    result = {
        "answer": "",
        "sources": [],
        "search_results": [],
        "scored_sources": [],
        "crawled_content": [],
        "evidence": [],
        "intent_analysis": {}
    }
    
    clear_logs()
    
    # ===== STEP 0: Intent Classification + Query Rewriting + Routing Rules =====
    update_step_status("intent", "running")
    add_log(f"📝 Câu hỏi gốc: {question}", "info", "intent")
    add_log("🎯 Phân tích ý định và áp dụng routing rules...", "info", "intent")
    
    with st.status("🎯 Phân tích ý định...", expanded=False) as status:
        # First get LLM analysis
        llm_result = analyze_intent_and_rewrite(question)
        
        # Apply routing rules to enhance/override LLM result
        intent_result = apply_routing_rules(question, llm_result)
        result["intent_analysis"] = intent_result
        
        intent = intent_result.get("intent", "FACTUAL")
        freshness = intent_result.get("freshness", "EVERGREEN")
        primary_query = intent_result.get("primary_query", question)
        
        # Create query pack with weights
        query_pack = create_query_pack(question, intent_result)
        intent_result["query_pack"] = query_pack.queries
        
        # Log routing signals
        routing_signals = intent_result.get("routing_signals", [])
        entities = intent_result.get("entity_mentions", [])
        
        output_log = f"Intent: {intent} {'(rule override)' if intent_result.get('intent_override') else ''}\n"
        output_log += f"Freshness: {freshness} {'(rule override)' if intent_result.get('freshness_override') else ''}\n"
        output_log += f"Primary Query: {primary_query}\n"
        output_log += f"Query Pack: {len(query_pack.queries)} queries\n"
        if routing_signals:
            output_log += f"Routing Signals: {routing_signals}\n"
        if entities:
            output_log += f"Entities: {entities}\n"
        output_log += f"Reasoning: {intent_result.get('reasoning', '')}"
        
        add_log(f"✅ Ý định: {intent} | Freshness: {freshness}", "success", "intent", data={
            "input": question,
            "output": output_log
        })
        
        update_step_status("intent", "success")
        status.update(label=f"✅ Ý định: {intent}", state="complete")
    
    # ===== STEP 1: Search with Multiple Query Variants =====
    update_step_status("search", "running")
    queries_list = [q.get("query", "") for q in query_pack.queries]
    add_log(f"🔍 Tìm kiếm đa chiều với {len(queries_list)} queries", "info", "search")
    
    # Log all queries being executed
    queries_log = "\n".join([f"  [{i+1}] {q.get('query', '')} (w={q.get('weight', 0):.1f}, {q.get('type', '')})" 
                            for i, q in enumerate(query_pack.queries)])
    add_log(f"📝 Queries:\n{queries_log}", "info", "search")
    
    with st.status(f"🔍 Đang search {len(queries_list)} queries...", expanded=False) as status:
        # Search with all query variants (max 5 queries)
        search_results = search_with_query_pack(query_pack.queries, freshness=freshness, max_queries=5)
        
        if not search_results:
            # Fallback to original query
            add_log("⚠️ Query pack không có kết quả, thử query gốc...", "warning", "search")
            from search_engine import search_web
            search_results = search_web(question, freshness=freshness)
        
        if not search_results:
            add_log("❌ Không tìm thấy kết quả nào", "error", "search")
            update_step_status("search", "error")
            status.update(label="❌ Không tìm thấy kết quả", state="error")
            result["answer"] = "Xin lỗi, không tìm thấy kết quả nào cho câu hỏi của bạn."
            return result
        
        # Process results with intent awareness
        required_kw = intent_result.get("required_keywords", [])
        exclude_kw = intent_result.get("exclude_keywords", [])
        
        search_results = process_search_results(
            primary_query, search_results,
            intent=intent,
            freshness=freshness,
            required_keywords=required_kw,
            exclude_keywords=exclude_kw
        )
        
        result["search_results"] = search_results
        
        # Log results with more details
        search_output = []
        for r in search_results[:10]:
            trusted = "⭐" if r.get("is_trusted") else ""
            matched = r.get("matched_queries", [])
            match_info = f" (matched: {len(matched)} queries)" if matched else ""
            search_output.append(f"[{r['index']}] {trusted} {r['title']}{match_info}\n    Score: {r.get('relevance_score', 0):.1f} | {r['link']}")
        
        add_log(f"✅ Tìm thấy {len(search_results)} kết quả từ {len(queries_list)} queries (đã merge & xếp hạng)", "success", "search", data={
            "input": f"Queries executed: {len(queries_list)}\nFreshness: {freshness}\n\nQueries:\n{queries_log}",
            "output": "\n\n".join(search_output)
        })
        
        update_step_status("search", "success")
        status.update(label=f"✅ {len(search_results)} kết quả", state="complete")
    
    # ===== STEP 2: LLM Source Scoring =====
    update_step_status("score", "running")
    add_log("⭐ LLM đang chấm điểm và chọn nguồn...", "info", "score")
    
    with st.status("⭐ Đang chấm điểm nguồn...", expanded=False) as status:
        formatted_results = format_search_results(search_results)
        
        add_log(f"📊 Gửi {len(search_results)} kết quả cho LLM", "info", "score", data={
            "input": f"Câu hỏi: {question}\nIntent: {intent}\nFreshness: {freshness}\n\n{formatted_results[:3000]}"
        })
        
        scored_result = score_and_select_sources(
            question, intent, freshness, formatted_results,
            max_urls=config.MAX_URLS_TO_CRAWL,
            max_per_domain=config.MAX_LINKS_PER_DOMAIN
        )
        
        selected_sources = scored_result.get("selected_sources", [])
        rejected_sources = scored_result.get("rejected_sources", [])
        result["scored_sources"] = selected_sources
        
        # Get URLs from selected sources
        selected_urls = get_urls_from_scored_sources(selected_sources, search_results)
        result["sources"] = selected_urls
        
        # Log scoring details
        score_output = []
        for s in selected_sources:
            score_output.append(f"[{s.get('index')}] Score: {s.get('score', 0)} | {s.get('reason', '')}\n    Expected: {s.get('expected_evidence', '')}")
        
        rejected_output = [f"[{r.get('index')}] {r.get('reason', '')}" for r in rejected_sources[:5]]
        
        add_log(f"✅ Đã chọn {len(selected_urls)} nguồn tốt nhất", "success", "score", data={
            "output": f"SELECTED ({len(selected_sources)}):\n" + "\n\n".join(score_output) + f"\n\nREJECTED ({len(rejected_sources)}):\n" + "\n".join(rejected_output)
        })
        
        update_step_status("score", "success")
        status.update(label=f"✅ Chọn {len(selected_urls)} nguồn", state="complete")
    
    # ===== STEP 3: Crawl selected URLs =====
    update_step_status("crawl", "running")
    add_log("📄 Bắt đầu crawl nội dung...", "info", "crawl")
    
    urls_list = "\n".join([f"{i}. {url}" for i, url in enumerate(selected_urls, 1)])
    add_log(f"🔗 {len(selected_urls)} URL cần crawl", "info", "crawl", data={
        "input": urls_list
    })
    
    with st.status("📄 Đang crawl...", expanded=False) as status:
        crawl_results = await crawl_multiple_urls(selected_urls)
        result["crawled_content"] = crawl_results
        
        successful = sum(1 for r in crawl_results if r["success"])
        failed = len(crawl_results) - successful
        
        for i, r in enumerate(crawl_results, 1):
            quality = r.get("quality", {})
            method = r.get("method", "unknown")
            
            if r["success"]:
                content_len = len(r["content"])
                preview = r["content"][:400].replace('\n', ' ')[:400]
                add_log(f"✅ Nguồn {i}: {content_len:,} chars | {quality.get('quality', 'N/A')} | {method}", "success", "crawl", data={
                    "input": r["url"],
                    "output": f"Quality: {quality.get('quality')}\nMethod: {method}\nPreview:\n{preview}..."
                })
            else:
                issues = quality.get("issues", ["Unknown"])
                add_log(f"❌ Nguồn {i}: Thất bại - {issues}", "error", "crawl", data={
                    "input": r["url"],
                    "output": f"Issues: {issues}"
                })
        
        add_log(f"📊 Crawl: {successful}/{len(selected_urls)} thành công", "success" if failed == 0 else "warning", "crawl")
        update_step_status("crawl", "success" if successful > 0 else "error")
        status.update(label=f"✅ Crawl {successful}/{len(selected_urls)}", state="complete")
    
    # ===== STEP 3.5: Evidence Extraction =====
    update_step_status("evidence", "running")
    add_log("📋 Trích xuất bằng chứng từ nội dung...", "info", "evidence")
    
    with st.status("📋 Trích xuất bằng chứng...", expanded=False) as status:
        evidence_list = []
        
        for i, r in enumerate(crawl_results, 1):
            if not r["success"]:
                continue
            
            add_log(f"🔍 Trích xuất từ nguồn {i}...", "info", "evidence")
            
            evidence = extract_evidence(question, i, r["url"], r["content"])
            evidence_list.append(evidence)
            
            claims = evidence.get("evidence", [])
            add_log(f"✅ Nguồn {i}: {len(claims)} bằng chứng", "success", "evidence", data={
                "input": f"URL: {r['url']}\nContent length: {len(r['content'])} chars",
                "output": f"Quality: {evidence.get('source_quality')}\nSummary: {evidence.get('source_summary', '')}\nClaims: {len(claims)}"
            })
        
        result["evidence"] = evidence_list
        evidence_set = format_evidence_set(evidence_list)
        
        total_claims = sum(len(e.get("evidence", [])) for e in evidence_list)
        add_log(f"📊 Tổng: {total_claims} bằng chứng từ {len(evidence_list)} nguồn", "success", "evidence")
        
        update_step_status("evidence", "success")
        status.update(label=f"✅ {total_claims} bằng chứng", state="complete")
    
    # ===== STEP 4: Generate Citation-aware Answer =====
    update_step_status("generate", "running")
    add_log("💡 Tạo câu trả lời với trích dẫn...", "info", "generate")
    
    with st.status("💡 Đang tạo câu trả lời...", expanded=False) as status:
        add_log(f"🤖 Gửi {total_claims} bằng chứng cho {config.GEMINI_MODEL}", "info", "generate", data={
            "input": f"Question: {question}\nIntent: {intent}\nEvidence set length: {len(evidence_set)} chars\n\nEvidence preview:\n{evidence_set[:2000]}..."
        })
        
        # Pass evidence count for coverage validation
        answer = generate_answer_with_citations(question, intent, evidence_set, evidence_count=len(result["evidence"]))
        result["answer"] = answer
        
        add_log(f"✅ Câu trả lời: {len(answer):,} ký tự", "success", "generate", data={
            "output": answer[:1500] + ("..." if len(answer) > 1500 else "")
        })
        add_log("🎉 Hoàn tất pipeline!", "success", "generate")
        
        update_step_status("generate", "success")
        status.update(label="✅ Hoàn tất!", state="complete")
    
    return result


# ============== LEGACY PIPELINE (for comparison) ==============

async def process_question_legacy(question: str, log_container) -> Dict:
    """Legacy pipeline for backward compatibility"""
    result = {
        "answer": "",
        "sources": [],
        "search_results": [],
        "selected_indices": [],
        "crawled_content": []
    }
    
    clear_logs()
    
    # Step 1: Search
    update_step_status("search", "running")
    add_log(f"📝 Câu hỏi: {question}", "info", "search")
    
    with st.status("🔍 Đang tìm kiếm...", expanded=False) as status:
        search_results = search_web(question)
        
        if not search_results:
            add_log("❌ Không tìm thấy kết quả", "error", "search")
            update_step_status("search", "error")
            result["answer"] = "Không tìm thấy kết quả."
            return result
        
        result["search_results"] = search_results
        add_log(f"✅ {len(search_results)} kết quả", "success", "search")
        update_step_status("search", "success")
        status.update(label=f"✅ {len(search_results)} kết quả", state="complete")
    
    # Step 2: Select links
    update_step_status("score", "running")
    
    with st.status("🤖 Phân tích...", expanded=False) as status:
        formatted = format_search_results_simple(search_results)
        selected_indices = select_relevant_links(question, formatted)
        result["selected_indices"] = selected_indices
        
        selected_urls = get_urls_by_indices(search_results, selected_indices)
        result["sources"] = selected_urls
        
        add_log(f"✅ Chọn {len(selected_urls)} nguồn", "success", "score")
        update_step_status("score", "success")
        status.update(label=f"✅ {len(selected_urls)} nguồn", state="complete")
    
    # Step 3: Crawl
    update_step_status("crawl", "running")
    
    with st.status("📄 Crawl...", expanded=False) as status:
        crawl_results = await crawl_multiple_urls(selected_urls)
        result["crawled_content"] = crawl_results
        
        successful = sum(1 for r in crawl_results if r["success"])
        add_log(f"✅ Crawl {successful}/{len(selected_urls)}", "success", "crawl")
        update_step_status("crawl", "success")
        status.update(label=f"✅ {successful}/{len(selected_urls)}", state="complete")
    
    # Step 4: Generate answer
    update_step_status("generate", "running")
    
    with st.status("💡 Tạo câu trả lời...", expanded=False) as status:
        web_content = format_crawled_content(crawl_results)
        answer = generate_answer(question, web_content)
        result["answer"] = answer
        
        add_log("✅ Hoàn tất", "success", "generate")
        update_step_status("generate", "success")
        status.update(label="✅ Hoàn tất", state="complete")
    
    return result


def render_step_logs(log_col):
    """Render logs organized by steps with expandable sections"""
    with log_col:
        st.markdown("### 📋 Activity Log")
        st.markdown('<div style="font-size: 0.8rem; color: #888; margin-bottom: 10px;">Click vào từng bước để xem chi tiết</div>', unsafe_allow_html=True)
        st.markdown("---")
        
        has_logs = any(len(step_data["logs"]) > 0 for step_data in st.session_state.step_logs.values())
        
        if not has_logs:
            st.markdown("""
                <div class="empty-log">
                    <p style="font-size: 1.5rem;">📭</p>
                    <p><strong>Chưa có log</strong></p>
                    <p style="font-size: 0.85rem; color: #888;">Đặt câu hỏi để bắt đầu</p>
                </div>
            """, unsafe_allow_html=True)
        else:
            for step_key, step_data in st.session_state.step_logs.items():
                if len(step_data["logs"]) == 0:
                    continue
                
                status = step_data["status"]
                if status == "success":
                    status_icon = "✅"
                elif status == "error":
                    status_icon = "❌"
                elif status == "warning":
                    status_icon = "⚠️"
                elif status == "running":
                    status_icon = "🔄"
                else:
                    status_icon = "⏳"
                
                step_title = f"{status_icon} {step_data['title']} ({len(step_data['logs'])})"
                
                with st.expander(step_title, expanded=(status == "running")):
                    for log in step_data["logs"]:
                        level_class = f"log-{log['level']}"
                        st.markdown(f"""
                            <div class="log-entry {level_class}">
                                <span class="log-time">[{log['time']}]</span> {log['message']}
                            </div>
                        """, unsafe_allow_html=True)
                        
                        if log.get("details"):
                            st.markdown(f"""
                                <div class="log-details">
                                    <pre style="white-space: pre-wrap; word-wrap: break-word; font-size: 0.75rem; background: #1a1a2e; padding: 8px; border-radius: 4px; margin: 4px 0 8px 20px; max-height: 200px; overflow-y: auto;">{log['details']}</pre>
                                </div>
                            """, unsafe_allow_html=True)
                        
                        if log.get("data"):
                            data = log["data"]
                            if data.get("input"):
                                st.markdown(f"""
                                    <div class="log-data" style="margin-left: 20px; margin-bottom: 4px;">
                                        <span style="color: #4ecdc4; font-size: 0.75rem; font-weight: bold;">📥 INPUT:</span>
                                        <pre style="white-space: pre-wrap; word-wrap: break-word; font-size: 0.7rem; background: #0d3331; padding: 6px; border-radius: 4px; margin-top: 2px; max-height: 150px; overflow-y: auto; border-left: 3px solid #4ecdc4;">{data['input']}</pre>
                                    </div>
                                """, unsafe_allow_html=True)
                            if data.get("output"):
                                st.markdown(f"""
                                    <div class="log-data" style="margin-left: 20px; margin-bottom: 8px;">
                                        <span style="color: #ff6b6b; font-size: 0.75rem; font-weight: bold;">📤 OUTPUT:</span>
                                        <pre style="white-space: pre-wrap; word-wrap: break-word; font-size: 0.7rem; background: #2d1f1f; padding: 6px; border-radius: 4px; margin-top: 2px; max-height: 150px; overflow-y: auto; border-left: 3px solid #ff6b6b;">{data['output']}</pre>
                                    </div>
                                """, unsafe_allow_html=True)


def display_sources(sources: List[str]):
    """Display source URLs in a nice format"""
    if sources:
        with st.expander("📚 Nguồn tham khảo", expanded=False):
            for i, url in enumerate(sources, 1):
                st.markdown(f"""
                    <div class="source-item">
                        <strong>{i}.</strong> <a href="{url}" target="_blank">{url}</a>
                    </div>
                """, unsafe_allow_html=True)


def left_sidebar():
    """Render left sidebar with settings and logs"""
    with st.sidebar:
        st.markdown("## 🔍 Web Search Chatbot")
        
        keys_ok, error_msg = check_api_keys()
        
        if keys_ok:
            st.markdown("""
                <div class="api-status-ok">
                    ✅ <strong>API Keys:</strong> Đã cấu hình
                </div>
            """, unsafe_allow_html=True)
        else:
            st.error(f"❌ {error_msg}")
        
        st.markdown("---")
        st.markdown("### 🔧 Cấu hình")
        
        # Pipeline toggle
        use_enhanced = st.checkbox(
            "Sử dụng pipeline nâng cao",
            value=st.session_state.use_enhanced_pipeline,
            help="Pipeline nâng cao: Intent → Search → Score → Crawl → Evidence → Answer"
        )
        st.session_state.use_enhanced_pipeline = use_enhanced
        
        config.MAX_SEARCH_RESULTS = st.slider(
            "Số kết quả tìm kiếm",
            min_value=5,
            max_value=20,
            value=config.MAX_SEARCH_RESULTS,
            help="Số lượng kết quả tìm kiếm từ Google"
        )
        
        config.MAX_URLS_TO_CRAWL = st.slider(
            "Số trang crawl",
            min_value=1,
            max_value=10,
            value=config.MAX_URLS_TO_CRAWL,
            help="Số trang web sẽ được crawl để lấy nội dung"
        )
        
        st.markdown("---")
        st.markdown("### 🤖 Model")
        
        model_options = ["gemini-2.5-flash", "gemini-2.5-pro"]
        current_model = config.GEMINI_MODEL if config.GEMINI_MODEL in model_options else model_options[0]
        
        selected_model = st.selectbox(
            "Chọn model",
            options=model_options,
            index=model_options.index(current_model)
        )
        config.GEMINI_MODEL = selected_model
        
        st.markdown("---")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("🗑️ Xóa chat", use_container_width=True):
                st.session_state.messages = []
                st.rerun()
        
        with col2:
            if st.button("🗑️ Xóa log", use_container_width=True):
                clear_logs()
                st.rerun()
        
        st.markdown("---")
        
        with st.expander("📖 Hướng dẫn", expanded=False):
            if st.session_state.use_enhanced_pipeline:
                st.markdown("""
                **Pipeline nâng cao gồm 6 bước:**
                1. 🎯 **Phân tích ý định**: Hiểu câu hỏi, tối ưu query
                2. 🔍 **Tìm kiếm**: Tìm trên Google, lọc & xếp hạng
                3. ⭐ **Chấm điểm nguồn**: LLM đánh giá từng nguồn
                4. 📄 **Crawl**: Lấy nội dung (requests → Crawl4AI)
                5. 📋 **Trích xuất bằng chứng**: Lấy claims quan trọng
                6. 💡 **Tạo câu trả lời**: Trả lời với trích dẫn
                """)
            else:
                st.markdown("""
                **Pipeline cơ bản gồm 4 bước:**
                1. 🔍 Tìm kiếm trên Google
                2. 🤖 Chọn nguồn phù hợp
                3. 📄 Crawl nội dung
                4. 💡 Tạo câu trả lời
                """)


def render_right_log_panel(log_col):
    """Render log panel in right column"""
    with log_col:
        st.markdown("""
            <div style="background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); 
                        padding: 15px; border-radius: 10px; margin-bottom: 15px;
                        border: 1px solid #0f3460;">
                <h3 style="margin: 0; color: #4ecdc4; display: flex; align-items: center; gap: 8px;">
                    📋 Activity Log
                </h3>
            </div>
        """, unsafe_allow_html=True)
        
        has_logs = any(len(step_data["logs"]) > 0 for step_data in st.session_state.step_logs.values())
        
        if not has_logs:
            st.markdown("""
                <div style="text-align: center; padding: 40px 20px; 
                            background: rgba(255,255,255,0.03); border-radius: 10px;
                            border: 1px dashed #333;">
                    <p style="font-size: 2rem; margin-bottom: 10px;">📭</p>
                    <p style="color: #888; margin: 0;">Chưa có log. Đặt câu hỏi để bắt đầu.</p>
                </div>
            """, unsafe_allow_html=True)
        else:
            for step_key, step_data in st.session_state.step_logs.items():
                if len(step_data["logs"]) == 0:
                    continue
                
                status = step_data["status"]
                status_icons = {"success": "✅", "error": "❌", "warning": "⚠️", "running": "🔄"}
                status_icon = status_icons.get(status, "⏳")
                
                step_title = f"{status_icon} {step_data['title']} ({len(step_data['logs'])})"
                
                with st.expander(step_title, expanded=False):
                    for log in step_data["logs"]:
                        level_colors = {"info": "#00d4ff", "success": "#4caf50", "warning": "#ff9800", "error": "#f44336"}
                        color = level_colors.get(log['level'], "#888")
                        
                        st.markdown(f"<small style='color:{color}'>[{log['time']}] {log['message']}</small>", unsafe_allow_html=True)
                        
                        if log.get("data"):
                            data = log["data"]
                            if data.get("input"):
                                st.caption("📥 INPUT:")
                                st.code(str(data['input'])[:400] + ("..." if len(str(data['input'])) > 400 else ""), language=None)
                            if data.get("output"):
                                st.caption("📤 OUTPUT:")
                                st.code(str(data['output'])[:400] + ("..." if len(str(data['output'])) > 400 else ""), language=None)


def main():
    """Main application function"""
    init_session_state()
    left_sidebar()
    
    keys_ok, error_msg = check_api_keys()
    if not keys_ok:
        st.error(f"⚠️ {error_msg}")
        st.info("Vui lòng cấu hình API keys trong file .env")
        return
    
    # Two column layout: Chat (left) + Log (right)
    chat_col, log_col = st.columns([3, 1.2])
    
    with chat_col:
        # Display chat messages
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                if message["role"] == "assistant" and "sources" in message:
                    # Make citations clickable for assistant messages
                    content_with_links = make_citations_clickable(message["content"], message["sources"])
                    st.markdown(content_with_links, unsafe_allow_html=True)
                    display_sources(message["sources"])
                else:
                    st.markdown(message["content"])
    
    # Render log panel on right
    render_right_log_panel(log_col)
    
    # Chat input at bottom (outside columns so it spans full width)
    if prompt := st.chat_input("Nhập câu hỏi của bạn..."):
        st.session_state.messages.append({"role": "user", "content": prompt})
        
        with chat_col:
            with st.chat_message("user"):
                st.markdown(prompt)
            
            with st.chat_message("assistant"):
                with st.spinner("Đang xử lý..."):
                    # Choose pipeline
                    if st.session_state.use_enhanced_pipeline:
                        result = asyncio.run(process_question_enhanced(prompt, None))
                    else:
                        result = asyncio.run(process_question_legacy(prompt, None))
                    
                    # Make citations clickable
                    answer_with_links = make_citations_clickable(result["answer"], result["sources"])
                    st.markdown(answer_with_links, unsafe_allow_html=True)
                    display_sources(result["sources"])
                    
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": result["answer"],
                        "sources": result["sources"]
                    })
        
        # Force rerun to update log panel
        st.rerun()


if __name__ == "__main__":
    main()
