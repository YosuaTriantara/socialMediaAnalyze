#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Enhanced Configuration Settings - Event and Web3 Focused
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

@dataclass
class FilterConfig:
    """Enhanced content filtering configuration with event focus"""
    enabled: bool = False
    keywords: List[str] = field(default_factory=list)
    mode: str = "inclusive"  # inclusive or exclusive
    match_title_only: bool = False
    case_sensitive: bool = False
    min_keyword_matches: int = 1
    min_score_threshold: float = 1.0  # Minimum relevance score
    
    # Event-specific settings
    prioritize_events: bool = True
    prioritize_web3: bool = True
    prioritize_ai_solutions: bool = True
    
    @classmethod
    def from_env(cls):
        enabled = os.getenv('FILTER_ENABLED', 'true').lower() == 'true'  # Default enabled
        
        # Parse keywords from comma-separated string
        keywords_str = os.getenv('FILTER_KEYWORDS', '')
        custom_keywords = [k.strip() for k in keywords_str.split(',') if k.strip()]
        
        # Add default event and web3 keywords if none provided
        if not custom_keywords and enabled:
            custom_keywords = [
                # Event keywords
                'speaker', 'conference', 'summit', 'meetup', 'workshop', 'webinar',
                'hackathon', 'demo day', 'launch', 'announcement', 'join us',
                # AI keywords
                'ai agent', 'artificial intelligence', 'machine learning', 'automation',
                # Web3 keywords
                'polkadot', 'web3', 'blockchain', 'defi', 'crypto', 'dao',
                # Problem/solution keywords
                'solution', 'problem', 'innovation', 'tool', 'platform'
            ]
        
        return cls(
            enabled=enabled,
            keywords=custom_keywords,
            mode=os.getenv('FILTER_MODE', 'inclusive').lower(),
            match_title_only=os.getenv('FILTER_TITLE_ONLY', 'false').lower() == 'true',
            case_sensitive=os.getenv('FILTER_CASE_SENSITIVE', 'false').lower() == 'true',
            min_keyword_matches=int(os.getenv('FILTER_MIN_MATCHES', '1')),
            min_score_threshold=float(os.getenv('FILTER_MIN_SCORE', '1.0')),
            prioritize_events=os.getenv('FILTER_PRIORITIZE_EVENTS', 'true').lower() == 'true',
            prioritize_web3=os.getenv('FILTER_PRIORITIZE_WEB3', 'true').lower() == 'true',
            prioritize_ai_solutions=os.getenv('FILTER_PRIORITIZE_AI', 'true').lower() == 'true'
        )

@dataclass
class CollectorConfig:
    """Enhanced base configuration for collectors"""
    enabled: bool
    limit: int
    rate_limit_delay: float = 1.0
    max_retries: int = 3
    retry_delay: float = 2.0
    additional_params: Dict[str, Any] = field(default_factory=dict)

@dataclass
class DatabaseConfig:
    """Database configuration"""
    url: str
    service_role_key: str
    
    @classmethod
    def from_env(cls):
        return cls(
            url=os.getenv('SUPABASE_URL', ''),
            service_role_key=os.getenv('SUPABASE_SERVICE_ROLE_KEY', 
                                     os.getenv('SUPABASE_SERVICE_ROLE', ''))  # Fallback key name
        )

@dataclass
class Config:
    """Main configuration class with enhanced features"""
    # Database
    database: DatabaseConfig
    
    # Enhanced filtering
    filter_config: FilterConfig
    
    # Collection settings
    min_posts_per_topic: int
    max_trending_topics: int
    posts_per_source_per_topic: int
    auto_cleanup: bool
    cleanup_old_posts_days: int
    
    # Rate limiting
    api_rate_limit_delay: float
    
    # Logging
    log_level: str
    log_file: str
    
    # Collectors
    hackernews: CollectorConfig
    producthunt: CollectorConfig
    reddit: CollectorConfig
    twitter: CollectorConfig
    polkadot: CollectorConfig

