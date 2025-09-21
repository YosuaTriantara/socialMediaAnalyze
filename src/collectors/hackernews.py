#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hacker News Collector
Collects trending posts from Hacker News API
"""

import time
import datetime as dt
from typing import List
import requests
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.collectors.base import BaseCollector, RawPost, RetryableMixin
from config.settings import CollectorConfig, FilterConfig

class HackerNewsCollector(BaseCollector, RetryableMixin):
    """Hacker News collector using Firebase API"""
    
    def __init__(self, config: CollectorConfig, filter_config: FilterConfig):
        BaseCollector.__init__(self, 'hackernews', config, filter_config)
        RetryableMixin.__init__(self, max_retries=3, retry_delay=2.0)
        
        self.base_url = 'https://hacker-news.firebaseio.com/v0'
        self.timeout = 20
    
    def _fetch_story_ids(self) -> List[int]:
        """Fetch top story IDs from HN"""
        def _get_ids():
            response = requests.get(
                f'{self.base_url}/topstories.json',
                timeout=self.timeout
            )
            response.raise_for_status()
            return response.json()[:self.config.limit]
        
        try:
            return self.with_retry(_get_ids)
        except Exception as e:
            self.logger.error(f"Failed to fetch HN story IDs: {e}")
            return []
    
    def _fetch_story_details(self, story_id: int) -> RawPost:
        """Fetch details for a specific story"""
        def _get_story():
            response = requests.get(
                f'{self.base_url}/item/{story_id}.json',
                timeout=self.timeout
            )
            response.raise_for_status()
            return response.json()
        
        try:
            item = self.with_retry(_get_story)
            
            if not item or item.get('type') != 'story':
                return None
            
            # Convert timestamp
            timestamp = dt.datetime.fromtimestamp(
                item.get('time', time.time()),
                tz=dt.timezone.utc
            ).isoformat()
            
            return RawPost(
                title=item.get('title', '(no title)'),
                url=item.get('url', f'https://news.ycombinator.com/item?id={story_id}'),
                content=item.get('text', ''),
                timestamp=timestamp,
                meta={
                    'score': item.get('score', 0),
                    'by': item.get('by', ''),
                    'descendants': item.get('descendants', 0),  # comment count
                    'item_id': story_id,
                    'hn_type': item.get('type'),
                    'time': item.get('time'),
                    'kids': item.get('kids', [])  # comment IDs
                }
            )
            
        except Exception as e:
            self.logger.error(f"Failed to fetch HN story {story_id}: {e}")
            return None
    
    def fetch_raw_data(self) -> List[RawPost]:
        """Fetch raw data from Hacker News"""
        self.logger.info(f"Fetching top {self.config.limit} stories from Hacker News")
        
        # Get story IDs
        story_ids = self._fetch_story_ids()
        if not story_ids:
            self.logger.warning("No story IDs fetched from HN")
            return []
        
        self.logger.info(f"Fetched {len(story_ids)} story IDs, getting details...")
        
        posts = []
        for i, story_id in enumerate(story_ids):
            try:
                post = self._fetch_story_details(story_id)
                if post:
                    posts.append(post)
                
                # Rate limiting - be nice to HN API
                if i < len(story_ids) - 1:  # Don't sleep after last item
                    time.sleep(0.1)  # 100ms between requests
                
            except Exception as e:
                self.logger.error(f"Error processing story {story_id}: {e}")
                continue
        
        self.logger.info(f"Successfully fetched {len(posts)} HN stories")
        return posts