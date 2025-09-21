#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Trending Analyzer
Analyzes processed posts to identify trending topics
"""

import time
from typing import List, Dict, Tuple, Set
from collections import Counter, defaultdict
import sys
from pathlib import Path
import re
from collections import Counter, defaultdict
from typing import List, Dict, Tuple, Set

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.processing.models import ProcessedPost, TrendingTopic, AnalysisResult
from src.utils.logging import LoggerMixin

TOPIC_TERM_DENYLIST = {
    "discussion", "news", "update", "thread", "show", "ask",
    "weekly", "monthly", "release", "link", "article", "post"
}

class TrendingAnalyzer(LoggerMixin):
    """Analyzes posts to identify trending topics"""
    
    def __init__(self, 
                 min_posts_per_topic: int = 3,
                 max_topics: int = 10,
                 keyword_min_frequency: int = 2):
        self.min_posts_per_topic = min_posts_per_topic
        self.max_topics = max_topics
        self.keyword_min_frequency = keyword_min_frequency
    
    def calculate_trending_score(self, posts: List[ProcessedPost], keywords: List[str]) -> float:
        """Calculate trending score for a group of posts"""
        if not posts:
            return 0.0
        
        # Base metrics
        post_count = len(posts)
        avg_recency = sum(post.recency_score for post in posts) / post_count
        total_engagement = sum(post.engagement_score for post in posts)
        avg_engagement = total_engagement / post_count
        
        # Source diversity (more sources = more trending)
        unique_sources = len(set(post.source for post in posts))
        diversity_multiplier = min(unique_sources * 0.2, 1.0) + 0.5  # 0.5 to 1.5 range
        
        # Keyword relevance (more specific keywords = higher score)
        keyword_specificity = sum(1 / max(len(kw), 3) for kw in keywords) / len(keywords) if keywords else 0
        
        # Time clustering bonus (posts close in time = more trending)
        time_clustering = self._calculate_time_clustering_score(posts)
        
        # Combine scores with weights
        frequency_score = post_count * 2.0
        recency_score = avg_recency * 50.0
        engagement_score = min(avg_engagement, 100) * 0.5  # Cap to prevent outliers
        diversity_score = diversity_multiplier * 10.0
        clustering_score = time_clustering * 5.0
        
        total_score = (
            frequency_score * 0.3 +
            recency_score * 0.25 + 
            engagement_score * 0.2 +
            diversity_score * 0.15 +
            clustering_score * 0.1
        )
        
        return round(total_score, 3)
    
    def _calculate_time_clustering_score(self, posts: List[ProcessedPost]) -> float:
        """Calculate how clustered posts are in time (higher = more clustered)"""
        if len(posts) < 2:
            return 1.0
        
        try:
            import datetime as dt
            timestamps = []
            
            for post in posts:
                try:
                    ts = dt.datetime.fromisoformat(post.timestamp.replace('Z', '+00:00'))
                    timestamps.append(ts)
                except:
                    continue
            
            if len(timestamps) < 2:
                return 0.5
            
            timestamps.sort()
            time_span = (timestamps[-1] - timestamps[0]).total_seconds() / 3600  # hours
            
            # More clustered (shorter time span) = higher score
            if time_span <= 1:
                return 1.0
            elif time_span <= 6:
                return 0.8
            elif time_span <= 24:
                return 0.6
            else:
                return 0.3
                
        except Exception:
            return 0.5
    
    def group_posts_by_keywords(
        self,
        posts: List[ProcessedPost]
    ) -> Tuple[Dict[Tuple[str, ...], List[ProcessedPost]], Counter]:
        """
        Group posts by term/phrase co-occurrence using document frequency (DF).
        Returns:
        - groups: { signature(tuple[str]): [ProcessedPost, ...], ... }
        - doc_freq: Counter(term -> number of posts containing term)
        """
        if not posts:
            return {}, Counter()

        import re, math
        self.logger.info(f"Grouping {len(posts)} posts by keywords")

        # Allow phrases with spaces and common separators
        TERM_RE = re.compile(r"^[a-z0-9][a-z0-9\-_\/ ]{1,58}[a-z0-9]$", re.I)

        def is_good_term(term: str) -> bool:
            if not term:
                return False
            t = term.strip()
            if not (3 <= len(t) <= 60):
                return False
            return TERM_RE.match(t) is not None

        # Collect per-post unique terms (phrases first; entities included)
        post_terms_map: Dict[int, Set[str]] = {}
        any_terms = False

        for i, post in enumerate(posts):
            terms = set(kw.strip() for kw in (post.keywords + post.entities) if is_good_term(kw))
            if terms:
                any_terms = True
            post_terms_map[i] = terms

        # Fallback to unigrams from clean_text if phrases are empty
        if not any_terms:
            self.logger.warning("No valid phrases found; attempting unigram fallback")
            for i, post in enumerate(posts):
                toks = [(t.strip()) for t in (post.clean_text or "").split() if is_good_term(t)]
                post_terms_map[i] = set(toks)

        # Document frequency: count each term once per post
        doc_freq: Counter = Counter()
        for terms in post_terms_map.values():
            for t in terms:
                doc_freq[t] += 1
                
        # ... after doc_freq is built
        def allow_term(t: str) -> bool:
            tl = t.lower().strip()
            if tl in TOPIC_TERM_DENYLIST:
                return False
            # Prefer phrases or substantive single tokens
            return (" " in tl) or (len(tl) >= 6)

        # Adaptive minimum DF: max(config min, 2% of posts, floor at 2)
        min_doc_freq = max(self.keyword_min_frequency, max(2, math.ceil(len(posts) * 0.02)))
        
        frequent_terms = {t for t, df in doc_freq.items() if df >= min_doc_freq and allow_term(t)}
        if not frequent_terms:
            # fallback with lower threshold but still apply allow_term
            frequent_terms = {t for t, df in doc_freq.items() if df >= 1 and allow_term(t)}
            
        if not frequent_terms:
            self.logger.warning("Still no frequent terms; aborting grouping")
            return {}, doc_freq

        self.logger.info(
            f"Frequent terms: {len(frequent_terms)} (min_doc_freq={min_doc_freq}) "
            f"sample={list(sorted(frequent_terms))[:10]}"
        )

        # Build groups by top-k frequent terms per post (signature)
        def top_signature(terms: Set[str], k: int = 3) -> Tuple[str, ...]:
            ranked = sorted(
                (t for t in terms if t in frequent_terms),
                key=lambda x: (doc_freq[x], len(x)),  # prefer higher DF, then longer phrase
                reverse=True
            )
            return tuple(sorted(ranked[:k]))  # sorted for stable keys

        keyword_groups: Dict[Tuple[str, ...], List[ProcessedPost]] = defaultdict(list)
        for i, post in enumerate(posts):
            sig = top_signature(post_terms_map[i])
            if sig:
                keyword_groups[sig].append(post)

        # Enforce minimum posts per topic; soften once if nothing forms
        groups = {sig: lst for sig, lst in keyword_groups.items() if len(lst) >= self.min_posts_per_topic}
        if not groups and self.min_posts_per_topic > 2:
            softened = max(2, self.min_posts_per_topic - 1)
            self.logger.warning(f"No groups at min_posts={self.min_posts_per_topic}; retrying with {softened}")
            groups = {sig: lst for sig, lst in keyword_groups.items() if len(lst) >= softened}

        self.logger.info(f"Created {len(groups)} keyword groups meeting threshold")
        return groups, doc_freq


    def analyze_trending_topics(self, posts: List[ProcessedPost]) -> AnalysisResult:
        """Main method to analyze trending topics (with DF-based topic naming)."""
        start_time = time.time()

        if len(posts) < self.min_posts_per_topic:
            self.logger.warning(f"Not enough posts ({len(posts)}) for trending analysis")
            return AnalysisResult(
                trending_topics=[],
                processed_posts_count=len(posts),
                processing_time_seconds=time.time() - start_time,
                config={
                    'min_posts_per_topic': self.min_posts_per_topic,
                    'max_topics': self.max_topics,
                    'keyword_min_frequency': self.keyword_min_frequency
                }
            )

        self.logger.info(f"Analyzing {len(posts)} posts for trending topics")

        # Group posts and get document frequency map
        keyword_groups, doc_freq = self.group_posts_by_keywords(posts)

        if not keyword_groups:
            self.logger.warning("No keyword groups found")
            return AnalysisResult(
                trending_topics=[],
                processed_posts_count=len(posts),
                processing_time_seconds=time.time() - start_time,
                config={
                    'min_posts_per_topic': self.min_posts_per_topic,
                    'max_topics': self.max_topics,
                    'keyword_min_frequency': self.keyword_min_frequency
                }
            )

        trending_topics = []

        for keywords_tuple, topic_posts in keyword_groups.items():
            # Pick a single, clean label: highest DF, then longer phrase wins
            def df_score(term: str) -> tuple[int, int, int]:
                # prefer in this order: not denylisted, has space (phrase), higher DF, longer
                tl = term.lower()
                return (
                    1 if tl not in TOPIC_TERM_DENYLIST else 0,
                    1 if " " in tl else 0,
                    doc_freq.get(term, 0),
                    len(term),
                )

            # sorted by df_score descending; take the first acceptable
            sorted_terms = sorted(list(keywords_tuple), key=df_score, reverse=True)
            best_label = next((t for t in sorted_terms if t.lower() not in TOPIC_TERM_DENYLIST), None)
            topic_name = best_label or " + ".join(keywords_tuple)


            score = self.calculate_trending_score(topic_posts, list(keywords_tuple))
            sources = set(p.source for p in topic_posts)

            trending_topic = TrendingTopic(
                name=topic_name,                 # <-- DF-based label
                keywords=list(keywords_tuple),   # keep full signature as supporting tags
                posts=topic_posts,
                score=score,
                post_count=len(topic_posts),
                sources=sources
            )
            trending_topics.append(trending_topic)

        # Sort by score and take top-N
        trending_topics.sort(key=lambda x: x.score, reverse=True)
        final_topics = trending_topics[:self.max_topics]

        processing_time = time.time() - start_time
        self.logger.info(f"Found {len(final_topics)} trending topics in {processing_time:.2f}s")

        for i, topic in enumerate(final_topics, 1):
            sources_str = ', '.join(sorted(topic.sources))
            self.logger.info(
                f"  {i}. '{topic.name}' - Score: {topic.score}, "
                f"Posts: {topic.post_count}, Sources: {sources_str}"
            )

        return AnalysisResult(
            trending_topics=final_topics,
            processed_posts_count=len(posts),
            processing_time_seconds=processing_time,
            config={
                'min_posts_per_topic': self.min_posts_per_topic,
                'max_topics': self.max_topics,
                'keyword_min_frequency': self.keyword_min_frequency
            }
        )
        
    def analyze_trending_per_source(
        self,
        posts: List[ProcessedPost],
        top_k_per_source: int = 3
    ) -> dict[str, list[TrendingTopic]]:
        """
        Hitung trending per sumber (ProductHunt sendiri, Polkadot sendiri, dst).
        Return: { source_name: [TrendingTopic, ...] }
        Hanya ambil top_k_per_source topic per sumber.
        """
        sources = sorted({p.source for p in posts})
        self.logger.info(f"Per-source mode: analyzing {len(sources)} sources separately")

        per_source: dict[str, list[TrendingTopic]] = {}

        for src in sources:
            src_posts = [p for p in posts if p.source == src]
            # pakai analyzer global untuk subset source ini
            result = self.analyze_trending_topics(src_posts)
            topics = result.trending_topics[:top_k_per_source]

            # opsional: prefix biar jelas ketika dilihat di log/UI
            for t in topics:
                t.name = f"{src}: {t.name}"

            per_source[src] = topics
            self.logger.info(
                f"[per-source] {src}: kept {len(topics)} topics "
                f"(from {len(result.trending_topics)} candidates)"
            )

        return per_source