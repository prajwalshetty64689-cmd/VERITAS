"""Local AI/ML & NLP Engine: SentenceTransformer Embeddings, DeBERTa NLI, Scikit-Learn ML & NLTK."""

from functools import lru_cache
import hashlib
import importlib.util
import math
import os
import re
import threading
from typing import Any, Dict, List, Optional, Tuple

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

_LOCK = threading.Lock()
_EMBEDDING_MODEL: Any = None
_EMBEDDING_MODEL_FAILED = False
_NLI_MODEL: Any = None
_NLI_MODEL_FAILED = False
_VADER_ANALYZER: Any = None
_NLTK_STOPWORDS: Optional[set] = None

EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
NLI_MODEL_NAME = "cross-encoder/nli-deberta-v3-xsmall"


def _normalize_vec(vec: List[float]) -> List[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]


def fallback_hashed_embedding(text: str, dim: int = 384) -> List[float]:
    """Deterministic n-gram hashing fallback if neural weights are disabled or unavailable."""
    vec = [0.0] * dim
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    tokens = [t for t in cleaned.split() if len(t) > 1]
    if not tokens:
        return vec

    features: List[str] = list(tokens)
    features.extend(f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1))
    for token in tokens:
        if len(token) >= 4:
            features.extend(token[i : i + 3] for i in range(len(token) - 2))

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[bucket] += sign

    return _normalize_vec(vec)


def _get_embedding_model():
    global _EMBEDDING_MODEL, _EMBEDDING_MODEL_FAILED
    if os.getenv("VERITAS_DISABLE_NEURAL_MODELS") == "1" or _EMBEDDING_MODEL_FAILED:
        return None
    if _EMBEDDING_MODEL is not None:
        return _EMBEDDING_MODEL

    with _LOCK:
        if _EMBEDDING_MODEL is not None:
            return _EMBEDDING_MODEL
        if _EMBEDDING_MODEL_FAILED:
            return None
        try:
            from sentence_transformers import SentenceTransformer

            try:
                _EMBEDDING_MODEL = SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
            except Exception:
                _EMBEDDING_MODEL = SentenceTransformer(EMBEDDING_MODEL_NAME)
            return _EMBEDDING_MODEL
        except Exception:
            _EMBEDDING_MODEL_FAILED = True
            return None


def _get_nli_model():
    global _NLI_MODEL, _NLI_MODEL_FAILED
    if os.getenv("VERITAS_DISABLE_NEURAL_MODELS") == "1" or _NLI_MODEL_FAILED:
        return None
    if _NLI_MODEL is not None:
        return _NLI_MODEL

    with _LOCK:
        if _NLI_MODEL is not None:
            return _NLI_MODEL
        if _NLI_MODEL_FAILED:
            return None
        try:
            from sentence_transformers import CrossEncoder

            try:
                _NLI_MODEL = CrossEncoder(NLI_MODEL_NAME, local_files_only=True)
            except Exception:
                _NLI_MODEL = CrossEncoder(NLI_MODEL_NAME)
            return _NLI_MODEL
        except Exception:
            _NLI_MODEL_FAILED = True
            return None


def neural_embed_batch(texts: List[str], dim: int = 384) -> List[List[float]]:
    """Batch-encode texts using SentenceTransformer all-MiniLM-L6-v2 (384-d)."""
    if not texts:
        return []
    model = _get_embedding_model()
    if model is not None and dim == 384:
        try:
            clean_texts = [t[:2000] if t and t.strip() else " " for t in texts]
            arr = model.encode(clean_texts, normalize_embeddings=True, show_progress_bar=False)
            return [[float(x) for x in row] for row in arr]
        except Exception:
            pass
    return [fallback_hashed_embedding(t, dim=dim) for t in texts]


def neural_embed(text: str, dim: int = 384) -> List[float]:
    """Encode a single text using SentenceTransformer all-MiniLM-L6-v2 (384-d)."""
    if not (text or "").strip():
        return [0.0] * dim
    res = neural_embed_batch([text], dim=dim)
    return res[0] if res else fallback_hashed_embedding(text, dim=dim)


def _softmax(logits: List[float]) -> List[float]:
    m = max(logits)
    exps = [math.exp(x - m) for x in logits]
    total = sum(exps) or 1.0
    return [e / total for e in exps]


