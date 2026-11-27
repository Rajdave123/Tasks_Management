import re
from datetime import date, timedelta

def parse_task_text(text, today):
    """Convert plain English to task fields; this function can be swapped for an LLM later."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must not be empty")
    raw = text.strip()
    lower = raw.lower()
    due_date = None
    if "tomorrow" in lower:
        due_date = today + timedelta(days=1)
    elif re.search(r"\b(?:on\s+)?1st\b", lower):
        due_date = date(today.year, today.month, 1)
        if due_date <= today:
            due_date = date(today.year + (today.month == 12), today.month % 12 + 1, 1)
    recurrence = "monthly" if "every month" in lower or "monthly" in lower else ""
    cleaned = re.sub(r"\bon\s+the\s+1st\s+of\s+every\s+month\b", "", raw, flags=re.I)
    cleaned = re.sub(r"\b(?:tomorrow|every month|monthly|on\s+the\s+1st|on\s+1st|the\s+1st|1st)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+on\s*$", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-")
    cleaned = re.sub(r"^(remind me to|remind me|remember to)\s+", "", cleaned, flags=re.I).strip()
    return {"title": (cleaned or raw)[:255], "description": raw, "due_date": due_date, "recurrence": recurrence}

def break_down_task(task):
    """Split a task title into candidate child tasks, with a simple fallback template."""
    parts = [p.strip(" .") for p in re.split(r"\s+and\s+|,", task.title, flags=re.I) if p.strip(" .")]
    if len(parts) <= 1:
        parts = [f"Plan: {task.title}", f"Complete: {task.title}"]
    return [{"title": part, "description": "Details for " + part, "priority": task.priority} for part in parts]
