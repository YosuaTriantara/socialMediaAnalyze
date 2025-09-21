#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Polkadot Forum Collector
Collects discussions from Polkadot community forum
"""

import datetime as dt
import requests
from typing import List
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.collectors.base import BaseCollector, RawPost, RetryableMixin
from config.settings import CollectorConfig, FilterConfig

class PolkadotCollector(BaseCollector, RetryableMixin):
    """Polkadot forum collector using Discourse API"""
    
    def __init__(self, config: CollectorConfig, filter_config: FilterConfig):
        BaseCollector.__init__(self, 'polkadot', config, filter_config)
        RetryableMixin.__init__(self, max_retries=3, retry_delay=2.0)
        
        self.json_url = config.additional_params.get(
            'json_url', 
            'https://forum.polkadot.network/latest.json'
        )
        self.base_url = 'https://forum.polkadot.network'
        self.timeout = 20
    
    def _fetch_topic_list(self) -> List[dict]:
        """Fetch topic list from Polkadot forum"""
        def _get_topics():
            response = requests.get(self.json_url, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        
        try:
            self.logger.info(f"Fetching topics from Polkadot forum: {self.json_url}")
            data = self.with_retry(_get_topics)
            
            topic_list = data.get('topic_list', {})
            topics = topic_list.get('topics', [])
            
            if not topics:
                self.logger.warning("No topics found in Polkadot forum response")
                return []
            
            self.logger.info(f"Retrieved {len(topics)} topics from Polkadot forum")
            return topics[:self.config.limit]
            
        except Exception as e:
            self.logger.error(f"Failed to fetch Polkadot topics: {e}")
            return []
    
    def _process_topic(self, topic: dict) -> RawPost:
        """Process a single topic into RawPost format"""
        try:
            title = topic.get('title') or '(no title)'
            slug = topic.get('slug')
            topic_id = topic.get('id')
            
            if not (slug and topic_id):
                self.logger.warning(f"Topic missing slug or ID: {topic}")
                return None
            
            # Construct topic URL
            url = f'{self.base_url}/t/{slug}/{topic_id}'
            
            # Parse timestamp
            last_posted_at = topic.get('last_posted_at')
            if last_posted_at:
                try:
                    # Handle different timestamp formats
                    if last_posted_at.endswith('Z'):
                        timestamp = dt.datetime.fromisoformat(
                            last_posted_at.replace('Z', '+00:00')
                        ).isoformat()
                    else:
                        timestamp = dt.datetime.fromisoformat(last_posted_at).isoformat()
                except Exception as e:
                    self.logger.warning(f"Error parsing timestamp '{last_posted_at}': {e}")
                    timestamp = dt.datetime.now(dt.timezone.utc).isoformat()
            else:
                timestamp = dt.datetime.now(dt.timezone.utc).isoformat()
            
            # Extract topic metadata
            meta = {
                'topic_id': topic_id,
                'slug': slug,
                'posts_count': topic.get('posts_count', 0),
                'views': topic.get('views', 0),
                'likes': topic.get('like_count', 0),
                'reply_count': topic.get('reply_count', 0),
                'category_id': topic.get('category_id'),
                'created_at': topic.get('created_at'),
                'last_posted_at': last_posted_at,
                'bumped_at': topic.get('bumped_at'),
                'archetype': topic.get('archetype'),
                'closed': topic.get('closed', False),
                'pinned': topic.get('pinned', False),
                'visible': topic.get('visible', True),
                'tags': topic.get('tags', [])
            }
            
            # Add user information if available
            posters = topic.get('posters', [])
            if posters:
                original_poster = posters[0] if len(posters) > 0 else {}
                meta.update({
                    'original_poster_id': original_poster.get('user_id'),
                    'poster_count': len(posters),
                    'participant_count': len(set(p.get('user_id') for p in posters if p.get('user_id')))
                })
            
            # Add category information if available
            if 'category_id' in topic:
                meta['category_id'] = topic['category_id']
            
            # Extract excerpt as content if available
            content = topic.get('excerpt', '')
            if not content and topic.get('fancy_title'):
                content = topic['fancy_title']
            
            return RawPost(
                title=title,
                url=url,
                content=content,
                timestamp=timestamp,
                meta=meta
            )
            
        except Exception as e:
            self.logger.error(f"Error processing Polkadot topic: {e}")
            return None
    
    def fetch_raw_data(self) -> List[RawPost]:
        """Fetch raw data from Polkadot forum"""
        topics_data = self._fetch_topic_list()
        
        if not topics_data:
            return []
        
        posts = []
        for topic in topics_data:
            try:
                processed_topic = self._process_topic(topic)
                if processed_topic:
                    posts.append(processed_topic)
            except Exception as e:
                self.logger.warning(f"Error processing topic {topic.get('id', 'unknown')}: {e}")
                continue
        
        self.logger.info(f"Successfully processed {len(posts)} Polkadot forum topics")
        return posts