def predict_nli(premise: str, hypothesis: str) -> Dict[str, Any]:
    """Run Neural Natural Language Inference (contradiction / entailment / neutral)."""
    model = _get_nli_model()
    if model is None or not premise.strip() or not hypothesis.strip():
        return {
            "contradiction": 0.0,
            "entailment": 0.0,
            "neutral": 1.0,
            "label": "neutral",
            "model": "heuristic-fallback",
        }

    try:
        raw_scores = model.predict([(premise[:900], hypothesis[:500])], show_progress_bar=False)
        probs = _softmax([float(x) for x in raw_scores[0]])
        # cross-encoder/nli-deberta-v3-xsmall id2label: {0: contradiction, 1: entailment, 2: neutral}
        id2label = getattr(getattr(model, "model", None), "config", None)
        label_map = getattr(id2label, "id2label", {0: "contradiction", 1: "entailment", 2: "neutral"})
        scored = {str(label_map[i]).lower(): round(probs[i], 4) for i in range(len(probs))}

        contra = scored.get("contradiction", 0.0)
        entail = scored.get("entailment", 0.0)
        neut = scored.get("neutral", 0.0)
        best_label = max(("contradiction", contra), ("entailment", entail), ("neutral", neut), key=lambda x: x[1])[0]

        return {
            "contradiction": contra,
            "entailment": entail,
            "neutral": neut,
            "label": best_label,
            "model": NLI_MODEL_NAME,
        }
    except Exception:
        return {
            "contradiction": 0.0,
            "entailment": 0.0,
            "neutral": 1.0,
            "label": "neutral",
            "model": "heuristic-fallback",
        }


# Supervised Scikit-Learn Intent Classifier (TF-IDF bigrams + LogisticRegression)
_INTENT_TRAINING_SAMPLES: List[Tuple[str, str]] = [
    ("compare electric cars vs gasoline cars", "comparative_analysis"),
    ("what is the difference between vector matrix and data frame", "comparative_analysis"),
    ("python vs javascript which is better for backend", "comparative_analysis"),
    ("traditional business intelligence compared to big data", "comparative_analysis"),
    ("linear regression versus logistic regression differences", "comparative_analysis"),
    ("is electric vehicle technology better for the environment", "fact_verification"),
    ("fact check whether vaccines cause autism", "fact_verification"),
    ("verify if coffee improves memory or is a myth", "fact_verification"),
    ("is it true that humans only use 10 percent of their brain", "fact_verification"),
    ("true or false global temperatures have risen since 1900", "fact_verification"),
    ("peer reviewed research study on crispr gene editing mechanism", "scientific_research"),
    ("how does quantum error correction surface code algorithm work", "scientific_research"),
    ("neural network transformer attention mechanism academic paper", "scientific_research"),
    ("clinical trial methodology and statistical p-value significance", "scientific_research"),
    ("write a python script to parse json and save csv", "generative_task"),
    ("generate a react component with tailwind modal animation", "generative_task"),
    ("debug and fix this sql query syntax error", "generative_task"),
    ("draft a professional email asking for project feedback", "generative_task"),
    ("write a short story or poem about ocean waves", "generative_task"),
    ("who is the prime minister of india", "factual_synthesis"),
    ("explain the 5 vs of big data and analytics lifecycle", "factual_synthesis"),
    ("what is data preparation in analytics", "factual_synthesis"),
    ("when was python programming language released and by whom", "factual_synthesis"),
    ("summarize the capital and economy of japan", "factual_synthesis"),
]


@lru_cache(maxsize=1)
def _get_sklearn_intent_pipeline():
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import Pipeline

        texts = [t for t, _ in _INTENT_TRAINING_SAMPLES]
        labels = [lbl for _, lbl in _INTENT_TRAINING_SAMPLES]
        pipe = Pipeline(
            [
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), lowercase=True, sublinear_tf=True)),
                ("clf", LogisticRegression(C=3.0, max_iter=500, random_state=42)),
            ]
        )
        pipe.fit(texts, labels)
        return pipe
    except Exception:
        return None


