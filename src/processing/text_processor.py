#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Text Processor - Robust & HTML-aware
- One clear TextProcessor class (no duplicate clean_text).
- HTML/Markdown/URL stripping.
- Extra denylist for RSS/HTML boilerplate.
- Optional NLTK; graceful fallback when unavailable.
"""

from __future__ import annotations
import re, html, sys, os
from pathlib import Path
from typing import List, Set

# Project logger
sys.path.append(str(Path(__file__).parent.parent.parent))
from src.utils.logging import LoggerMixin

# ---------- Optional BeautifulSoup for better HTML stripping ----------
try:
    from bs4 import BeautifulSoup
    HAVE_BS4 = True
except Exception:
    HAVE_BS4 = False

# ---------- Optional NLTK (robust init) ----------
HAVE_NLTK = False
nltk_error = None
stopwords = None
word_tokenize = None
pos_tag = None

try:
    import nltk
    NLTK_DIR = Path.home() / "nltk_data"
    NLTK_DIR.mkdir(exist_ok=True)
    if str(NLTK_DIR) not in nltk.data.path:
        nltk.data.path.insert(0, str(NLTK_DIR))

    # try to find & download resources if missing
    def _ensure(resource, handle):
        try:
            nltk.data.find(handle)
        except LookupError:
            nltk.download(resource, download_dir=str(NLTK_DIR), quiet=True)

    _ensure("stopwords", "corpora/stopwords")
    _ensure("punkt", "tokenizers/punkt")
    # Tagger name can vary across NLTK versions
    try:
        _ensure("averaged_perceptron_tagger", "taggers/averaged_perceptron_tagger")
    except Exception:
        _ensure("averaged_perceptron_tagger_eng", "taggers/averaged_perceptron_tagger_eng")
    _ensure("words", "corpora/words")
    _ensure("maxent_ne_chunker", "chunkers/maxent_ne_chunker")

    from nltk.corpus import stopwords as _nltk_stop
    from nltk.tokenize import word_tokenize as _wt
    from nltk.tag import pos_tag as _pt

    # Sanity check
    _ = _nltk_stop.words("english")[:3]
    _ = _wt("ok test")
    _ = _pt(["ok", "test"])

    stopwords = _nltk_stop
    word_tokenize = _wt
    pos_tag = _pt
    HAVE_NLTK = True
except Exception as e:
    nltk_error = str(e)
    HAVE_NLTK = False

# ---------- Regexes / patterns ----------
RE_URL        = re.compile(r'https?://[^\s<>"{}|\\^`[\]]+|www\.[^\s<>"{}|\\^`[\]]+', re.I)
RE_EMAIL      = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')
RE_MENTION    = re.compile(r'@\w+')
RE_HASHTAG    = re.compile(r'#(\w+)')
RE_MD_LINK    = re.compile(r'\[([^\]]+)\]\(([^)]+)\)')      # keep label, drop url
RE_CODE       = re.compile(r'`[^`]+`|``[^`]+``|```[\s\S]*?```')
RE_BRACKETS   = re.compile(r'\{[^}]*\}|\[[^\]]*\]|\([^\)]*\)')
RE_TAGS       = re.compile(r"<[^>]+>")
RE_WS         = re.compile(r"\s+")
WORD_RE       = re.compile(r"[A-Za-z][A-Za-z0-9\-_\/]*", re.UNICODE)

# Extra denylist for RSS/HTML cruft & CTAs
STOP_EXTRA = {
    "href","link","links","amp","nbsp","src","utm","rss","feed","xml","html",
    "discussion","discuss","comment","comments","reply","replies",
    "read","more","click","share","follow","login","signup","newsletter","subscribe",
    # site boilerplate
    "producthunt","product","hunt","hackernews","ycombinator","hn",
    # forum boilerplate
    "thread","topic","posted","post",
}

def _valid_token(tok: str) -> bool:
    if not (2 <= len(tok) <= 30): return False
    if tok.isdigit(): return False
    if not re.search(r"[A-Za-z]", tok): return False
    return True

class TextProcessor(LoggerMixin):
    def __init__(self):
        # Stopwords
        if HAVE_NLTK:
            sw = set(stopwords.words("english"))
            self.logger.info(f"Using NLTK stopwords ({len(sw)})")
        else:
            self.logger.warning(f"NLTK not available ({nltk_error}); using fallback stopwords")
            sw = {
                # small but useful fallback
                'the','a','an','and','or','but','for','nor','so','to','of','in','on','at','by','with',
                'is','are','was','were','be','been','being','have','has','had','do','does','did',
                'this','that','these','those','it','its','as','from','if','then','than','into','over',
                'we','you','they','he','she','i','me','my','our','your','their','them','us'
            }
        self.stop_words: Set[str] = sw | STOP_EXTRA

    # --------- Cleaning ----------
    def clean_text(self, text: str) -> str:
        """HTML-aware cleaner; removes URLs, markdown, code, entities, social handles."""
        if not text or not isinstance(text, str):
            return ""

        # HTML -> text
        if HAVE_BS4:
            soup = BeautifulSoup(text, "html.parser")
            text = soup.get_text(" ")
        else:
            text = RE_TAGS.sub(" ", text)

        text = html.unescape(text)
        text = RE_MD_LINK.sub(r"\1", text)
        text = RE_CODE.sub(" ", text)
        text = RE_URL.sub(" ", text)
        text = RE_EMAIL.sub(" ", text)
        text = RE_MENTION.sub(" ", text)
        text = RE_HASHTAG.sub(r"\1", text)
        text = RE_BRACKETS.sub(" ", text)
        text = re.sub(r"[^\w\s\-\'\".,!?]", " ", text, flags=re.UNICODE)
        text = RE_WS.sub(" ", text).strip().lower()
        return text

    # --------- Tokenization ----------
    def tokenize(self, clean_text: str) -> List[str]:
        toks = WORD_RE.findall(clean_text)
        toks = [t for t in toks if _valid_token(t) and t not in self.stop_words]
        return toks

        # --------- N-grams & keyphrase candidates ----------
    def _ngrams(self, tokens: list[str], n: int) -> list[str]:
        grams = []
        for i in range(len(tokens) - n + 1):
            g = tokens[i:i+n]
            # drop grams that are all stopwords/denylist
            if all(t in self.stop_words for t in g):
                continue
            grams.append(" ".join(g))
        return grams

    def candidate_terms(
        self,
        tokens: list[str],
        min_ngram: int = 2,
        max_ngram: int = 3,
        fallback_to_unigrams: bool = True
    ) -> list[str]:
        """
        Prefer multi-word terms (bi/tri-grams); optionally fall back to strong unigrams.
        Returns a flat list of candidates (tri first, then bi, then uni).
        """
        tri = self._ngrams(tokens, 3) if max_ngram >= 3 and min_ngram <= 3 else []
        bi  = self._ngrams(tokens, 2) if max_ngram >= 2 and min_ngram <= 2 else []
        out = []
        if tri: out.extend(tri)
        if bi:  out.extend(bi)

        if not out and fallback_to_unigrams:
            # filter out denylist/stopwords for unigrams
            uni = [t for t in tokens if t not in self.stop_words]
            out.extend(uni)
        return out

    def _label_ok(self, label: str) -> bool:
        # keep at least one token not in stop/denylist
        return any(t not in self.stop_words for t in label.split())

    # --------- Keyphrase extraction (phrases first) ----------
    def extract_keyphrases(
        self,
        text: str,
        max_phrases: int = 15,
        min_ngram: int = 2,
        max_ngram: int = 3,
        min_freq: int = 1,
        prefer_longer: bool = True,
    ) -> list[str]:
        """
        Clean → tokenize → build n-grams → score by frequency (and length bias).
        """
        clean = self.clean_text(text)
        if not clean:
            return []

        tokens = self.tokenize(clean)
        if not tokens:
            return []

        cands = self.candidate_terms(tokens, min_ngram=min_ngram, max_ngram=max_ngram, fallback_to_unigrams=True)
        if not cands:
            return []

        # frequency
        freq: dict[str, int] = {}
        for c in cands:
            freq[c] = freq.get(c, 0) + 1

        # filter by min_freq
        items = [(term, count) for term, count in freq.items() if count >= min_freq and self._label_ok(term)]
        if not items:
            return []

        # score: frequency primary; optional bias for longer phrases
        if prefer_longer:
            scored = [(t, c, len(t)) for t, c in items]
            scored.sort(key=lambda x: (x[1], x[2]), reverse=True)
            ranked = [t for t, _, _ in scored]
        else:
            items.sort(key=lambda x: (x[1], len(x[0])), reverse=True)
            ranked = [t for t, _ in items]

        # de-duplicate while preserving order (e.g., if bi+tri overlap)
        seen = set()
        result = []
        for term in ranked:
            if term not in seen:
                seen.add(term)
                result.append(term)
            if len(result) >= max_phrases:
                break
        return result

    # --------- Keyword extraction (can prefer phrases) ----------
    def extract_keywords(
        self,
        text: str,
        min_length: int = 3,
        max_keywords: int = 20,
        prefer_phrases: bool = True,
        min_ngram: int = 2,
        max_ngram: int = 3
    ) -> list[str]:
        """
        Default: return phrases first (bigrams/trigrams), then fall back to strong unigrams.
        Set prefer_phrases=False to get unigram keywords (with POS bonus if NLTK available).
        """
        clean = self.clean_text(text)
        if not clean:
            return []

        if prefer_phrases:
            phrases = self.extract_keyphrases(
                clean,
                max_phrases=max_keywords,
                min_ngram=min_ngram,
                max_ngram=max_ngram,
                min_freq=1,
                prefer_longer=True,
            )
            if phrases:
                return phrases

        # --- unigram path (fallback or explicitly requested) ---
        words = [w for w in WORD_RE.findall(clean) if len(w) >= min_length and w.isalpha() and w not in self.stop_words]
        if not words:
            return []

        # frequency
        freq = {}
        for w in words:
            freq[w] = freq.get(w, 0) + 1

        # POS bonus if NLTK is available
        if HAVE_NLTK and word_tokenize and pos_tag:
            try:
                toks = word_tokenize(clean)
                tag_map = dict(pos_tag(toks))
                def bonus(w):
                    tag = tag_map.get(w, "")
                    return 1.3 if tag.startswith(("NN", "JJ", "VB")) else 1.0
                scored = [(w, c * bonus(w)) for w, c in freq.items()]
                scored.sort(key=lambda x: (x[1], len(x[0])), reverse=True)
                return [w for w, _ in scored[:max_keywords]]
            except Exception:
                pass

        ranked = sorted(freq.items(), key=lambda kv: (kv[1], len(kv[0])), reverse=True)
        return [w for w, _ in ranked[:max_keywords]]
    
    # --------- Named Entity Recognition (requires NLTK) ---------- ---------
    def extract_entities(self, text: str, use_raw: bool = True, max_entities: int = 15) -> list[str]:
        """
        Lightweight entity extractor (no NLTK required).
        - If use_raw=True, uses original text (keeps capitalization).
        - If use_raw=False, uses cleaned text (lowercased), less effective for names.
        """
        if not text:
            return []

        src = text if use_raw else self.clean_text(text)

        # Heuristic: sequences of Capitalized Words up to 4 tokens
        # e.g., "Polkadot Governance", "Agentic Workflows", "OpenAI DevDay"
        import re
        pattern = re.compile(r"\b([A-Z][A-Za-z0-9]+(?:\s+[A-Z][A-Za-z0-9]+){0,3})\b")

        candidates = pattern.findall(src)

        # Basic cleanup & dedupe while preserving order
        seen, out = set(), []
        for ent in candidates:
            ent = ent.strip()
            if 2 <= len(ent) <= 60 and ent not in seen:
                seen.add(ent)
                out.append(ent)
            if len(out) >= max_entities:
                break
        return out