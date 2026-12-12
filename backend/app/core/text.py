"""Small multilingual (English + Hindi) text helpers for keyword matching.

Purpose: Phase 5 answers questions from the owner's FAQs, services and profile with
simple keyword overlap. Phase 6 adds vector search over uploaded documents; this stays
as a cheap, predictable first pass.

Why not `re.findall(r"\\w+")`: Devanagari vowel signs and the virama are "marks", not
letters, so `\\w` would cut Hindi words into pieces. We tokenize by Unicode category instead.
"""
import unicodedata

# Words that carry no meaning for matching. Kept short on purpose.
STOPWORDS = frozenset(
    {
        # English
        "a", "an", "the", "is", "are", "was", "were", "be", "do", "does", "did", "you", "your",
        "we", "our", "i", "me", "my", "it", "of", "to", "in", "on", "at", "for", "and", "or",
        "with", "what", "which", "who", "how", "when", "where", "can", "could", "would", "will",
        "please", "tell", "about", "have", "has", "there", "this", "that", "any", "much", "many",
        "hi", "hello", "want", "need", "like", "know",
        # Hindi
        "है", "हैं", "का", "की", "के", "में", "क्या", "कि", "और", "से", "को", "पर", "आप",
        "मैं", "मुझे", "हम", "यह", "वह", "तो", "भी", "कृपया", "बताइए", "बताएं", "कहाँ", "कब",
        "कैसे", "था", "थी", "हो", "ही", "एक",
    }
)

# A passage must match at least this share of the question's keywords to count.
MIN_RELEVANCE = 0.34


def tokenize(text: str) -> list[str]:
    """Lower-case words made of letters, marks and digits (works for Devanagari)."""
    tokens: list[str] = []
    current: list[str] = []
    for ch in unicodedata.normalize("NFC", (text or "").lower()):
        if unicodedata.category(ch)[0] in ("L", "M", "N"):
            current.append(ch)
        elif current:
            tokens.append("".join(current))
            current = []
    if current:
        tokens.append("".join(current))
    return tokens


def _stem(token: str) -> str:
    """Strip a plural 's' from English words so 'timings' matches 'timing'."""
    if token.isascii() and len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def keywords(text: str) -> set[str]:
    return {
        _stem(t)
        for t in tokenize(text)
        if t not in STOPWORDS and (len(t) > 1 or t.isdigit())
    }


def relevance(query_keywords: set[str], text: str) -> float:
    """Share of the query's keywords that appear in the text (0.0 to 1.0)."""
    if not query_keywords:
        return 0.0
    return len(query_keywords & keywords(text)) / len(query_keywords)
