#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Data Preprocessor
Processes raw posts and prepares them for trending analysis
"""

import datetime as dt
from typing import List, Dict, Any
from collections import defaultdict
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.processing.models import ProcessedPost
from src.processing.text_processor import TextProcessor
from src.utils.logging import LoggerMixin

class DataPreprocessor(LoggerMixin):
    """Preprocesses normalized posts for analysis"""
    
    def __init__(self):
        self.text_processor = TextProcessor()
        self.now = dt.datetime.now(dt.timezone.utc)
    
    def calculate_recency_score(self, timestamp: str) -> float:
        """Calculate recency score based on post age"""
        try:
            # Handle different timestamp formats
            if timestamp.endswith('Z'):
                timestamp = timestamp[:-1] + '+00:00'
            
            post_time = dt.datetime.fromisoformat(timestamp)
            
            # Ensure UTC timezone
            if post_time.tzinfo is None:
                post_time = post_time.replace(tzinfo=dt.timezone.utc)
            else:
                post_time = post_time.astimezone(dt.timezone.utc)
            
            # Calculate hours ago
            hours_ago = (self.now - post_time).total_seconds() / 3600
            
            # Exponential decay scoring
            if hours_ago <= 1:
                return 1.0
            elif hours_ago <= 6:
                return 0.8
            elif hours_ago <= 24:
                return 0.5
            elif hours_ago <= 72:
                return 0.2
            else:
                return 0.1
                
        except Exception as e:
            self.logger.warning(f"Error parsing timestamp '{timestamp}': {e}")
            return 0.1
    
    def preprocess_post(self, normalized_post) -> ProcessedPost:
        """Preprocess a single normalized post"""
        # Handle both dict and object formats
        if hasattr(normalized_post, '__dict__'):
            # Object format
            title = normalized_post.title
            content = normalized_post.content
            source = normalized_post.source
            url = normalized_post.url
            timestamp = normalized_post.timestamp
            raw_meta = normalized_post.raw_meta
            engagement_score = normalized_post.engagement_score
        else:
            # Dict format
            title = normalized_post.get('title', '')
            content = normalized_post.get('content', '')
            source = normalized_post.get('source', '')
            url = normalized_post.get('url', '')
            timestamp = normalized_post.get('timestamp', '')
            raw_meta = normalized_post.get('raw_meta', {})
            engagement_score = normalized_post.get('engagement_score', 0.0)
        
        # Combine title and content for processing
        full_text = f"{title} {content}".strip()
        
        # Text processing
        clean_text = self.text_processor.clean_text(full_text)
        keywords = self.text_processor.extract_keywords(clean_text)
        entities = self.text_processor.extract_entities(full_text)
        
        # Scoring
        recency_score = self.calculate_recency_score(timestamp)
        
        # Priority score combines engagement and recency
        # Normalize engagement score to prevent extreme values from dominating
        normalized_engagement = min(engagement_score, 1000) / 100  # Cap at 1000, scale to 0-10
        priority_score = (normalized_engagement * 0.6) + (recency_score * 100 * 0.4)
        
        return ProcessedPost(
            source=source,
            title=title,
            url=url,
            content=content,
            timestamp=timestamp,
            raw_meta=raw_meta,
            engagement_score=engagement_score,
            keywords=keywords,
            entities=entities,
            clean_text=clean_text,
            recency_score=recency_score,
            priority_score=priority_score
        )
    
    def preprocess_batch(self, normalized_posts: List[Any]) -> List[ProcessedPost]:
        """Preprocess a batch of posts with deduplication"""
        processed_posts = []
        seen_hashes = set()
        duplicate_count = 0
        
        self.logger.info(f"Preprocessing {len(normalized_posts)} posts")
        
        for i, normalized_post in enumerate(normalized_posts):
            try:
                processed = self.preprocess_post(normalized_post)
                
                # Skip near-duplicates based on text hash
                if processed.text_hash in seen_hashes:
                    duplicate_count += 1
                    continue
                
                seen_hashes.add(processed.text_hash)
                processed_posts.append(processed)
                
            except Exception as e:
                source = getattr(normalized_post, 'source', 'unknown')
                self.logger.error(f"Error preprocessing post {i} from {source}: {e}")
                continue
        
        self.logger.info(f"Preprocessed {len(processed_posts)} unique posts "
                        f"(removed {duplicate_count} duplicates)")
        
        return processed_posts
    
    def get_preprocessing_stats(self, processed_posts: List[ProcessedPost]) -> Dict[str, Any]:
        """Get statistics about preprocessed posts"""
        if not processed_posts:
            return {}
        
        stats = {
            'total_posts': len(processed_posts),
            'sources': {},
            'avg_keywords_per_post': 0,
            'avg_engagement_score': 0,
            'avg_recency_score': 0,
            'time_range': {},
        }
        
        # Source distribution
        source_counts = defaultdict(int)
        for post in processed_posts:
            source_counts[post.source] += 1
        stats['sources'] = dict(source_counts)
        
        # Average scores
        total_keywords = sum(len(post.keywords) for post in processed_posts)
        stats['avg_keywords_per_post'] = total_keywords / len(processed_posts)
        
        stats['avg_engagement_score'] = sum(post.engagement_score for post in processed_posts) / len(processed_posts)
        stats['avg_recency_score'] = sum(post.recency_score for post in processed_posts) / len(processed_posts)
        
        # Time range
        timestamps = []
        for post in processed_posts:
            try:
                ts = dt.datetime.fromisoformat(post.timestamp.replace('Z', '+00:00'))
                timestamps.append(ts)
            except:
                continue
        
        if timestamps:
            stats['time_range'] = {
                'earliest': min(timestamps).isoformat(),
                'latest': max(timestamps).isoformat(),
                'span_hours': (max(timestamps) - min(timestamps)).total_seconds() / 3600
            }
        
        return stats