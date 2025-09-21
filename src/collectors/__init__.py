#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Collector Registry - Updated with Filtering Support
Central registry for all available collectors with keyword filtering
"""

import sys
from pathlib import Path
from typing import List, Dict, Type

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.collectors.base import BaseCollector
from src.utils.logging import LoggerMixin
from config.settings import get_config

# Import all collectors
try:
    from src.collectors.hackernews import HackerNewsCollector
    HAVE_HACKERNEWS = True
except ImportError as e:
    print(f"HackerNews collector not available: {e}")
    HAVE_HACKERNEWS = False

try:
    from src.collectors.producthunt import ProductHuntCollector
    HAVE_PRODUCTHUNT = True
except ImportError as e:
    print(f"ProductHunt collector not available: {e}")
    HAVE_PRODUCTHUNT = False

# Twitter collector (optional, requires SerpAPI)
try:
    from serpapi import GoogleSearch
    HAVE_SERPAPI = True
except ImportError:
    HAVE_SERPAPI = False

# Reddit collector (optional, requires praw)
try:
    import praw
    HAVE_PRAW = True
except ImportError:
    HAVE_PRAW = False

class CollectorRegistry(LoggerMixin):
    """Registry for managing collectors with filtering support"""
    
    def __init__(self):
        self.config = get_config()
        self.filter_config = self.config.filter_config
        self._collectors: Dict[str, BaseCollector] = {}
        self._register_collectors()
    
    def _register_collectors(self):
        """Register available collectors with filter configuration"""
        
        # Log filter status
        if self.filter_config.enabled:
            self.logger.info(f"Global content filtering enabled: {self.filter_config.mode} mode")
            self.logger.info(f"Filter keywords: {', '.join(self.filter_config.keywords)}")
        else:
            self.logger.info("Content filtering disabled")
        
        # Always available collectors
        if HAVE_HACKERNEWS and self.config.hackernews.enabled:
            self._collectors['hackernews'] = HackerNewsCollector(
                self.config.hackernews, 
                self.filter_config
            )
            
        if HAVE_PRODUCTHUNT and self.config.producthunt.enabled:
            self._collectors['producthunt'] = ProductHuntCollector(
                self.config.producthunt, 
                self.filter_config
            )
        
        # Optional collectors with dependency checks
        if self.config.twitter.enabled:
            if HAVE_SERPAPI and self.config.twitter.additional_params.get('serpapi_key'):
                try:
                    from src.collectors.x import TwitterCollector
                    self._collectors['twitter'] = TwitterCollector(
                        self.config.twitter, 
                        self.filter_config
                    )
                except ImportError as e:
                    self.logger.warning(f"Twitter collector requested but not available: {e}")
            else:
                self.logger.warning("Twitter collector enabled but SerpAPI not available or key not provided")
        
        if self.config.reddit.enabled:
            if HAVE_PRAW:
                reddit_config = self.config.reddit.additional_params
                if reddit_config.get('client_id') and reddit_config.get('client_secret'):
                    try:
                        from src.collectors.reddit import RedditCollector
                        self._collectors['reddit'] = RedditCollector(
                            self.config.reddit, 
                            self.filter_config
                        )
                    except ImportError as e:
                        self.logger.warning(f"Reddit collector requested but not available: {e}")
                else:
                    self.logger.warning("Reddit collector enabled but credentials not provided")
            else:
                self.logger.warning("Reddit collector enabled but praw not available")
        
        if self.config.polkadot.enabled:
            try:
                from src.collectors.polkadot import PolkadotCollector
                self._collectors['polkadot'] = PolkadotCollector(
                    self.config.polkadot, 
                    self.filter_config
                )
            except ImportError as e:
                self.logger.warning(f"Polkadot collector requested but not available: {e}")
        
        enabled_collectors = list(self._collectors.keys())
        self.logger.info(f"Registered {len(enabled_collectors)} collectors: {enabled_collectors}")
    
    def get_collectors(self) -> List[BaseCollector]:
        """Get all enabled collectors"""
        return list(self._collectors.values())
    
    def get_collector(self, name: str) -> BaseCollector:
        """Get specific collector by name"""
        return self._collectors.get(name)
    
    def get_collector_names(self) -> List[str]:
        """Get names of all enabled collectors"""
        return list(self._collectors.keys())
    
    def test_all_collectors(self) -> Dict[str, Dict]:
        """Test all collectors and return detailed results"""
        test_results = {}
        
        for name, collector in self._collectors.items():
            self.logger.info(f"Testing collector: {name}")
            try:
                # Use collect_with_stats for detailed testing
                result = collector.collect_with_stats()
                test_results[name] = result
                
                if result['status'] == 'success':
                    posts = result['posts_collected']
                    duration = result['duration_seconds']
                    self.logger.info(f"  {name}: SUCCESS - {posts} posts in {duration}s")
                    
                    # Log filter stats if filtering is enabled
                    filter_stats = result.get('filter_stats', {})
                    if filter_stats.get('filter_enabled'):
                        excluded = filter_stats.get('excluded_posts', 0)
                        filter_rate = filter_stats.get('filter_rate', 0)
                        self.logger.info(f"  {name}: Filtered out {excluded} posts ({filter_rate:.1f}%)")
                else:
                    self.logger.error(f"  {name}: FAILED - {result.get('error', 'Unknown error')}")
                    
            except Exception as e:
                self.logger.error(f"  {name}: EXCEPTION - {e}")
                test_results[name] = {
                    'source': name,
                    'status': 'exception',
                    'error': str(e),
                    'posts_collected': 0
                }
        
        return test_results
    
    def get_filter_summary(self) -> Dict[str, any]:
        """Get summary of current filter configuration"""
        return {
            'filter_enabled': self.filter_config.enabled,
            'filter_mode': self.filter_config.mode,
            'keywords': self.filter_config.keywords,
            'keyword_count': len(self.filter_config.keywords),
            'match_title_only': self.filter_config.match_title_only,
            'case_sensitive': self.filter_config.case_sensitive,
            'min_keyword_matches': self.filter_config.min_keyword_matches,
            'enabled_collectors': list(self._collectors.keys())
        }

# Global registry instance
_registry = None

def get_collectors() -> List[BaseCollector]:
    """Get all enabled collectors"""
    global _registry
    if _registry is None:
        _registry = CollectorRegistry()
    return _registry.get_collectors()

def get_collector_registry() -> CollectorRegistry:
    """Get collector registry instance"""
    global _registry
    if _registry is None:
        _registry = CollectorRegistry()
    return _registry