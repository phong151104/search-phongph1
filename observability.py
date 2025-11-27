"""
Observability utilities - tracing, metrics, and logging
"""
import time
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from collections import defaultdict


@dataclass
class StepTrace:
    """Trace for a single pipeline step"""
    step_name: str
    start_time: float = field(default_factory=time.time)
    end_time: Optional[float] = None
    status: str = "running"
    input_summary: str = ""
    output_summary: str = ""
    metadata: Dict = field(default_factory=dict)
    error: Optional[str] = None
    
    @property
    def duration_ms(self) -> float:
        if self.end_time:
            return (self.end_time - self.start_time) * 1000
        return (time.time() - self.start_time) * 1000
    
    def complete(self, status: str = "success", output_summary: str = ""):
        self.end_time = time.time()
        self.status = status
        self.output_summary = output_summary
    
    def fail(self, error: str):
        self.end_time = time.time()
        self.status = "error"
        self.error = error


@dataclass
class RequestTrace:
    """Full trace for a search request"""
    trace_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    question: str = ""
    start_time: float = field(default_factory=time.time)
    end_time: Optional[float] = None
    steps: List[StepTrace] = field(default_factory=list)
    metadata: Dict = field(default_factory=dict)
    
    @property
    def duration_ms(self) -> float:
        if self.end_time:
            return (self.end_time - self.start_time) * 1000
        return (time.time() - self.start_time) * 1000
    
    def start_step(self, step_name: str, input_summary: str = "") -> StepTrace:
        step = StepTrace(step_name=step_name, input_summary=input_summary)
        self.steps.append(step)
        return step
    
    def complete(self):
        self.end_time = time.time()
    
    def to_dict(self) -> Dict:
        return {
            "trace_id": self.trace_id,
            "question": self.question[:100],
            "duration_ms": round(self.duration_ms, 2),
            "steps": [
                {
                    "step": s.step_name,
                    "duration_ms": round(s.duration_ms, 2),
                    "status": s.status,
                    "error": s.error
                }
                for s in self.steps
            ]
        }


# Global metrics storage
_metrics: Dict[str, List] = defaultdict(list)
_traces: List[RequestTrace] = []
_current_trace: Optional[RequestTrace] = None


def start_trace(question: str) -> RequestTrace:
    """Start a new request trace"""
    global _current_trace
    trace = RequestTrace(question=question)
    _traces.append(trace)
    _current_trace = trace
    return trace


def get_current_trace() -> Optional[RequestTrace]:
    """Get the current active trace"""
    return _current_trace


def end_trace():
    """End the current trace"""
    global _current_trace
    if _current_trace:
        _current_trace.complete()
    _current_trace = None


def record_metric(name: str, value: float, tags: Dict = None):
    """Record a metric value"""
    _metrics[name].append({
        "value": value,
        "timestamp": time.time(),
        "tags": tags or {}
    })


def record_latency(step_name: str, duration_ms: float):
    """Record latency for a step"""
    record_metric(f"latency.{step_name}", duration_ms)


def record_crawl_result(domain: str, success: bool, method: str = ""):
    """Record crawl result for a domain"""
    record_metric("crawl.attempt", 1, {"domain": domain, "success": success, "method": method})


def record_token_usage(step_name: str, tokens: int):
    """Record token usage"""
    record_metric(f"tokens.{step_name}", tokens)


def get_metrics_summary() -> Dict:
    """Get summary of all metrics"""
    summary = {}
    
    for name, values in _metrics.items():
        if values:
            nums = [v["value"] for v in values]
            summary[name] = {
                "count": len(nums),
                "sum": sum(nums),
                "avg": sum(nums) / len(nums),
                "min": min(nums),
                "max": max(nums)
            }
    
    return summary


def get_latency_p95(step_name: str) -> float:
    """Get p95 latency for a step"""
    key = f"latency.{step_name}"
    if key not in _metrics or not _metrics[key]:
        return 0.0
    
    values = sorted([v["value"] for v in _metrics[key]])
    idx = int(len(values) * 0.95)
    return values[min(idx, len(values) - 1)]


def get_crawl_fail_rate_by_domain() -> Dict[str, float]:
    """Get crawl failure rate by domain"""
    domain_stats = defaultdict(lambda: {"success": 0, "fail": 0})
    
    for entry in _metrics.get("crawl.attempt", []):
        domain = entry.get("tags", {}).get("domain", "unknown")
        if entry.get("tags", {}).get("success"):
            domain_stats[domain]["success"] += 1
        else:
            domain_stats[domain]["fail"] += 1
    
    fail_rates = {}
    for domain, stats in domain_stats.items():
        total = stats["success"] + stats["fail"]
        if total > 0:
            fail_rates[domain] = round(stats["fail"] / total, 2)
    
    return fail_rates


def get_recent_traces(limit: int = 10) -> List[Dict]:
    """Get recent traces"""
    return [t.to_dict() for t in _traces[-limit:]]


def clear_metrics():
    """Clear all metrics"""
    _metrics.clear()


def clear_traces():
    """Clear all traces"""
    _traces.clear()


# Context manager for timing
class Timer:
    """Context manager for timing code blocks"""
    
    def __init__(self, name: str, record: bool = True):
        self.name = name
        self.record = record
        self.start_time = None
        self.duration_ms = 0
    
    def __enter__(self):
        self.start_time = time.time()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.duration_ms = (time.time() - self.start_time) * 1000
        if self.record:
            record_latency(self.name, self.duration_ms)
        return False