def get_config() -> Config:
    """Get enhanced application configuration from environment variables"""
    
    # Database configuration
    database_config = DatabaseConfig.from_env()
    
    # Enhanced filter configuration
    filter_config = FilterConfig.from_env()
    
    # HackerNews
    hackernews_config = CollectorConfig(
        enabled=os.getenv('HN_ENABLED', '1') == '1',  # Docker format
        limit=int(os.getenv('HN_LIMIT', '50')),
        rate_limit_delay=0.1,  # HN is generally stable
        max_retries=3
    )
    
    # ProductHunt  
    producthunt_config = CollectorConfig(
        enabled=os.getenv('PH_ENABLED', '1') == '1',  # Docker format
        limit=int(os.getenv('PH_LIMIT', '50')),
        rate_limit_delay=1.0,
        max_retries=3,
        additional_params={
            'rss_url': os.getenv('PH_RSS_URL', 'https://www.producthunt.com/feed')
        }
    )
    
    # Reddit
    reddit_config = CollectorConfig(
        enabled=os.getenv('REDDIT_ENABLED', '0') == '1',  # Docker format
        limit=int(os.getenv('REDDIT_LIMIT', '50')),
        rate_limit_delay=2.0,  # Reddit is strict
        max_retries=3,
        additional_params={
            'client_id': os.getenv('REDDIT_CLIENT_ID', ''),
            'client_secret': os.getenv('REDDIT_CLIENT_SECRET', ''),
            'user_agent': os.getenv('REDDIT_USER_AGENT', 'AITrendsBot/1.0'),
            'subreddits': [s.strip() for s in os.getenv('REDDIT_SUBREDDITS', 
                'MachineLearning,artificial,singularity,Futurology,programming,webdev,polkadot,web3,ethereum,defi').split(',') if s.strip()]
        }
    )
    
    # Twitter/X
    twitter_config = CollectorConfig(
        enabled=os.getenv('X_ENABLED', '0') == '1',  # Docker format
        limit=int(os.getenv('X_LIMIT', '100')),
        rate_limit_delay=2.0,
        max_retries=3,
        additional_params={
            'serpapi_key': os.getenv('SERPAPI_KEY', ''),
            'query': os.getenv('X_QUERY', '"ai agents" OR "web3 events" OR "polkadot" lang:en')
        }
    )
    
    # Polkadot
    polkadot_config = CollectorConfig(
        enabled=os.getenv('POLKADOT_ENABLED', '1') == '1',  # Docker format
        limit=int(os.getenv('POLKADOT_LIMIT', '50')),
        rate_limit_delay=1.0,
        max_retries=3,
        additional_params={
            'json_url': os.getenv('POLKADOT_JSON_URL', 'https://forum.polkadot.network/latest.json')
        }
    )
    
    return Config(
        database=database_config,
        filter_config=filter_config,
        min_posts_per_topic=int(os.getenv('MIN_POSTS_PER_TOPIC', '3')),
        max_trending_topics=int(os.getenv('MAX_TRENDING_TOPICS', '10')),
        posts_per_source_per_topic=int(os.getenv('POSTS_PER_SOURCE_PER_TOPIC', '5')),
        auto_cleanup=os.getenv('AUTO_CLEANUP', '1') == '1',  # Docker format
        cleanup_old_posts_days=int(os.getenv('CLEANUP_OLD_POSTS_DAYS', '30')),
        api_rate_limit_delay=float(os.getenv('API_RATE_LIMIT_DELAY', '1.0')),
        log_level=os.getenv('LOG_LEVEL', 'INFO'),
        log_file=os.getenv('LOG_FILE', 'data/logs/collector.log'),
        hackernews=hackernews_config,
        producthunt=producthunt_config,
        reddit=reddit_config,
        twitter=twitter_config,
        polkadot=polkadot_config
    )

def validate_environment() -> bool:
    """Validate required environment variables with enhanced checks"""
    required_vars = [
        'SUPABASE_URL',
    ]
    
    # Check for either service role key format
    service_role_keys = ['SUPABASE_SERVICE_ROLE_KEY', 'SUPABASE_SERVICE_ROLE']
    has_service_key = any(os.getenv(key) for key in service_role_keys)
    
    missing_vars = []
    for var in required_vars:
        if not os.getenv(var):
            missing_vars.append(var)
    
    if not has_service_key:
        missing_vars.append('SUPABASE_SERVICE_ROLE_KEY or SUPABASE_SERVICE_ROLE')
    
    if missing_vars:
        print(f"Missing required environment variables: {missing_vars}")
        return False
    
    # Validate enhanced filter configuration
    config = get_config()
    if config.filter_config.enabled:
        if not config.filter_config.keywords:
            print("Warning: Filter enabled but using default keywords")
        
        if config.filter_config.mode not in ['inclusive', 'exclusive']:
            print("Warning: Filter mode must be 'inclusive' or 'exclusive'")
            return False
        
        if config.filter_config.min_score_threshold < 0:
            print("Warning: Min score threshold should be >= 0")
            return False
    
    # Check collector-specific requirements
    warnings = []
    
    if config.reddit.enabled:
        reddit_params = config.reddit.additional_params
        if not reddit_params.get('client_id') or not reddit_params.get('client_secret'):
            warnings.append("Reddit enabled but credentials missing")
    
    if config.twitter.enabled:
        if not config.twitter.additional_params.get('serpapi_key'):
            warnings.append("Twitter enabled but SERPAPI_KEY missing")
    
    for warning in warnings:
        print(f"Warning: {warning}")
    
    return True

def get_debug_config_info() -> Dict[str, Any]:
    """Get configuration information for debugging"""
    config = get_config()
    
    return {
        'database': {
            'url_set': bool(config.database.url),
            'service_key_set': bool(config.database.service_role_key)
        },
        'filtering': {
            'enabled': config.filter_config.enabled,
            'mode': config.filter_config.mode,
            'keyword_count': len(config.filter_config.keywords),
            'sample_keywords': config.filter_config.keywords[:5],
            'min_score_threshold': config.filter_config.min_score_threshold
        },
        'collectors': {
            name: {
                'enabled': collector_config.enabled,
                'limit': collector_config.limit,
                'has_additional_params': bool(collector_config.additional_params)
            }
            for name, collector_config in [
                ('hackernews', config.hackernews),
                ('producthunt', config.producthunt),
                ('reddit', config.reddit),
                ('twitter', config.twitter),
                ('polkadot', config.polkadot)
            ]
        }
    }