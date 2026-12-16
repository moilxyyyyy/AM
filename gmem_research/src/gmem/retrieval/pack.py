"""Reader packing. Citation tokens count toward the same budget as the text."""

from __future__ import annotations


def pack_reader(records: list[dict], budget_tokens: int, count_citations: bool = True) -> dict:
    items = []
    content_tokens = 0
    citation_tokens = 0
    for record in records:
        text = str(record.get("text", ""))
        citation = f"src:{record.get('id', '')}"
        text_cost = max(1, len(text.split())) if text else 0
        cite_cost = len(citation.split()) if count_citations else 0
        if content_tokens + citation_tokens + text_cost + cite_cost > budget_tokens:
            continue
        content_tokens += text_cost
        citation_tokens += cite_cost
        items.append({"id": record.get("id"), "text": text, "citation": citation if count_citations else ""})
    return {
        "items": items,
        "content_tokens": content_tokens,
        "citation_tokens": citation_tokens,
        "total_tokens": content_tokens + citation_tokens,
    }
