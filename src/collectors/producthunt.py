#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Product Hunt Collector
Collects trending posts from Product Hunt RSS feed
"""

import time
import datetime as dt
from typing import List
import feedparser
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.collectors.base import BaseCollector, RawPost, RetryableMixin
from config.settings import CollectorConfig, FilterConfig

class ProductHuntCollector(BaseCollector, RetryableMixin):
    """Product Hunt collector using RSS feed"""
    
    def __init__(self, config: CollectorConfig, filter_config: FilterConfig):
        BaseCollector.__init__(self, 'producthunt', config, filter_config)
        RetryableMixin.__init__(self, max_retries=3, retry_delay=2.0)
        
        self.rss_url = config.additional_params.get(
            'rss_url',
            'https://www.producthunt.com/feed'
        )
        self.timeout = 20
    
    def _parse_feed(self) -> List[RawPost]:
        """Parse Product Hunt RSS feed"""
        def _get_feed():
            # feedparser handles most errors internally
            return feedparser.parse(self.rss_url)
        
        try:
            self.logger.info(f"Parsing Product Hunt RSS feed: {self.rss_url}")
            feed = self.with_retry(_get_feed)
            
            if feed.bozo:
                self.logger.warning(f"RSS feed parsing had issues: {feed.bozo_exception}")
            
            if not hasattr(feed, 'entries') or not feed.entries:
                self.logger.warning("No entries found in Product Hunt RSS feed")
                return []
            
            posts = []
            entries = feed.entries[:self.config.limit]
            
            for entry in entries:
                try:
                    # Parse timestamp
                    published = getattr(entry, 'published_parsed', None)
                    if published:
                        timestamp = dt.datetime.fromtimestamp(
                            time.mktime(published),
                            tz=dt.timezone.utc
                        ).isoformat()
                    else:
                        timestamp = dt.datetime.now(dt.timezone.utc).isoformat()
                    
                    # Extract metadata
                    meta = {
                        'guid': getattr(entry, 'id', None),
                        'published': getattr(entry, 'published', ''),
                        'published_parsed': published,
                        'author': getattr(entry, 'author', ''),
                        'tags': [tag.term for tag in getattr(entry, 'tags', [])],
                        'summary_detail': getattr(entry, 'summary_detail', {}),
                    }
                    
                    # Add RSS-specific fields if available
                    if hasattr(entry, 'links'):
                        meta['links'] = [link.href for link in entry.links]
                    
                    post = RawPost(
                        title=getattr(entry, 'title', '(no title)'),
                        url=getattr(entry, 'link', ''),
                        content=getattr(entry, 'summary', ''),
                        timestamp=timestamp,
                        meta=meta
                    )
                    posts.append(post)
                    
                except Exception as e:
                    self.logger.error(f"Error processing Product Hunt entry: {e}")
                    continue
            
            self.logger.info(f"Successfully parsed {len(posts)} Product Hunt entries")
            return posts
            
        except Exception as e:
            self.logger.error(f"Failed to parse Product Hunt RSS feed: {e}")
            return []
    
    def fetch_raw_data(self) -> List[RawPost]:
        """Fetch raw data from Product Hunt"""
        return self._parse_feed()