def classify_query_intent_ml(query: str, has_image: bool = False) -> Dict[str, Any]:
    """Classify query intent using trained Scikit-Learn TF-IDF + LogisticRegression classifier."""
    q = (query or "").strip()
    if has_image and len(q.split()) <= 6:
        return {"intent": "visual_analysis", "confidence": 0.99, "model": "visual-guard+sklearn"}

    pipe = _get_sklearn_intent_pipeline()
    if pipe is not None and q:
        try:
            probs = pipe.predict_proba([q])[0]
            classes = list(pipe.classes_)
            best_idx = max(range(len(probs)), key=lambda i: probs[i])
            return {
                "intent": str(classes[best_idx]),
                "confidence": round(float(probs[best_idx]), 3),
                "model": "sklearn-tfidf-logreg",
            }
        except Exception:
            pass

    lower = q.lower()
    if any(k in lower for k in ("vs", "versus", "compare", "difference between")):
        return {"intent": "comparative_analysis", "confidence": 0.75, "model": "rule-fallback"}
    if any(k in lower for k in ("verify", "fact check", "true or false", "myth")):
        return {"intent": "fact_verification", "confidence": 0.75, "model": "rule-fallback"}
    return {"intent": "factual_synthesis", "confidence": 0.65, "model": "rule-fallback"}


def _get_vader():
    global _VADER_ANALYZER
    if _VADER_ANALYZER is not None:
        return _VADER_ANALYZER
    try:
        from nltk.sentiment import SentimentIntensityAnalyzer

        try:
            _VADER_ANALYZER = SentimentIntensityAnalyzer()
        except LookupError:
            import nltk

            nltk.download("vader_lexicon", quiet=True)
            _VADER_ANALYZER = SentimentIntensityAnalyzer()
        return _VADER_ANALYZER
    except Exception:
        return None


def _get_stopwords() -> set:
    global _NLTK_STOPWORDS
    if _NLTK_STOPWORDS is not None:
        return _NLTK_STOPWORDS
    try:
        from nltk.corpus import stopwords

        _NLTK_STOPWORDS = set(stopwords.words("english"))
    except Exception:
        _NLTK_STOPWORDS = {"the", "is", "are", "and", "or", "in", "on", "of", "to", "for", "with", "that", "this"}
    return _NLTK_STOPWORDS


def analyze_nlp_signals(text: str) -> Dict[str, Any]:
    """Extract NLTK VADER sentiment polarity and top content terms from text."""
    cleaned = (text or "").strip()
    compound = 0.0
    sentiment_label = "neutral"

    vader = _get_vader()
    if vader is not None and cleaned:
        try:
            scores = vader.polarity_scores(cleaned[:1200])
            compound = round(float(scores.get("compound", 0.0)), 3)
            if compound >= 0.2:
                sentiment_label = "positive"
            elif compound <= -0.2:
                sentiment_label = "critical"
            else:
                sentiment_label = "neutral/objective"
        except Exception:
            pass

    sw = _get_stopwords()
    words = [w for w in re.findall(r"[a-zA-Z]{3,}", cleaned.lower()) if w not in sw]
    freq: Dict[str, int] = {}
    for w in words:
        freq[w] = freq.get(w, 0) + 1
    top_terms = [k for k, _ in sorted(freq.items(), key=lambda x: x[1], reverse=True)[:5]]

    return {
        "sentiment_compound": compound,
        "sentiment_label": sentiment_label,
        "top_terms": top_terms,
    }


def get_ml_nlp_status() -> Dict[str, Any]:
    """Report active local AI/ML and NLP libraries & models non-blockingly for /api/health telemetry."""
    libs = []
    available = {}
    for pkg, display in (
        ("torch", "PyTorch"),
        ("sentence_transformers", "SentenceTransformers"),
        ("transformers", "HuggingFace Transformers"),
        ("sklearn", "Scikit-Learn"),
        ("nltk", "NLTK"),
    ):
        found = importlib.util.find_spec(pkg) is not None
        available[pkg] = found
        if found:
            libs.append(display)

    return {
        "embedding_model": f"{EMBEDDING_MODEL_NAME} (384-dim)",
        "nli_model": NLI_MODEL_NAME,
        "ml_classifier": "scikit-learn TfidfVectorizer + LogisticRegression" if available.get("sklearn") else "rule-fallback",
        "classical_nlp": "NLTK VADER + BM25 Okapi + LexRank + MMR" if available.get("nltk") else "BM25 Okapi + LexRank + MMR",
        "ocr_engine": "Windows.Media.Ocr" if os.name == "nt" else "none",
        "active_libraries": libs,
    }


def warmup_ml_models_async() -> None:
    """Warm up local SentenceTransformer, DeBERTa NLI, and Scikit-Learn models in a background thread."""
    def _runner():
        _get_sklearn_intent_pipeline()
        _get_vader()
        _get_embedding_model()
        _get_nli_model()

    timer = threading.Timer(1.5, _runner)
    timer.daemon = True
    timer.name = "veritas-ml-warmup"
    timer.start()
