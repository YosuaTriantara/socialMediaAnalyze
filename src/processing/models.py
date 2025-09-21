#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Data Models
Core data structures for processing and analysis
"""

import datetime as dt
from typing import List, Dict, Set, Any, Optional
from dataclasses import dataclass, field
import hashlib
import json

@dataclass
class ProcessedPost:
    """Processed post with extracted features and scores"""
    source: str
    title: str
    url: str
    content: str
    timestamp: str
    raw_meta: Dict[str, Any]
    engagement_score: float
    
    # Processed fields
    keywords: List[str] = field(default_factory=list)
    entities: List[str] = field(default_factory=list)
    clean_text: str = ""
    text_hash: str = ""
    recency_score: float = 0.0
    priority_score: float = 0.0
    
    def __post_init__(self):
        """Auto-generate derived fields if not provided"""
        if not self.clean_text:
            self.clean_text = f"{self.title} {self.content}".strip()
        
        if not self.text_hash:
            self.text_hash = self._generate_text_hash()
    
    def _generate_text_hash(self) -> str:
        """Generate unique hash for content deduplication"""
        content = self.clean_text.lower().strip()
        return hashlib.md5(content.encode('utf-8')).hexdigest()[:16]
    
    def to_db_format(self) -> Dict[str, Any]:
        """Convert to database format"""
        return {
            'source': self.source,
            'title': self.title[:500],
            'url': self.url,
            'content': self.content[:5000] if self.content else None,
            'ts': self.timestamp,
            'meta': {
                **self.raw_meta,
                'keywords': self.keywords,
                'entities': self.entities,
                'engagement_score': self.engagement_score,
                'recency_score': self.recency_score,
                'priority_score': self.priority_score,
                'text_hash': self.text_hash,
                'clean_text_length': len(self.clean_text)
            }
        }
    
    @classmethod
    def from_normalized_post(cls, normalized_post, 
                           keywords: List[str] = None,
                           entities: List[str] = None,
                           recency_score: float = 0.0):
        """Create ProcessedPost from NormalizedPost"""
        return cls(
            source=normalized_post.source,
            title=normalized_post.title,
            url=normalized_post.url,
            content=normalized_post.content,
            timestamp=normalized_post.timestamp,
            raw_meta=normalized_post.raw_meta,
            engagement_score=normalized_post.engagement_score,
            keywords=keywords or [],
            entities=entities or [],
            recency_score=recency_score
        )

@dataclass
class TrendingTopic:
    """Trending topic with associated posts"""
    name: str
    keywords: List[str]
    posts: List[ProcessedPost]
    score: float
    post_count: int
    sources: Set[str]
    created_at: str = field(default_factory=lambda: dt.datetime.now(dt.timezone.utc).isoformat())
    
    def __post_init__(self):
        """Validate and compute derived fields"""
        self.post_count = len(self.posts)
        self.sources = set(post.source for post in self.posts)
    
    def get_top_posts_per_source(self, limit_per_source: int = 5) -> List[ProcessedPost]:
        """Get top posts per source for this topic"""
        from collections import defaultdict
        
        posts_by_source = defaultdict(list)
        for post in self.posts:
            posts_by_source[post.source].append(post)
        
        top_posts = []
        for source, source_posts in posts_by_source.items():
            # Sort by priority score and take top N
            sorted_posts = sorted(
                source_posts, 
                key=lambda p: p.priority_score, 
                reverse=True
            )
            top_posts.extend(sorted_posts[:limit_per_source])
        
        return top_posts
    
    def get_source_distribution(self) -> Dict[str, int]:
        """Get count of posts by source"""
        from collections import Counter
        return dict(Counter(post.source for post in self.posts))
    
    def get_time_range(self) -> Dict[str, str]:
        """Get time range of posts in this topic"""
        timestamps = [dt.datetime.fromisoformat(post.timestamp.replace('Z', '+00:00')) 
                     for post in self.posts]
        
        return {
            'earliest': min(timestamps).isoformat(),
            'latest': max(timestamps).isoformat(),
            'span_hours': (max(timestamps) - min(timestamps)).total_seconds() / 3600
        }
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            'name': self.name,
            'keywords': self.keywords,
            'score': round(self.score, 3),
            'post_count': self.post_count,
            'sources': list(self.sources),
            'source_distribution': self.get_source_distribution(),
            'time_range': self.get_time_range(),
            'created_at': self.created_at,
            'sample_posts': [
                {
                    'title': post.title,
                    'url': post.url,
                    'source': post.source,
                    'engagement_score': post.engagement_score
                }
                for post in self.get_top_posts_per_source(2)  # 2 per source for summary
            ]
        }

@dataclass 
class AnalysisResult:
    """Result of trending analysis"""
    trending_topics: List[TrendingTopic]
    processed_posts_count: int
    analysis_timestamp: str = field(default_factory=lambda: dt.datetime.now(dt.timezone.utc).isoformat())
    
    # Analysis metadata
    config: Dict[str, Any] = field(default_factory=dict)
    processing_time_seconds: float = 0.0
    
    def get_summary(self) -> Dict[str, Any]:
        """Get analysis summary"""
        return {
            'analysis_timestamp': self.analysis_timestamp,
            'processing_time_seconds': round(self.processing_time_seconds, 2),
            'processed_posts_count': self.processed_posts_count,
            'trending_topics_count': len(self.trending_topics),
            'total_trending_posts': sum(topic.post_count for topic in self.trending_topics),
            'sources_with_trending': list(set().union(*[topic.sources for topic in self.trending_topics])),
            'config': self.config
        }
    
    def to_json(self, include_posts: bool = False) -> str:
        """Convert to JSON string"""
        data = {
            'summary': self.get_summary(),
            'trending_topics': [topic.to_dict() for topic in self.trending_topics]
        }
        
        if include_posts:
            data['all_posts'] = [
                {
                    'title': post.title,
                    'url': post.url,
                    'source': post.source,
                    'keywords': post.keywords,
                    'trending_topic': topic.name
                }
                for topic in self.trending_topics
                for post in topic.posts
            ]
        
        return json.dumps(data, indent=2, ensure_ascii=False)