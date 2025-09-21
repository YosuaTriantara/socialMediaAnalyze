#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Twitter/X Collector
Collects tweets using SerpAPI (Google Search results)
"""

import time
import datetime as dt
from typing import List
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.collectors.base import BaseCollector, RawPost, RetryableMixin
from config.settings import CollectorConfig, FilterConfig

class TwitterCollector(BaseCollector, RetryableMixin):
    """Twitter/X collector using SerpAPI"""
    
    def __init__(self, config: CollectorConfig, filter_config: FilterConfig):
        BaseCollector.__init__(self, 'twitter', config, filter_config)
        RetryableMixin.__init__(self, max_retries=3, retry_delay=2.0)
        
        self.query = config.additional_params.get('query', '"ai agents" lang:en')
        self.serpapi_key = config.additional_params.get('serpapi_key', '')
        self.timeout = 25
        
        if not self.serpapi_key:
            self.logger.warning("SERPAPI_KEY not provided, Twitter collector will be disabled")
    
    def _search_twitter_via_serpapi(self) -> List[RawPost]:
        """Search Twitter via SerpAPI Google Search"""
        try:
            from serpapi import GoogleSearch
        except ImportError as e:
            self.logger.error(f"SerpAPI client not installed: {e}")
            return []
        
        def _perform_search():
            google_query = f'site:twitter.com {self.query}'
            
            params = {
                "engine": "google",
                "q": google_query,
                "hl": "en",
                "num": min(100, self.config.limit),
                "api_key": self.serpapi_key,
                "tbs": "qdr:d"  # Last day for recency
            }
            
            search = GoogleSearch(params)
            return search.get_dict()
        
        try:
            self.logger.info(f"Searching Twitter via SerpAPI: {self.query}")
            result = self.with_retry(_perform_search)
            
            posts = []
            seen_urls = set()
            
            # Process Twitter-specific results
            for tw_result in (result.get("twitter_results") or []):
                for tweet in (tw_result.get("tweets") or []):
                    url = tweet.get("link")
                    if not url or url in seen_urls:
                        continue
                    
                    seen_urls.add(url)
                    snippet = (tweet.get("snippet") or "").strip()
                    
                    posts.append(RawPost(
                        title=(snippet[:120] + "...") if len(snippet) > 120 else (snippet or "(no title)"),
                        url=url,
                        content=snippet,
                        timestamp=tweet.get("published_date") or dt.datetime.now(dt.timezone.utc).isoformat(),
                        meta={
                            'author': tw_result.get("displayed_link", ""),
                            'via': 'serpapi_twitter',
                            'published_date': tweet.get("published_date"),
                            'source_type': 'twitter_results'
                        }
                    ))
                    
                    if len(posts) >= self.config.limit:
                        break
            
            # Fallback: organic results containing Twitter links
            if len(posts) < self.config.limit:
                for item in (result.get("organic_results") or []):
                    url = item.get("link", "")
                    if ("twitter.com" in url or "x.com" in url) and url not in seen_urls:
                        seen_urls.add(url)
                        snippet = item.get("snippet") or item.get("title") or ""
                        
                        posts.append(RawPost(
                            title=(snippet[:120] + "...") if len(snippet) > 120 else (snippet or "(no title)"),
                            url=url,
                            content=snippet,
                            timestamp=item.get("date") or dt.datetime.now(dt.timezone.utc).isoformat(),
                            meta={
                                'author': item.get("displayed_link", ""),
                                'via': 'serpapi_organic',
                                'date': item.get("date"),
                                'source_type': 'organic_results'
                            }
                        ))
                        
                        if len(posts) >= self.config.limit:
                            break
            
            self.logger.info(f"Collected {len(posts)} Twitter posts via SerpAPI")
            return posts
            
        except Exception as e:
            self.logger.error(f"SerpAPI search failed: {e}")
            return []
    
    def fetch_raw_data(self) -> List[RawPost]:
        """Fetch raw data from Twitter"""
        if not self.serpapi_key:
            self.logger.warning("No SERPAPI_KEY provided, skipping Twitter collection")
            return []
        
        return self._search_twitter_via_serpapi()