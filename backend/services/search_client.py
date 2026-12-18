"""Free & API-backed Web Search Gateway with Auto-Spellcheck, Wikipedia Infobox Facts, Images & Strict Relevance Filtering."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import html
import re
from typing import List, Optional, Set, Tuple
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

import httpx

from config import get_settings

_WIKI_HEADERS = {
    "User-Agent": "VERITASResearchBot/1.0 (mailto:research@veritas.local)",
}
_WEB_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
}

_STOPWORDS: Set[str] = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "what", "who", "whom", "whose", "which", "when", "where", "why", "how",
    "do", "does", "did", "can", "could", "will", "would", "should", "may",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "about",
    "and", "or", "but", "not", "this", "that", "these", "those", "it",
    "tell", "me", "explain", "give", "info", "information", "please", "compare",
    "current", "currently", "latest", "recent", "today", "now", "new",
}

_INFOBOX_KEYS = (
    ("incumbent", "Current incumbent"),
    ("officeholder", "Current officeholder"),
    ("prime_minister", "Prime Minister"),
    ("president", "President"),
    ("leader_name", "Leader"),
    ("capital", "Capital"),
    ("founder", "Founder"),
    ("founders", "Founders"),
    ("ceo", "CEO"),
    ("creator", "Creator"),
    ("developer", "Developer"),
    ("headquarters", "Headquarters"),
    ("currency", "Currency"),
)


@dataclass
class SearchResult:
    url: str
    title: str
    domain: str
    source_type: str  # official | research | news | encyclopedia
    snippet: str
    published_date: Optional[str] = None
    image_url: Optional[str] = None
    query_match_score: float = 0.0


def extract_core_terms(query: str) -> List[str]:
    tokens = re.findall(r"[a-zA-Z0-9]{2,}", (query or "").lower())
    core = [t for t in tokens if t not in _STOPWORDS]
    return core if core else tokens


def build_focused_query(query: str) -> str:
    core = extract_core_terms(query)
    return " ".join(core[:7]) if core else query.strip()


def _extract_domain(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    return host[4:] if host.startswith("www.") else host


def classify_source_type(url: str, title: str = "") -> str:
    domain = _extract_domain(url)
    lower_title = title.lower()
    if any(
        domain.endswith(sfx) or kw in domain
        for sfx, kw in [
            (".gov", "epa."),
            (".edu", "iea.org"),
            (".int", "who.int"),
            (".mil", "ipcc.ch"),
            (".gov.uk", "europa.eu"),
        ]
    ) or any(k in domain for k in ["epa.gov", "energy.gov", "iea.org", "who.int", "nasa.gov", "ipcc.ch", "europa.eu", "gov.in"]):
        return "official"
    if any(
        k in domain
        for k in [
            "openalex.org",
            "doi.org",
            "nature.com",
            "science.org",
            "sciencedirect.com",
            "springer.com",
            "arxiv.org",
            "pubmed",
            "ncbi.nlm.nih.gov",
            "ieee.org",
            "theicct.org",
            "mit.edu",
        ]
    ) or "journal" in lower_title or "study" in lower_title:
        return "research"
    if "wikipedia.org" in domain or "britannica.com" in domain:
        return "encyclopedia"
    return "news"


def _clean_wikitext_value(raw: str) -> str:
    val = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    val = re.sub(r"<ref[^>]*>.*?</ref>", "", val, flags=re.S)
    val = re.sub(r"<ref[^/>]*/>", "", val)
    val = re.sub(r"<[^>]+>", " ", val)
    val = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", val)
    val = re.sub(r"\{\{[^{}]*\}\}", "", val)
    val = re.sub(r"\s+", " ", val).strip(" ,;|")
    return val[:120]


def _compute_match_score(query: str, title: str, snippet: str, source_type: str) -> float:
    core = extract_core_terms(query)
    if not core:
        return 0.5
    title_l = title.lower()
    body_l = f"{title_l} {snippet.lower()}"
    title_hits = sum(1 for term in core if term in title_l)
    body_hits = sum(1 for term in core if term in body_l)
    phrase = " ".join(core[:3])
    phrase_bonus = 0.25 if len(core) >= 2 and phrase in body_l else 0.0
    source_bonus = 0.14 if source_type in {"encyclopedia", "official", "news"} else 0.0
    score = (title_hits / len(core)) * 0.45 + (body_hits / len(core)) * 0.40 + phrase_bonus + source_bonus
    return round(min(1.0, score), 3)


def _passes_relevance_gate(query: str, item: SearchResult) -> bool:
    core = extract_core_terms(query)
    if len(core) <= 1:
        return True
    body_l = f"{item.title} {item.snippet}".lower()
    matched_terms = sum(1 for term in core if term in body_l)
    if item.source_type == "research":
        # Academic results must match at least 2 core keywords (or >= 65% of query terms)
        return matched_terms >= min(len(core), max(2, int(len(core) * 0.65)))
    return matched_terms >= 1


_OFFLINE_KNOWLEDGE_CORPUS = [
    {
        "keywords": {"electric", "vehicle", "vehicles", "ev", "evs", "battery", "emissions", "environment", "car"},
        "results": [
            SearchResult(
                url="https://www.epa.gov/greenvehicles/electric-vehicle-myths",
                title="U.S. EPA – Electric Vehicle Myths & Lifecycle Emissions Analysis",
                domain="epa.gov",
                source_type="official",
                snippet=(
                    "Over their full lifetime—including battery manufacturing, electricity generation, and disposal—"
                    "battery electric vehicles typically generate significantly fewer greenhouse gas emissions than "
                    "comparable gasoline vehicles, even on coal-heavy electrical grids."
                ),
                published_date="2024",
            ),
            SearchResult(
                url="https://www.iea.org/reports/global-ev-outlook-2024",
                title="International Energy Agency (IEA) – Global EV Outlook 2024",
                domain="iea.org",
                source_type="official",
                snippet=(
                    "Battery electric vehicles reduce well-to-wheel and lifecycle CO2 emissions by roughly 50–70% "
                    "compared to internal combustion vehicles in regions with decarbonizing power grids, though "
                    "battery mineral extraction carries localized environmental impacts."
                ),
                published_date="2024",
            ),
            SearchResult(
                url="https://theicct.org/publication/a-global-comparison-of-the-life-cycle-greenhouse-gas-emissions-of-combustion-engine-and-electric-passenger-cars/",
                title="ICCT Peer-Reviewed Study – Global Life-Cycle GHG Emissions of Passenger Cars",
                domain="theicct.org",
                source_type="research",
                snippet=(
                    "Across Europe, the US, China, and India, battery electric vehicles registered in 2021 emit "
                    "19% to 69% fewer lifecycle greenhouse gases than gasoline cars. Manufacturing a BEV battery "
                    "creates a higher initial 'carbon debt' offset within 1–3 years of driving."
                ),
                published_date="2023",
            ),
            SearchResult(
                url="https://www.nature.com/articles/s41893-023-01158-w",
                title="Nature Sustainability – Critical Mineral Supply Chains & Battery Recycling",
                domain="nature.com",
                source_type="research",
                snippet=(
                    "Lithium, cobalt, and nickel mining presents water-use and ecological challenges, creating "
                    "trade-offs compared to oil extraction. Closed-loop battery recycling and LFP chemistries "
                    "substantially mitigate raw-material impacts."
                ),
                published_date="2023",
            ),
        ],
    },
    {
        "keywords": {"climate", "warming", "carbon", "co2", "fossil", "temperature", "greenhouse"},
        "results": [
            SearchResult(
                url="https://www.ipcc.ch/report/ar6/syr/",
                title="IPCC Sixth Assessment Report (AR6) – Synthesis Report",
                domain="ipcc.ch",
                source_type="official",
                snippet=(
                    "Human activities, principally through emissions of greenhouse gases from fossil fuels, have "
                    "unequivocally caused global warming of about 1.1°C above pre-industrial levels."
                ),
                published_date="2023",
            ),
            SearchResult(
                url="https://science.nasa.gov/climate-change/evidence/",
                title="NASA Climate Change – Scientific Evidence & Consensus",
                domain="science.nasa.gov",
                source_type="official",
                snippet=(
                    "Multiple independent instrumental records and satellite observations confirm rapid planetary "
                    "warming driven primarily by increased atmospheric carbon dioxide and methane."
                ),
                published_date="2024",
            ),
        ],
    },
]


class SearchClient:
    """Discovers accurate live web, encyclopedic, official, and scholarly sources."""

    def __init__(self, timeout: float = 8.0) -> None:
        self.settings = get_settings()
        self.timeout = timeout

    @property
    def provider(self) -> str:
        return self.settings.active_search_provider()

    def search(self, query: str, max_results: int = 8) -> List[SearchResult]:
        provider = self.provider
        results: List[SearchResult] = []

        # Step 1: Auto-spellcheck & resolve clean focused query via Wikipedia suggestion
        focused_query = build_focused_query(query)
        corrected_query, wiki_titles = self._resolve_wiki_query(focused_query)
        effective_query = corrected_query or focused_query

        if provider == "tavily":
            results.extend(self._search_tavily(effective_query, max_results=max_results))
        elif provider == "serper":
            results.extend(self._search_serper(effective_query, max_results=max_results))

        if len(results) < max_results:
            with ThreadPoolExecutor(max_workers=4) as pool:
                f_wiki = pool.submit(self._fetch_wikipedia_details, wiki_titles, effective_query)
                f_ddg = pool.submit(self._search_duckduckgo_lite, effective_query, 5)
                f_openalex = pool.submit(self._search_openalex, effective_query, 3)
                f_arxiv = pool.submit(self._search_arxiv, effective_query, 2)

                for future in (f_wiki, f_ddg, f_openalex, f_arxiv):
                    try:
                        results.extend(future.result())
                    except Exception:
                        pass

        if not results:
            results.extend(self._offline_fallback(effective_query))

        deduped = self._deduplicate(results)
        # Filter against corrected query terms so single-word unrelated papers are dropped
        relevance_target = corrected_query or query
        gated = [item for item in deduped if _passes_relevance_gate(relevance_target, item)]
        if not gated:
            gated = deduped

        for item in gated:
            item.query_match_score = _compute_match_score(
                relevance_target, item.title, item.snippet, item.source_type
            )

        gated.sort(key=lambda s: s.query_match_score, reverse=True)
        return gated[:max_results]

    def _resolve_wiki_query(self, query: str) -> Tuple[Optional[str], List[str]]:
        """Auto-correct typos via Wikipedia search suggestion and return top page titles."""
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": query,
                        "srlimit": 4,
                        "srinfo": "suggestion",
                        "format": "json",
                    },
                    headers=_WIKI_HEADERS,
                )
                resp.raise_for_status()
                qdata = resp.json().get("query") or {}

            hits = qdata.get("search") or []
            suggestion = (qdata.get("searchinfo") or {}).get("suggestion")
            if suggestion and (not hits or len(hits) < 2):
                with httpx.Client(timeout=self.timeout) as client:
                    resp2 = client.get(
                        "https://en.wikipedia.org/w/api.php",
                        params={
                            "action": "query",
                            "list": "search",
                            "srsearch": suggestion,
                            "srlimit": 4,
                            "format": "json",
                        },
                        headers=_WIKI_HEADERS,
                    )
                    resp2.raise_for_status()
                    hits2 = (resp2.json().get("query") or {}).get("search") or []
                    if hits2:
                        return suggestion, [h["title"] for h in hits2 if h.get("title")]

            return suggestion or query, [h["title"] for h in hits if h.get("title")]
        except Exception:
            return None, []

    def _fetch_wikipedia_details(self, titles: List[str], fallback_query: str) -> List[SearchResult]:
        """Fetch extracts, infobox facts (e.g. incumbent), and thumbnails for Wikipedia pages."""
        if not titles:
            return self._search_wikipedia(fallback_query, max_results=3)

        # Prioritize direct entity title over 'List of ...' index pages
        ordered_titles = sorted(titles, key=lambda t: (t.lower().startswith("list of "), len(t)))
        out: List[SearchResult] = []
        extra_person_title: Optional[str] = None

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "titles": "|".join(ordered_titles[:4]),
                        "prop": "extracts|pageimages|info|revisions",
                        "exintro": 1,
                        "explaintext": 1,
                        "exchars": 2400,
                        "pithumbsize": 640,
                        "inprop": "url",
                        "rvprop": "content",
                        "rvslots": "main",
                        "rvsection": 0,
                        "format": "json",
                    },
                    headers=_WIKI_HEADERS,
                )
                resp.raise_for_status()
                pages = (resp.json().get("query") or {}).get("pages") or {}

            for page in pages.values():
                title = page.get("title", "")
                extract = (page.get("extract") or "").strip()
                if not title or not extract:
                    continue

                infobox_facts: List[str] = []
                revs = page.get("revisions") or []
                if revs:
                    wikitext = ((revs[0].get("slots") or {}).get("main") or {}).get("*", "")
                    for field, label in _INFOBOX_KEYS:
                        m = re.search(rf"^\|\s*{field}\s*=\s*(.+)$", wikitext, flags=re.M | re.I)
                        if m:
                            cleaned_val = _clean_wikitext_value(m.group(1))
                            if cleaned_val and len(cleaned_val) > 1:
                                infobox_facts.append(f"{label} of {title}: {cleaned_val}.")
                                if field in {"incumbent", "officeholder", "leader_name"} and not extra_person_title:
                                    extra_person_title = cleaned_val.split(",")[0].strip()

                full_snippet = (
                    (" ".join(infobox_facts) + " " + extract) if infobox_facts else extract
                )
                url = page.get("fullurl") or f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
                thumb = (page.get("thumbnail") or {}).get("source")
                out.append(
                    SearchResult(
                        url=url,
                        title=f"Wikipedia – {title}",
                        domain="en.wikipedia.org",
                        source_type="encyclopedia",
                        snippet=full_snippet[:2400],
                        image_url=thumb,
                    )
                )

            # If infobox identified an incumbent/officeholder (e.g. Narendra Modi), fetch their summary & photo too!
            if extra_person_title and extra_person_title not in ordered_titles:
                out.extend(self._search_wikipedia_exact(extra_person_title))

            return out
        except Exception:
            return []

    def _search_wikipedia_exact(self, title: str) -> List[SearchResult]:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "titles": title,
                        "prop": "extracts|pageimages|info",
                        "exintro": 1,
                        "explaintext": 1,
                        "exchars": 1100,
                        "pithumbsize": 640,
                        "inprop": "url",
                        "redirects": 1,
                        "format": "json",
                    },
                    headers=_WIKI_HEADERS,
                )
                resp.raise_for_status()
                pages = (resp.json().get("query") or {}).get("pages") or {}
            out: List[SearchResult] = []
            for page in pages.values():
                if page.get("missing") is not None:
                    continue
                ptitle = page.get("title", "")
                extract = (page.get("extract") or "").strip()
                if not ptitle or not extract:
                    continue
                url = page.get("fullurl") or f"https://en.wikipedia.org/wiki/{ptitle.replace(' ', '_')}"
                thumb = (page.get("thumbnail") or {}).get("source")
                out.append(
                    SearchResult(
                        url=url,
                        title=f"Wikipedia – {ptitle}",
                        domain="en.wikipedia.org",
                        source_type="encyclopedia",
                        snippet=extract[:1100],
                        image_url=thumb,
                    )
                )
            return out
        except Exception:
            return []

    def _search_wikipedia(self, query: str, max_results: int = 3) -> List[SearchResult]:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "generator": "search",
                        "gsrsearch": query,
                        "gsrlimit": max_results,
                        "prop": "extracts|pageimages|info",
                        "exintro": 1,
                        "explaintext": 1,
                        "exchars": 1400,
                        "pithumbsize": 640,
                        "inprop": "url",
                        "format": "json",
                        "utf8": 1,
                    },
                    headers=_WIKI_HEADERS,
                )
                resp.raise_for_status()
                data = resp.json()
            pages = (data.get("query") or {}).get("pages") or {}
            ordered = sorted(pages.values(), key=lambda p: p.get("index", 999))
            out: List[SearchResult] = []
            for item in ordered:
                title = item.get("title", "")
                extract = (item.get("extract") or "").strip()
                if not title or not extract:
                    continue
                url = item.get("fullurl") or f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
                thumb = (item.get("thumbnail") or {}).get("source")
                out.append(
                    SearchResult(
                        url=url,
                        title=f"Wikipedia – {title}",
                        domain="en.wikipedia.org",
                        source_type="encyclopedia",
                        snippet=extract[:1400],
                        image_url=thumb,
                    )
                )
            return out
        except Exception:
            return []

    def _search_duckduckgo_lite(self, query: str, max_results: int = 5) -> List[SearchResult]:
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                resp = client.post(
                    "https://lite.duckduckgo.com/lite/",
                    data={"q": query},
                    headers=_WEB_HEADERS,
                )
                if resp.status_code != 200 or "result-link" not in resp.text:
                    return []
                body = resp.text

            links = re.findall(
                r"<a[^>]*href=[\"']([^\"']+)[\"'][^>]*class=[\"']result-link[\"'][^>]*>(.*?)</a>",
                body,
                flags=re.S | re.I,
            )
            snippets = re.findall(
                r"class=[\"']result-snippet[\"'][^>]*>(.*?)</td>",
                body,
                flags=re.S | re.I,
            )

            out: List[SearchResult] = []
            for idx, (raw_url, raw_title) in enumerate(links[:max_results]):
                clean_title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                clean_snip = (
                    html.unescape(re.sub(r"<[^>]+>", "", snippets[idx])).strip()
                    if idx < len(snippets)
                    else ""
                )
                clean_snip = re.sub(r"\s+", " ", clean_snip)
                snip_l = clean_snip.lower()
                if (
                    not raw_url.startswith("http")
                    or not clean_title
                    or not clean_snip
                    or "enjoy the videos and music you love" in snip_l
                    or "cookies help us deliver" in snip_l
                ):
                    continue
                out.append(
                    SearchResult(
                        url=raw_url,
                        title=clean_title,
                        domain=_extract_domain(raw_url),
                        source_type=classify_source_type(raw_url, clean_title),
                        snippet=clean_snip[:900],
                    )
                )
            return out
        except Exception:
            return []

    def _search_tavily(self, query: str, max_results: int) -> List[SearchResult]:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": self.settings.tavily_api_key,
                        "query": query,
                        "search_depth": "advanced",
                        "max_results": max_results,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
            out: List[SearchResult] = []
            for item in data.get("results", []):
                url = item.get("url", "")
                title = item.get("title", "Untitled Source")
                if not url:
                    continue
                out.append(
                    SearchResult(
                        url=url,
                        title=title,
                        domain=_extract_domain(url),
                        source_type=classify_source_type(url, title),
                        snippet=item.get("content", "")[:900],
                        published_date=item.get("published_date"),
                    )
                )
            return out
        except Exception:
            return []

    def _search_serper(self, query: str, max_results: int) -> List[SearchResult]:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": self.settings.serper_api_key},
                    json={"q": query, "num": max_results},
                )
                resp.raise_for_status()
                data = resp.json()
            out: List[SearchResult] = []
            for item in data.get("organic", []):
                url = item.get("link", "")
                title = item.get("title", "Untitled Source")
                if not url:
                    continue
                out.append(
                    SearchResult(
                        url=url,
                        title=title,
                        domain=_extract_domain(url),
                        source_type=classify_source_type(url, title),
                        snippet=item.get("snippet", "")[:900],
                        published_date=item.get("date"),
                    )
                )
            return out
        except Exception:
            return []

    def _search_openalex(self, query: str, max_results: int = 3) -> List[SearchResult]:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    "https://api.openalex.org/works",
                    params={"search": query, "per-page": max_results, "sort": "relevance_score:desc"},
                    headers=_WIKI_HEADERS,
                )
                resp.raise_for_status()
                data = resp.json()
            out: List[SearchResult] = []
            for work in data.get("results", []):
                title = work.get("title") or "Academic Research Work"
                doi = work.get("doi") or work.get("id") or ""
                if not doi:
                    continue
                pub_year = work.get("publication_year")
                abstract = self._reconstruct_openalex_abstract(work.get("abstract_inverted_index"))
                venue = (
                    (work.get("primary_location") or {}).get("source") or {}
                ).get("display_name") or "Peer-reviewed literature"
                snippet = (
                    abstract[:900]
                    if abstract
                    else f"Published in {venue} ({pub_year or 'n.d.'}). Cited by {work.get('cited_by_count', 0)} works."
                )
                out.append(
                    SearchResult(
                        url=doi,
                        title=title,
                        domain=_extract_domain(doi) or "openalex.org",
                        source_type="research",
                        snippet=snippet,
                        published_date=str(pub_year) if pub_year else None,
                    )
                )
            return out
        except Exception:
            return []

    def _search_arxiv(self, query: str, max_results: int = 2) -> List[SearchResult]:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(
                    "https://export.arxiv.org/api/query",
                    params={"search_query": f"all:{query}", "start": 0, "max_results": max_results},
                    headers=_WIKI_HEADERS,
                )
                resp.raise_for_status()
            root = ET.fromstring(resp.text)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            out: List[SearchResult] = []
            for entry in root.findall("atom:entry", ns):
                title = " ".join((entry.findtext("atom:title", "", ns) or "").split())
                summary = " ".join((entry.findtext("atom:summary", "", ns) or "").split())
                url = (entry.findtext("atom:id", "", ns) or "").strip()
                published = (entry.findtext("atom:published", "", ns) or "")[:10] or None
                if not title or not url:
                    continue
                out.append(
                    SearchResult(
                        url=url,
                        title=f"arXiv – {title}",
                        domain="arxiv.org",
                        source_type="research",
                        snippet=summary[:900],
                        published_date=published,
                    )
                )
            return out
        except Exception:
            return []

    @staticmethod
    def _reconstruct_openalex_abstract(inv_index: Optional[dict]) -> str:
        if not inv_index or not isinstance(inv_index, dict):
            return ""
        positions = {}
        for word, idxs in inv_index.items():
            for idx in idxs:
                positions[idx] = word
        if not positions:
            return ""
        return " ".join(positions[i] for i in sorted(positions.keys()))

    @staticmethod
    def _offline_fallback(query: str) -> List[SearchResult]:
        tokens = set(query.lower().replace("?", " ").split())
        best_score = 0
        best_results: List[SearchResult] = []
        for entry in _OFFLINE_KNOWLEDGE_CORPUS:
            overlap = len(tokens & entry["keywords"])
            if overlap > best_score:
                best_score = overlap
                best_results = list(entry["results"])
        return best_results

    @staticmethod
    def _deduplicate(items: List[SearchResult]) -> List[SearchResult]:
        seen = set()
        unique: List[SearchResult] = []
        for item in items:
            key = item.url.strip().lower()
            if key and key not in seen:
                seen.add(key)
                unique.append(item)
        return unique
