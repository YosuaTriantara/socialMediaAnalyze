#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fixed Base Collector Class - Proper Engagement Scoring
Abstract base for all data collectors with enhanced scoring
"""

import time
import datetime as dt
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.utils.logging import LoggerMixin
# Import the enhanced filter instead of the basic one
from src.collectors.content_filter import EnhancedContentFilterMixin
from config.settings import CollectorConfig, FilterConfig

@dataclass
class RawPost:
    """Raw post data structure"""
    title: str
    url: str
    content: str = ""
    timestamp: Optional[str] = None
    meta: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.meta is None:
            self.meta = {}
        if self.timestamp is None:
            self.timestamp = dt.datetime.now(dt.timezone.utc).isoformat()

@dataclass
class NormalizedPost:
    """Normalized post structure with proper scoring"""
    source: str
    title: str
    url: str
    content: str
    timestamp: str
    raw_meta: Dict[str, Any]
    engagement_score: float = 0.0
    relevance_score: float = 0.0
    priority_score: float = 0.0

class BaseCollector(EnhancedContentFilterMixin, LoggerMixin, ABC):
    """Base class for all collectors with enhanced filtering and scoring"""

    def __init__(self, source_name: str, config: CollectorConfig, filter_config: FilterConfig):
        # Cooperative init through EnhancedContentFilterMixin -> LoggerMixin -> ABC
        super().__init__(filter_config=filter_config)

        self.source_name = source_name
        self.config = config
        self.enabled = config.enabled

        if self.filter_config.enabled:
            self.logger.info(f"{source_name}: Enhanced content filtering enabled ({self.filter_config.mode} mode)")
        
    @abstractmethod
    def fetch_raw_data(self) -> List[RawPost]:
        """Fetch raw data from source - must be implemented by subclasses"""
        pass
    
    def _calculate_engagement_score(self, meta: Dict[str, Any]) -> float:
        """Enhanced engagement score calculation"""
        if not isinstance(meta, dict):
            return 0.0
            
        score = 0.0
        
        # Debug: Log what metadata we're working with
        self.logger.debug(f"Calculating engagement for meta: {list(meta.keys())}")
        
        # Hacker News metrics (most reliable)
        if 'score' in meta and 'descendants' in meta:
            hn_score = meta.get('score', 0) or 0
            hn_comments = meta.get('descendants', 0) or 0
            score += hn_score * 1.5  # HN score is quite meaningful
            score += hn_comments * 2.0  # Comments are valuable
            self.logger.debug(f"HN engagement: score={hn_score}, comments={hn_comments}, calculated={score}")
        
        # Reddit metrics
        elif 'score' in meta and 'num_comments' in meta:
            reddit_score = meta.get('score', 0) or 0
            reddit_comments = meta.get('num_comments', 0) or 0
            upvote_ratio = meta.get('upvote_ratio', 0.5) or 0.5
            
            score += reddit_score * 1.0
            score += reddit_comments * 2.0
            score += (upvote_ratio - 0.5) * 20  # Bonus/penalty for ratio
            self.logger.debug(f"Reddit engagement: score={reddit_score}, comments={reddit_comments}, ratio={upvote_ratio}")
        
        # ProductHunt and RSS feeds (often have limited metrics)
        elif any(key in meta for key in ['published', 'guid', 'summary_detail']):
            # For RSS feeds, we need to infer engagement from content features
            title_length = len(meta.get('title', ''))
            has_tags = len(meta.get('tags', []))
            has_author = bool(meta.get('author', ''))
            
            # Base score for RSS items
            score += 5.0  # Base engagement for being published
            score += min(title_length / 20, 3.0)  # Longer titles might be more detailed
            score += has_tags * 2.0  # Tags indicate categorization effort
            score += has_author * 1.0  # Author info is good
            
            self.logger.debug(f"RSS engagement: title_len={title_length}, tags={has_tags}, author={has_author}, score={score}")
        
        # Twitter/X metrics
        elif 'public_metrics' in meta:
            pm = meta['public_metrics']
            score += pm.get('like_count', 0) * 0.5
            score += pm.get('retweet_count', 0) * 2.0
            score += pm.get('reply_count', 0) * 3.0
            score += pm.get('quote_count', 0) * 1.5
        
        # Polkadot forum metrics
        elif 'posts_count' in meta and 'views' in meta:
            posts = meta.get('posts_count', 0) or 0
            views = meta.get('views', 0) or 0
            likes = meta.get('likes', 0) or 0
            
            score += posts * 2.0
            score += views * 0.01  # Views are numerous but less valuable
            score += likes * 1.5
            self.logger.debug(f"Polkadot engagement: posts={posts}, views={views}, likes={likes}")
        
        # Fallback: try to extract any numeric values that might indicate engagement
        else:
            for key, value in meta.items():
                if isinstance(value, (int, float)) and value > 0:
                    if any(indicator in key.lower() for indicator in ['score', 'count', 'like', 'share', 'comment', 'view']):
                        multiplier = 1.0
                        if 'comment' in key.lower():
                            multiplier = 2.0
                        elif 'like' in key.lower() or 'share' in key.lower():
                            multiplier = 0.5
                        elif 'view' in key.lower():
                            multiplier = 0.01
                        
                        score += value * multiplier
                        self.logger.debug(f"Fallback engagement: {key}={value}, multiplier={multiplier}")
        
        final_score = max(0.0, score)
        self.logger.debug(f"Final engagement score: {final_score}")
        return final_score
    
    def _calculate_priority_score(self, engagement_score: float, relevance_score: float, 
                                timestamp: str, source: str) -> float:
        """Calculate priority score combining engagement, relevance, and recency"""
        try:
            # Parse timestamp for recency calculation
            post_time = dt.datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            now = dt.datetime.now(dt.timezone.utc)
            hours_old = (now - post_time).total_seconds() / 3600
            
            # Recency factor (newer posts get higher scores)
            if hours_old <= 1:
                recency_factor = 2.0  # Very fresh
            elif hours_old <= 6:
                recency_factor = 1.5  # Fresh
            elif hours_old <= 24:
                recency_factor = 1.0  # Recent
            elif hours_old <= 72:
                recency_factor = 0.7  # Older
            else:
                recency_factor = 0.5  # Old
            
            # Source reliability factor
            source_factors = {
                'hackernews': 1.2,
                'reddit': 1.0,
                'twitter': 0.8,
                'producthunt': 0.9,
                'polkadot': 1.1
            }
            source_factor = source_factors.get(source.lower(), 1.0)
            
            # Combine all factors
            priority = (
                engagement_score * 0.4 +
                relevance_score * 0.4 +
                recency_factor * 5.0  # Base recency contribution
            ) * source_factor
            
            self.logger.debug(f"Priority calculation: eng={engagement_score}, rel={relevance_score}, "
                            f"recency={recency_factor}, source={source_factor}, priority={priority}")
            
            return max(0.0, priority)
            
        except Exception as e:
            self.logger.warning(f"Error calculating priority score: {e}")
            # Fallback calculation
            return (engagement_score + relevance_score) / 2
    
    def normalize_post(self, raw_post: RawPost, relevance_score: float = 0.0) -> NormalizedPost:
        """Convert raw post to normalized format with proper scoring"""
        engagement_score = self._calculate_engagement_score(raw_post.meta)
        priority_score = self._calculate_priority_score(
            engagement_score, relevance_score, raw_post.timestamp, self.source_name
        )
        
        return NormalizedPost(
            source=self.source_name,
            title=raw_post.title[:500],  # Limit title length
            url=raw_post.url,
            content=raw_post.content[:5000],  # Limit content
            timestamp=raw_post.timestamp,
            raw_meta=raw_post.meta,
            engagement_score=engagement_score,
            relevance_score=relevance_score,
            priority_score=priority_score
        )
    
    def collect(self) -> List[NormalizedPost]:
        """Main collection method with enhanced filtering and scoring"""
        if not self.enabled:
            self.logger.info(f"Collector {self.source_name} is disabled")
            return []
        
        try:
            self.logger.info(f"Starting collection from {self.source_name}")
            start_time = time.time()
            
            # Step 1: Fetch raw data
            raw_posts = self.fetch_raw_data()
            
            if not raw_posts:
                self.logger.warning(f"No raw posts collected from {self.source_name}")
                return []
            
            self.logger.info(f"Fetched {len(raw_posts)} raw posts from {self.source_name}")
            
            # Step 2: Apply enhanced content filtering with scoring
            if self.filter_config.enabled:
                scored_posts = self.filter_posts_with_scores(raw_posts)
                
                if not scored_posts:
                    self.logger.info(f"No posts from {self.source_name} passed content filter")
                    return []
                
                self.logger.info(f"Enhanced filter kept {len(scored_posts)} posts with avg relevance score: "
                               f"{sum(sp['relevance_score'] for sp in scored_posts) / len(scored_posts):.2f}")
            else:
                # If no filtering, create scored posts with zero relevance
                scored_posts = [{"post": post, "relevance_score": 0.0, "matched_keywords": []} 
                              for post in raw_posts]
            
            # Step 3: Normalize posts with relevance scores
            normalized_posts = []
            for scored_post in scored_posts:
                try:
                    normalized = self.normalize_post(
                        scored_post["post"], 
                        scored_post["relevance_score"]
                    )
                    normalized_posts.append(normalized)
                except Exception as e:
                    self.logger.error(f"Error normalizing post from {self.source_name}: {e}")
                    continue
            
            # Sort by priority score
            normalized_posts.sort(key=lambda p: p.priority_score, reverse=True)
            
            duration = time.time() - start_time
            
            if normalized_posts:
                avg_engagement = sum(p.engagement_score for p in normalized_posts) / len(normalized_posts)
                avg_priority = sum(p.priority_score for p in normalized_posts) / len(normalized_posts)
                
                self.logger.info(
                    f"Collected {len(normalized_posts)} posts from {self.source_name} in {duration:.2f}s "
                    f"(avg engagement: {avg_engagement:.2f}, avg priority: {avg_priority:.2f})"
                )
            else:
                self.logger.info(f"No posts collected from {self.source_name} after processing")
            
            return normalized_posts
            
        except Exception as e:
            self.logger.error(f"Error collecting from {self.source_name}: {e}")
            return []
    
    def collect_with_stats(self) -> Dict[str, Any]:
        """Collect posts and return detailed statistics"""
        if not self.enabled:
            return {
                'source': self.source_name,
                'status': 'disabled',
                'posts_collected': 0,
                'filter_stats': {'filter_enabled': False}
            }
        
        try:
            start_time = time.time()
            
            # Fetch raw data
            raw_posts = self.fetch_raw_data()
            original_count = len(raw_posts)
            
            # Get enhanced filter statistics
            filter_stats = self.get_enhanced_filter_stats(raw_posts) if raw_posts else {'filter_enabled': False}
            
            # Apply filtering and normalization
            final_posts = []
            if raw_posts:
                if self.filter_config.enabled:
                    scored_posts = self.filter_posts_with_scores(raw_posts)
                else:
                    scored_posts = [{"post": post, "relevance_score": 0.0} for post in raw_posts]
                
                # Normalize posts
                for scored_post in scored_posts:
                    try:
                        normalized = self.normalize_post(
                            scored_post["post"], 
                            scored_post["relevance_score"]
                        )
                        final_posts.append(normalized)
                    except Exception as e:
                        self.logger.error(f"Error normalizing post: {e}")
                        continue
            
            duration = time.time() - start_time
            
            # Calculate statistics
            engagement_scores = [p.engagement_score for p in final_posts]
            priority_scores = [p.priority_score for p in final_posts]
            
            return {
                'source': self.source_name,
                'status': 'success',
                'posts_collected': len(final_posts),
                'original_posts_fetched': original_count,
                'duration_seconds': round(duration, 2),
                'filter_stats': filter_stats,
                'scoring_stats': {
                    'avg_engagement_score': sum(engagement_scores) / len(engagement_scores) if engagement_scores else 0,
                    'max_engagement_score': max(engagement_scores) if engagement_scores else 0,
                    'avg_priority_score': sum(priority_scores) / len(priority_scores) if priority_scores else 0,
                    'max_priority_score': max(priority_scores) if priority_scores else 0,
                },
                'posts': final_posts
            }
            
        except Exception as e:
            return {
                'source': self.source_name,
                'status': 'error',
                'error': str(e),
                'posts_collected': 0,
                'filter_stats': {'filter_enabled': False}
            }

class RateLimitedCollector(BaseCollector):
    """Base collector with rate limiting support"""
    
    def __init__(self, source_name: str, config: CollectorConfig, filter_config: FilterConfig, rate_limit_delay: float = 1.0):
        super().__init__(source_name, config, filter_config)
        self.rate_limit_delay = rate_limit_delay
        self.last_request_time = 0.0
    
    def _enforce_rate_limit(self):
        """Enforce rate limiting between requests"""
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        
        if time_since_last < self.rate_limit_delay:
            sleep_time = self.rate_limit_delay - time_since_last
            self.logger.debug(f"Rate limiting: sleeping for {sleep_time:.2f}s")
            time.sleep(sleep_time)
        
        self.last_request_time = time.time()

class RetryableMixin:
    """Mixin for adding retry capability to collectors"""
    
    def __init__(self, max_retries: int = 3, retry_delay: float = 2.0):
        self.max_retries = max_retries
        self.retry_delay = retry_delay
    
    def with_retry(self, func, *args, **kwargs):
        """Execute function with retry logic"""
        last_exception = None
        
        for attempt in range(self.max_retries + 1):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                last_exception = e
                
                if attempt < self.max_retries:
                    wait_time = self.retry_delay * (2 ** attempt)  # Exponential backoff
                    self.logger.warning(
                        f"Attempt {attempt + 1}/{self.max_retries + 1} failed: {e}. "
                        f"Retrying in {wait_time:.2f}s..."
                    )
                    time.sleep(wait_time)
                else:
                    self.logger.error(f"All {self.max_retries + 1} attempts failed")
        
        raise last_exception