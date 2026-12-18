"""Source Discovery Agent: retrieves research, official, encyclopedic, and news sources."""

from typing import Any, Dict, List

from database.vector_store import generate_embedding
from services.search_client import SearchClient


def run_source_discovery(
    queries: List[str],
    existing_sources: List[Dict[str, Any]],
    search_client: SearchClient,
    deep_search: bool = True,
) -> Dict[str, Any]:
    """Discover and deduplicate relevant sources across multiple queries."""
    seen_urls = {s["url"].strip().lower() for s in existing_sources if s.get("url")}
    discovered: List[Dict[str, Any]] = []
    per_query_limit = 5 if deep_search else 3

    for query in queries[:4]:
        hits = search_client.search(query, max_results=per_query_limit)
        for hit in hits:
            norm_url = hit.url.strip().lower()
            if not norm_url or norm_url in seen_urls:
                continue
            seen_urls.add(norm_url)
            text_for_embed = f"{hit.title}. {hit.snippet}"
            discovered.append(
                {
                    "url": hit.url,
                    "title": hit.title,
                    "domain": hit.domain,
                    "source_type": hit.source_type,
                    "snippet": hit.snippet,
                    "published_date": hit.published_date,
                    "embedding": generate_embedding(text_for_embed),
                }
            )

    all_sources = list(existing_sources) + discovered
    return {
        "new_sources_count": len(discovered),
        "sources": all_sources,
    }
