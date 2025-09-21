#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Reddit Collector
Collects posts from specified subreddits using PRAW
"""

import datetime as dt
from typing import List
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.collectors.base import BaseCollector, RawPost, RetryableMixin
from config.settings import CollectorConfig, FilterConfig

class RedditCollector(BaseCollector, RetryableMixin):
    """Reddit collector using PRAW"""
    
    def __init__(self, config: CollectorConfig, filter_config: FilterConfig):
        BaseCollector.__init__(self, 'reddit', config, filter_config)
        RetryableMixin.__init__(self, max_retries=3, retry_delay=2.0)
        
        params = config.additional_params
        self.subreddits = [s.strip() for s in params.get('subreddits', []) if s.strip()]
        self.client_id = params.get('client_id', '')
        self.client_secret = params.get('client_secret', '')
        self.user_agent = params.get('user_agent', 'AITrendsBot/1.0')
        
        if not all([self.client_id, self.client_secret, self.subreddits]):
            self.logger.warning("Reddit credentials or subreddits not properly configured")
    
    def _init_reddit_client(self):
        """Initialize Reddit client"""
        try:
            import praw
        except ImportError as e:
            self.logger.error(f"PRAW not installed: {e}")
            raise ImportError("PRAW is required for Reddit collector. Install with: pip install praw")
        
        def _create_client():
            return praw.Reddit(
                client_id=self.client_id,
                client_secret=self.client_secret,
                user_agent=self.user_agent
            )
        
        return self.with_retry(_create_client)
    
    def _collect_from_subreddit(self, reddit_client, subreddit_name: str) -> List[RawPost]:
        """Collect posts from a specific subreddit"""
        posts = []
        
        try:
            subreddit = reddit_client.subreddit(subreddit_name)
            
            # Get hot posts from subreddit
            for submission in subreddit.hot(limit=self.config.limit):
                try:
                    # Skip stickied posts
                    if submission.stickied:
                        continue
                    
                    # Determine URL (prefer original link over Reddit permalink)
                    if hasattr(submission, 'url') and not submission.is_self:
                        url = submission.url
                    else:
                        url = f'https://www.reddit.com{submission.permalink}'
                    
                    # Format timestamp
                    timestamp = dt.datetime.fromtimestamp(
                        submission.created_utc,
                        tz=dt.timezone.utc
                    ).isoformat()
                    
                    # Extract post content
                    content = ""
                    if hasattr(submission, 'selftext') and submission.selftext:
                        content = submission.selftext[:1000]  # Limit content length
                    
                    # Build metadata
                    meta = {
                        'subreddit': subreddit_name,
                        'score': submission.score,
                        'num_comments': submission.num_comments,
                        'upvote_ratio': getattr(submission, 'upvote_ratio', None),
                        'author': str(submission.author) if submission.author else '[deleted]',
                        'created_utc': submission.created_utc,
                        'is_self': submission.is_self,
                        'permalink': submission.permalink,
                        'domain': getattr(submission, 'domain', None),
                        'flair_text': getattr(submission, 'link_flair_text', None),
                        'over_18': getattr(submission, 'over_18', False),
                        'gilded': getattr(submission, 'gilded', 0),
                        'awards_received': len(getattr(submission, 'all_awardings', []))
                    }
                    
                    posts.append(RawPost(
                        title=submission.title or '(no title)',
                        url=url,
                        content=content,
                        timestamp=timestamp,
                        meta=meta
                    ))
                    
                except Exception as e:
                    self.logger.warning(f"Error processing submission from r/{subreddit_name}: {e}")
                    continue
            
            self.logger.info(f"Collected {len(posts)} posts from r/{subreddit_name}")
            
        except Exception as e:
            self.logger.error(f"Error accessing subreddit r/{subreddit_name}: {e}")
        
        return posts
    
    def fetch_raw_data(self) -> List[RawPost]:
        """Fetch raw data from Reddit"""
        if not all([self.client_id, self.client_secret]):
            self.logger.warning("Reddit credentials not provided, skipping collection")
            return []
        
        if not self.subreddits:
            self.logger.warning("No subreddits configured, skipping collection")
            return []
        
        try:
            # Initialize Reddit client
            reddit_client = self._init_reddit_client()
            
            all_posts = []
            posts_per_subreddit = max(1, self.config.limit // len(self.subreddits))
            
            for subreddit_name in self.subreddits:
                try:
                    # Temporarily adjust limit for this subreddit
                    original_limit = self.config.limit
                    self.config.limit = posts_per_subreddit
                    
                    subreddit_posts = self._collect_from_subreddit(reddit_client, subreddit_name)
                    all_posts.extend(subreddit_posts)
                    
                    # Restore original limit
                    self.config.limit = original_limit
                    
                    # Rate limiting between subreddits
                    if subreddit_name != self.subreddits[-1]:  # Not the last subreddit
                        self.logger.debug(f"Rate limiting: waiting 1s before next subreddit")
                        import time
                        time.sleep(1)
                        
                except Exception as e:
                    self.logger.error(f"Failed to collect from r/{subreddit_name}: {e}")
                    continue
            
            # Sort by score (engagement) and limit total
            all_posts.sort(key=lambda p: p.meta.get('score', 0), reverse=True)
            final_posts = all_posts[:self.config.limit]
            
            self.logger.info(f"Collected {len(final_posts)} total posts from Reddit")
            return final_posts
            
        except Exception as e:
            self.logger.error(f"Reddit collection failed: {e}")
            return []