#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Database Manager - Fixed Version
Handles all database operations with proper trending data support
"""

import datetime as dt
from typing import List, Dict, Any, Optional
import json
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from supabase import create_client, Client
from src.utils.logging import LoggerMixin
from config.settings import DatabaseConfig

class DatabaseManager(LoggerMixin):
    """Manages database operations with connection pooling and error handling"""
    
    def __init__(self, db_config: DatabaseConfig):
        self.db_config = db_config
        self._client: Optional[Client] = None
        self._connection_tested = False
    
    @property
    def client(self) -> Client:
        """Get or create Supabase client"""
        if self._client is None:
            try:
                self._client = create_client(
                    self.db_config.url,
                    self.db_config.service_role_key
                )
                self.logger.info("Supabase client initialized successfully")
            except Exception as e:
                self.logger.error(f"Failed to initialize Supabase client: {e}")
                raise
        return self._client
    
    def test_connection(self) -> bool:
        """Test database connection with better error reporting"""
        if self._connection_tested:
            return True
        
        try:
            # Simple query to test connection
            result = self.client.table('ai_trends').select('id').limit(1).execute()
            
            # Check if the query was successful
            if hasattr(result, 'data'):
                self._connection_tested = True
                self.logger.info("Database connection test successful")
                return True
            else:
                self.logger.error("Database connection test failed: No data attribute in response")
                return False
                
        except Exception as e:
            self.logger.error(f"Database connection test failed: {e}")
            self.logger.error(f"URL: {self.db_config.url[:50]}...")
            return False
    
    def upsert_posts(self, posts: List[Dict[str, Any]], batch_size: int = 100) -> int:
        """Upsert posts to database with improved error handling"""
        if not posts:
            self.logger.warning("No posts to upsert")
            return 0
        
        if not self.test_connection():
            raise ConnectionError("Database connection failed")
        
        # Reduce batch size for better reliability
        total_saved = 0
        errors = 0
        
        self.logger.info(f"Upserting {len(posts)} posts in batches of {batch_size}")
        
        for i in range(0, len(posts), batch_size):
            batch = posts[i:i + batch_size]
            batch_num = i // batch_size + 1
            
            try:
                # Convert posts to database format
                db_posts = []
                for post in batch:
                    db_post = self._convert_post_to_db_format(post)
                    if db_post:
                        db_posts.append(db_post)
                
                if not db_posts:
                    self.logger.warning(f"Batch {batch_num}: No valid posts to insert")
                    continue
                
                # Perform upsert
                try:
                    result = self.client.table('ai_trends').upsert(
                        db_posts,
                        on_conflict='url'
                    ).execute()
                    
                    # Check result
                    if hasattr(result, 'data') and result.data:
                        batch_saved = len(result.data)
                        total_saved += batch_saved
                        self.logger.info(f"Batch {batch_num}: Successfully upserted {batch_saved} posts")
                    else:
                        self.logger.warning(f"Batch {batch_num}: Upsert completed but no confirmation data")
                        total_saved += len(db_posts)  # Assume success
                        
                except Exception as e:
                    self.logger.error(f"Batch {batch_num}: Database error - {e}")
                    errors += 1
                    continue
                
            except Exception as e:
                self.logger.error(f"Batch {batch_num}: Processing error - {e}")
                errors += 1
                continue
        
        self.logger.info(f"Upsert complete: {total_saved} posts saved, {errors} batches failed")
        return total_saved
    
    def _convert_post_to_db_format(self, post: Any) -> Optional[Dict[str, Any]]:
        """Convert post to database format with better handling"""
        try:
            # Handle ProcessedPost objects
            if hasattr(post, 'to_db_format'):
                return post.to_db_format()
            
            # Handle dict format
            if isinstance(post, dict):
                # Extract basic fields
                source = post.get('source', '')
                title = (post.get('title', '') or '(no title)')[:500]
                url = post.get('url', '')
                content = (post.get('content', '') or '')[:5000]
                timestamp = post.get('timestamp', dt.datetime.now(dt.timezone.utc).isoformat())
                
                # Ensure URL exists
                if not url:
                    self.logger.warning("Skipping post without URL")
                    return None
                
                # Handle metadata
                raw_meta = post.get('raw_meta', {}) or post.get('meta', {})
                engagement_score = post.get('engagement_score', 0.0)
                
                # Build complete metadata
                meta = dict(raw_meta)  # Copy raw metadata
                meta.update({
                    'engagement_score': engagement_score,
                    'keywords': post.get('keywords', []),
                    'entities': post.get('entities', []),
                    'recency_score': post.get('recency_score', 0.0),
                    'priority_score': post.get('priority_score', 0.0),
                    'text_hash': post.get('text_hash', ''),
                    'clean_text_length': len(post.get('clean_text', '')),
                    'processing_timestamp': dt.datetime.now(dt.timezone.utc).isoformat()
                })
                
                db_post = {
                    'source': source,
                    'title': title,
                    'url': url,
                    'content': content,
                    'ts': timestamp,
                    'meta': meta
                }
                
                return db_post
            
            # Handle object with attributes
            db_post = {
                'source': getattr(post, 'source', ''),
                'title': (getattr(post, 'title', '') or '(no title)')[:500],
                'url': getattr(post, 'url', ''),
                'content': (getattr(post, 'content', '') or '')[:5000],
                'ts': getattr(post, 'timestamp', dt.datetime.now(dt.timezone.utc).isoformat()),
                'meta': {
                    'engagement_score': getattr(post, 'engagement_score', 0.0),
                    'keywords': getattr(post, 'keywords', []),
                    'entities': getattr(post, 'entities', []),
                    'recency_score': getattr(post, 'recency_score', 0.0),
                    'priority_score': getattr(post, 'priority_score', 0.0),
                    'processing_timestamp': dt.datetime.now(dt.timezone.utc).isoformat()
                }
            }
            
            if not db_post['url']:
                return None
                
            return db_post
            
        except Exception as e:
            self.logger.error(f"Error converting post to DB format: {e}")
            return None
    
    def save_trending_analysis(self, analysis_result) -> bool:
        """Save trending analysis results to database"""
        if not self.test_connection():
            raise ConnectionError("Database connection failed")
        
        try:
            # Mark trending posts in the main table
            trending_posts_saved = 0
            
            for topic in analysis_result.trending_topics:
                try:
                    # Update each post to mark as trending
                    for post in topic.posts:
                        try:
                            # Get the post's current metadata
                            existing_result = self.client.table('ai_trends')\
                                .select('meta')\
                                .eq('url', post.url)\
                                .execute()
                            
                            if existing_result.data:
                                current_meta = existing_result.data[0].get('meta', {})
                                
                                # Update with trending information
                                current_meta.update({
                                    'is_trending': True,
                                    'trending_score': topic.score,
                                    'trending_topic': topic.name,
                                    'trending_keywords': topic.keywords,
                                    'trending_updated_at': dt.datetime.now(dt.timezone.utc).isoformat()
                                })
                                
                                # Update the post
                                update_result = self.client.table('ai_trends')\
                                    .update({'meta': current_meta})\
                                    .eq('url', post.url)\
                                    .execute()
                                
                                if update_result.data:
                                    trending_posts_saved += 1
                                    
                        except Exception as e:
                            self.logger.error(f"Error marking post as trending: {e}")
                            continue
                            
                except Exception as e:
                    self.logger.error(f"Error processing trending topic {topic.name}: {e}")
                    continue
            
            # Save analysis summary (optional separate table)
            try:
                analysis_summary = {
                    'analysis_timestamp': analysis_result.analysis_timestamp,
                    'processed_posts_count': analysis_result.processed_posts_count,
                    'trending_topics_count': len(analysis_result.trending_topics),
                    'processing_time_seconds': analysis_result.processing_time_seconds,
                    'config': analysis_result.config,
                    'topics_summary': [
                        {
                            'name': topic.name,
                            'score': topic.score,
                            'post_count': topic.post_count,
                            'sources': list(topic.sources)
                        }
                        for topic in analysis_result.trending_topics
                    ]
                }
                
                # Try to save to a separate trending_analysis table if it exists
                try:
                    self.client.table('trending_analysis').insert(analysis_summary).execute()
                    self.logger.info("Trending analysis summary saved")
                except Exception:
                    self.logger.info("Trending analysis table not available, skipping summary save")
                
            except Exception as e:
                self.logger.warning(f"Error saving trending analysis summary: {e}")
            
            self.logger.info(f"Marked {trending_posts_saved} posts as trending")
            return trending_posts_saved > 0
            
        except Exception as e:
            self.logger.error(f"Error saving trending analysis: {e}")
            return False
    
    def get_recent_posts(self, hours: int = 24, limit: int = 1000) -> List[Dict[str, Any]]:
        """Get recent posts from database with better error handling"""
        if not self.test_connection():
            raise ConnectionError("Database connection failed")
        
        try:
            cutoff_time = (dt.datetime.now(dt.timezone.utc) - 
                          dt.timedelta(hours=hours)).isoformat()
            
            self.logger.info(f"Fetching posts from last {hours} hours (since {cutoff_time})")
            
            result = self.client.table('ai_trends')\
                .select('*')\
                .gte('ts', cutoff_time)\
                .order('ts', desc=True)\
                .limit(limit)\
                .execute()
            
            posts = result.data or []
            self.logger.info(f"Retrieved {len(posts)} recent posts")
            
            # Convert to consistent format for processing
            processed_posts = []
            for post in posts:
                try:
                    meta = post.get('meta', {})
                    processed_post = {
                        'source': post.get('source', ''),
                        'title': post.get('title', ''),
                        'url': post.get('url', ''),
                        'content': post.get('content', ''),
                        'timestamp': post.get('ts', ''),
                        'raw_meta': meta,
                        'engagement_score': meta.get('engagement_score', 0.0),
                        'keywords': meta.get('keywords', []),
                        'entities': meta.get('entities', []),
                        'recency_score': meta.get('recency_score', 0.0),
                        'priority_score': meta.get('priority_score', 0.0),
                        'clean_text': meta.get('clean_text', ''),
                        'text_hash': meta.get('text_hash', '')
                    }
                    processed_posts.append(processed_post)
                except Exception as e:
                    self.logger.warning(f"Error processing post from database: {e}")
                    continue
            
            return processed_posts
            
        except Exception as e:
            self.logger.error(f"Error fetching recent posts: {e}")
            return []
    
    def get_trending_posts(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get current trending posts"""
        if not self.test_connection():
            raise ConnectionError("Database connection failed")
        
        try:
            # Use JSONB operator to check for trending posts
            result = self.client.table('ai_trends')\
                .select('*')\
                .eq('meta->is_trending', True)\
                .order('meta->trending_score', desc=True)\
                .limit(limit)\
                .execute()
            
            posts = result.data or []
            self.logger.info(f"Retrieved {len(posts)} trending posts")
            return posts
            
        except Exception as e:
            self.logger.error(f"Error fetching trending posts: {e}")
            return []
    
    def cleanup_old_posts(self, days: int = 30) -> int:
        """Clean up posts older than specified days"""
        if not self.test_connection():
            raise ConnectionError("Database connection failed")
        
        try:
            cutoff_time = (dt.datetime.now(dt.timezone.utc) - 
                          dt.timedelta(days=days)).isoformat()
            
            self.logger.info(f"Cleaning up posts older than {days} days (before {cutoff_time})")
            
            # Delete old posts but keep trending ones
            result = self.client.table('ai_trends')\
                .delete()\
                .lt('ts', cutoff_time)\
                .neq('meta->is_trending', True)\
                .execute()
            
            deleted_count = len(result.data) if result.data else 0
            self.logger.info(f"Cleaned up {deleted_count} old posts")
            return deleted_count
            
        except Exception as e:
            self.logger.error(f"Error cleaning up old posts: {e}")
            return 0
    
    def clear_trending_status(self, older_than_hours: int = 24) -> int:
        """Clear trending status from old trending posts"""
        if not self.test_connection():
            raise ConnectionError("Database connection failed")
        
        try:
            cutoff_time = (dt.datetime.now(dt.timezone.utc) - 
                          dt.timedelta(hours=older_than_hours)).isoformat()
            
            self.logger.info(f"Clearing trending status for posts older than {older_than_hours} hours")
            
            # Get posts that are currently trending but old
            old_trending_result = self.client.table('ai_trends')\
                .select('id, meta')\
                .eq('meta->is_trending', True)\
                .lt('meta->trending_updated_at', cutoff_time)\
                .execute()
            
            cleared_count = 0
            for post in (old_trending_result.data or []):
                try:
                    meta = post.get('meta', {})
                    
                    # Remove trending status
                    meta['is_trending'] = False
                    meta['was_trending'] = True
                    meta['trending_cleared_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
                    
                    # Update the post
                    self.client.table('ai_trends')\
                        .update({'meta': meta})\
                        .eq('id', post['id'])\
                        .execute()
                    
                    cleared_count += 1
                    
                except Exception as e:
                    self.logger.error(f"Error clearing trending status for post {post.get('id')}: {e}")
                    continue
            
            self.logger.info(f"Cleared trending status from {cleared_count} posts")
            return cleared_count
            
        except Exception as e:
            self.logger.error(f"Error clearing trending status: {e}")
            return 0
    
    def get_stats(self) -> Dict[str, Any]:
        """Get database statistics with better error handling"""
        if not self.test_connection():
            raise ConnectionError("Database connection failed")
        
        try:
            stats = {}
            
            # Total posts
            try:
                total_result = self.client.table('ai_trends')\
                    .select('id', count='exact')\
                    .execute()
                stats['total_posts'] = total_result.count or 0
            except Exception as e:
                self.logger.error(f"Error getting total posts count: {e}")
                stats['total_posts'] = 0
            
            # Recent posts (last 24 hours)
            try:
                recent_cutoff = (dt.datetime.now(dt.timezone.utc) - 
                               dt.timedelta(hours=24)).isoformat()
                recent_result = self.client.table('ai_trends')\
                    .select('id', count='exact')\
                    .gte('ts', recent_cutoff)\
                    .execute()
                stats['recent_posts_24h'] = recent_result.count or 0
            except Exception as e:
                self.logger.error(f"Error getting recent posts count: {e}")
                stats['recent_posts_24h'] = 0
            
            # Trending posts
            try:
                trending_result = self.client.table('ai_trends')\
                    .select('id', count='exact')\
                    .eq('meta->is_trending', True)\
                    .execute()
                stats['trending_posts'] = trending_result.count or 0
            except Exception as e:
                self.logger.error(f"Error getting trending posts count: {e}")
                stats['trending_posts'] = 0
            
            # Posts by source
            try:
                # This is more complex with Supabase, so we'll skip for now
                stats['sources'] = {}
            except Exception as e:
                self.logger.error(f"Error getting source breakdown: {e}")
                stats['sources'] = {}
            
            return stats
            
        except Exception as e:
            self.logger.error(f"Error getting database stats: {e}")
            return {'error': str(e)}
    
    def create_trending_analysis_table(self):
        """Create trending analysis table if it doesn't exist (SQL helper)"""
        # This would need to be run manually in Supabase or through migrations
        sql = """
        CREATE TABLE IF NOT EXISTS trending_analysis (
            id SERIAL PRIMARY KEY,
            analysis_timestamp TIMESTAMPTZ NOT NULL,
            processed_posts_count INTEGER NOT NULL,
            trending_topics_count INTEGER NOT NULL,
            processing_time_seconds FLOAT NOT NULL,
            config JSONB NOT NULL,
            topics_summary JSONB NOT NULL,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        
        CREATE INDEX IF NOT EXISTS idx_trending_analysis_timestamp 
        ON trending_analysis(analysis_timestamp);
        """
        
        self.logger.info("SQL for creating trending_analysis table:")
        self.logger.info(sql)
        
    def get_database_health(self) -> Dict[str, Any]:
        """Get database health information"""
        health = {
            'connected': False,
            'url_configured': bool(self.db_config.url),
            'key_configured': bool(self.db_config.service_role_key),
            'tables_accessible': False,
            'last_error': None
        }
        
        try:
            health['connected'] = self.test_connection()
            
            if health['connected']:
                # Test table access
                result = self.client.table('ai_trends').select('id').limit(1).execute()
                health['tables_accessible'] = hasattr(result, 'data')
                
        except Exception as e:
            health['last_error'] = str(e)
        
        return health