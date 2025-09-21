#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI Trends Collector - Main Application
Unified system for collecting and analyzing trending AI content
"""

import sys
import time
import datetime as dt
import traceback
import argparse
import json
from pathlib import Path
from typing import List, Dict, Any

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Core imports
from config.settings import get_config, validate_environment
from src.utils.logging import setup_logging, get_logger
from src.database.manager import DatabaseManager
from src.collectors import get_collectors
from src.processing.preprocessor import DataPreprocessor
from src.processing.analyzer import TrendingAnalyzer

class AITrendsCollector:
    """Main application class"""
    
    def __init__(self):
        # Load and validate configuration
        if not validate_environment():
            sys.exit(1)
        
        self.config = get_config()
        
        # Setup logging
        self.logger = setup_logging(
            level=self.config.log_level,
            log_file=self.config.log_file
        )
        
        # Initialize components
        self.db = DatabaseManager(self.config.database)
        self.preprocessor = DataPreprocessor()
        self.analyzer = TrendingAnalyzer(
            min_posts_per_topic=self.config.min_posts_per_topic,
            max_topics=self.config.max_trending_topics,
            keyword_min_frequency=2
        )
        
        self.logger.info("AI Trends Collector initialized")
    
    def collect_all_data(self) -> List[Any]:
        """Collect data from all enabled sources"""
        collectors = get_collectors()
        
        if not collectors:
            self.logger.warning("No collectors available")
            return []
        
        all_posts = []
        
        for collector in collectors:
            try:
                self.logger.info(f"Starting collection from {collector.source_name}")
                posts = collector.collect()
                all_posts.extend(posts)
                
                # Rate limiting between sources
                time.sleep(self.config.api_rate_limit_delay)
                
            except Exception as e:
                self.logger.error(f"Collection failed for {collector.source_name}: {e}")
                traceback.print_exc()
                continue
        
        self.logger.info(f"Total posts collected: {len(all_posts)}")
        return all_posts
    
    def run_full_cycle(self, dry_run: bool = False) -> Dict[str, Any]:
        """Run complete collection and analysis cycle"""
        start_time = time.time()
        
        cycle_result = {
            'timestamp': dt.datetime.now(dt.timezone.utc).isoformat(),
            'status': 'started',
            'raw_posts_collected': 0,
            'processed_posts': 0,
            'trending_topics_found': 0,
            'trending_posts_saved': 0,
            'duration_seconds': 0.0,
            'errors': []
        }
        
        try:
            self.logger.info("="*60)
            self.logger.info("STARTING AI TRENDS COLLECTION CYCLE")
            self.logger.info("="*60)
            
            # Step 1: Collect raw data
            self.logger.info("Step 1: Collecting data from all sources...")
            raw_posts = self.collect_all_data()
            cycle_result['raw_posts_collected'] = len(raw_posts)
            
            if not raw_posts:
                cycle_result['status'] = 'no_data'
                cycle_result['message'] = 'No posts collected from any source'
                return cycle_result
            
            # Step 2: Preprocess posts
            self.logger.info("Step 2: Preprocessing posts...")
            processed_posts = self.preprocessor.preprocess_batch(raw_posts)
            cycle_result['processed_posts'] = len(processed_posts)
            
            if not processed_posts:
                cycle_result['status'] = 'no_processed_posts'
                cycle_result['message'] = 'No posts survived preprocessing'
                return cycle_result
            
            # Step 3: Analyze for trending topics (per source)
            self.logger.info("Step 3: Analyzing for trending topics per source...")
            topics_per_source = self.analyzer.analyze_trending_per_source(
                processed_posts,
                top_k_per_source=getattr(self.config, "topics_per_source", 3)
            )
            total_topics = sum(len(v) for v in topics_per_source.values())
            cycle_result['trending_topics_found'] = total_topics
            all_topics = [t for topics in topics_per_source.values() for t in topics]

            # Step 4: Prepare and save per-source trending posts
            if total_topics > 0 and not dry_run:
                self.logger.info("Step 4: Saving per-source trending posts to database...")
                trending_posts_db = self._prepare_per_source_trending_posts_for_db(topics_per_source)

                if trending_posts_db:
                    saved_count = self.db.upsert_posts(trending_posts_db)
                    cycle_result['trending_posts_saved'] = saved_count

            
            # Step 5: Save analysis summary
            self.logger.info("Step 5: Saving analysis summary...")
            self._save_per_source_summary(topics_per_source, cycle_result, dry_run)

            # Step 6: Optional cleanup
            if self.config.auto_cleanup and not dry_run:
                self.logger.info("Step 6: Cleaning up old posts...")
                deleted_count = self.db.cleanup_old_posts(self.config.cleanup_old_posts_days)
                cycle_result['old_posts_cleaned'] = deleted_count
            
            # Success
            cycle_result['status'] = 'success'
            cycle_result['duration_seconds'] = time.time() - start_time
            
            self.logger.info("="*60)
            self.logger.info("COLLECTION CYCLE COMPLETED SUCCESSFULLY")
            self.logger.info("="*60)
            self._log_cycle_summary(cycle_result, all_topics)
            
            return cycle_result
            
        except Exception as e:
            error_msg = f"Cycle failed: {str(e)}"
            cycle_result['status'] = 'error'
            cycle_result['error'] = error_msg
            cycle_result['duration_seconds'] = time.time() - start_time
            
            self.logger.error(error_msg)
            traceback.print_exc()
            
            return cycle_result
    
    def _save_per_source_summary(self, topics_per_source: dict, cycle_result, dry_run=False, suffix=''):
        try:
            summary = {
                'mode': 'per_source',
                'cycle_info': cycle_result,
                'config': {
                    'min_posts_per_topic': self.config.min_posts_per_topic,
                    'max_trending_topics': self.config.max_trending_topics,
                    'posts_per_source_per_topic': self.config.posts_per_source_per_topic,
                    'topics_per_source': getattr(self.config, 'topics_per_source', 3),
                },
                'sources': {}
            }

            for src, topics in topics_per_source.items():
                summary['sources'][src] = {
                    'topic_count': len(topics),
                    'topics': [t.to_dict() for t in topics]
                }

            Path('data/exports').mkdir(parents=True, exist_ok=True)
            filename = f"data/exports/trending_analysis_per_source{suffix}_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

            if not dry_run or suffix:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(summary, f, indent=2, ensure_ascii=False)
                self.logger.info(f"Per-source analysis summary saved to {filename}")
        except Exception as e:
            self.logger.error(f"Error saving per-source analysis summary: {e}")

    
    def run_analysis_only(self, hours_back: int = 24) -> Dict[str, Any]:
        """Run analysis on existing data in database"""
        try:
            self.logger.info(f"Running analysis on posts from last {hours_back} hours")
            
            # Get recent posts from database
            recent_posts = self.db.get_recent_posts(hours_back)
            
            if not recent_posts:
                return {
                    'status': 'no_data',
                    'message': f'No recent posts found in database from last {hours_back} hours'
                }
            
            # Convert database format to our processing format
            processed_posts = []
            for db_post in recent_posts:
                try:
                    processed_post = self._convert_db_post_to_processed(db_post)
                    if processed_post:
                        processed_posts.append(processed_post)
                except Exception as e:
                    self.logger.warning(f"Error converting database post: {e}")
                    continue
            
            if not processed_posts:
                return {
                    'status': 'no_processable_data',
                    'message': 'No posts could be converted for analysis'
                }
            
            # Analyze trending topics
            analysis_result = self.analyzer.analyze_trending_topics(processed_posts)
            
            # Save reanalysis summary
            if analysis_result.trending_topics:
                self._save_analysis_summary(analysis_result, {}, dry_run=True, suffix='_reanalysis')
            
            return {
                'status': 'success',
                'posts_analyzed': len(processed_posts),
                'trending_topics_found': len(analysis_result.trending_topics),
                'analysis_summary': analysis_result.get_summary(),
                'topics': [topic.to_dict() for topic in analysis_result.trending_topics]
            }
            
        except Exception as e:
            self.logger.error(f"Analysis failed: {e}")
            traceback.print_exc()
            return {'status': 'error', 'error': str(e)}
    
    def _prepare_trending_posts_for_db(self, trending_topics) -> List[Dict[str, Any]]:
        """Prepare trending posts for database storage"""
        trending_posts_db = []
        
        for topic in trending_topics:
            # Get top posts per source for this topic
            top_posts = topic.get_top_posts_per_source(self.config.posts_per_source_per_topic)
            
            for post in top_posts:
                db_post = post.to_db_format()
                
                # Add trending-specific metadata
                db_post['meta'].update({
                    'is_trending': True,
                    'trending_topic': topic.name,
                    'trending_score': topic.score,
                    'trending_keywords': topic.keywords,
                    'topic_post_count': topic.post_count,
                    'topic_sources': list(topic.sources)
                })
                
                trending_posts_db.append(db_post)
        
        # Remove duplicates by URL
        seen_urls = set()
        unique_posts = []
        
        for post in trending_posts_db:
            if post['url'] not in seen_urls:
                seen_urls.add(post['url'])
                unique_posts.append(post)
        
        self.logger.info(f"Prepared {len(unique_posts)} unique trending posts for database")
        return unique_posts
    
    def _convert_db_post_to_processed(self, db_post):
        """Convert database post back to ProcessedPost for reanalysis"""
        from src.processing.models import ProcessedPost
        
        meta = db_post.get('meta', {})
        
        return ProcessedPost(
            source=db_post['source'],
            title=db_post['title'],
            url=db_post['url'],
            content=db_post.get('content', ''),
            timestamp=db_post['ts'],
            raw_meta=meta,
            engagement_score=meta.get('engagement_score', 0.0),
            keywords=meta.get('keywords', []),
            entities=meta.get('entities', []),
            recency_score=meta.get('recency_score', 0.0),
            priority_score=meta.get('priority_score', 0.0)
        )

    def _prepare_per_source_trending_posts_for_db(
        self,
        per_source_topics: dict[str, list]
    ) -> List[Dict[str, Any]]:
        """
        Build rows for ai_trends from per-source topics:
        { "producthunt": [TrendingTopic,...], "polkadot": [...], ... }
        """
        rows: List[Dict[str, Any]] = []

        for src, topics in per_source_topics.items():
            for topic in topics:
                # top-N post per topic per source
                top_posts = topic.get_top_posts_per_source(
                    self.config.posts_per_source_per_topic
                )

                # get_top_posts_per_source() returns a list already filtered per source,
                # but if yours returns dict per source, adapt:
                if isinstance(top_posts, dict):
                    # e.g. {"producthunt":[ProcessedPost,...]}
                    posts_iter = top_posts.get(src, [])
                else:
                    posts_iter = top_posts

                # sort & cap
                posts_sorted = sorted(
                    posts_iter,
                    key=lambda p: (p.priority_score, p.engagement_score),
                    reverse=True
                )[: self.config.posts_per_source_per_topic]

                for p in posts_sorted:
                    title   = (p.title or "(no title)")[:500]
                    content = (p.content or "")[:5000]

                    meta = {
                        "mode": "per_source",
                        "topic": topic.name,                      # e.g. "producthunt: Notion Calendar"
                        "signature": topic.keywords,              # supporting tags
                        "topic_score": round(topic.score, 3),
                        "post_priority": round(p.priority_score, 3),
                        "post_recency": round(p.recency_score, 3),
                        "post_engagement": round(p.engagement_score, 3),
                        "sources_in_topic": sorted(list(topic.sources)),
                    }

                    rows.append({
                        "source": p.source,        # keep original source
                        "title": title,
                        "url": p.url,
                        "content": content,
                        "ts": p.timestamp,
                        "meta": meta,              # jsonb-safe dict
                    })

        # de-dup by URL
        seen = set()
        uniq = []
        for r in rows:
            if r["url"] in seen:
                continue
            seen.add(r["url"])
            uniq.append(r)

        self.logger.info(f"Prepared {len(uniq)} rows (per-source) to upsert")
        return uniq

    def _save_analysis_summary(self, analysis_result, cycle_result, dry_run=False, suffix=''):
        """Save analysis summary to file"""
        try:
            summary_data = {
                'analysis': analysis_result.get_summary(),
                'trending_topics': [topic.to_dict() for topic in analysis_result.trending_topics],
                'cycle_info': cycle_result,
                'config': {
                    'min_posts_per_topic': self.config.min_posts_per_topic,
                    'max_trending_topics': self.config.max_trending_topics,
                    'posts_per_source_per_topic': self.config.posts_per_source_per_topic,
                }
            }
            
            # Create data directory
            Path('data/exports').mkdir(parents=True, exist_ok=True)
            
            filename = f"data/exports/trending_analysis{suffix}_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            
            if not dry_run or suffix:  # Always save reanalysis
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(summary_data, f, indent=2, ensure_ascii=False)
                
                self.logger.info(f"Analysis summary saved to {filename}")
        
        except Exception as e:
            self.logger.error(f"Error saving analysis summary: {e}")
    
    def _log_cycle_summary(self, cycle_result, trending_topics):
        """Log cycle summary"""
        self.logger.info(f"Duration: {cycle_result['duration_seconds']:.2f} seconds")
        self.logger.info(f"Raw posts collected: {cycle_result['raw_posts_collected']}")
        self.logger.info(f"Processed posts: {cycle_result['processed_posts']}")
        self.logger.info(f"Trending topics found: {cycle_result['trending_topics_found']}")
        self.logger.info(f"Trending posts saved: {cycle_result.get('trending_posts_saved', 0)}")
        
        if trending_topics:
            self.logger.info("\nTrending Topics:")
            for i, topic in enumerate(trending_topics, 1):
                sources = ', '.join(sorted(topic.sources))
                self.logger.info(f"  {i}. {topic.name}")
                self.logger.info(f"     Score: {topic.score:.2f} | Posts: {topic.post_count} | Sources: {sources}")

def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='AI Trends Collector')
    parser.add_argument('--mode', choices=['collect', 'analyze'], default='collect',
                       help='Mode: collect (full cycle) or analyze (existing data)')
    parser.add_argument('--hours', type=int, default=24,
                       help='Hours back for analysis mode (default: 24)')
    parser.add_argument('--dry-run', action='store_true',
                       help='Dry run mode (no database writes)')
    parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       help='Override log level')
    
    args = parser.parse_args()
    
    try:
        collector = AITrendsCollector()
        
        # Override log level if specified
        if args.log_level:
            collector.logger.setLevel(args.log_level)
        
        if args.mode == 'collect':
            result = collector.run_full_cycle(dry_run=args.dry_run)
        else:
            result = collector.run_analysis_only(args.hours)
        
        # Print final status
        print(f"\nFinal Status: {result['status']}")
        
        if result['status'] == 'error':
            print(f"Error: {result.get('error', 'Unknown error')}")
            sys.exit(1)
        elif result['status'] == 'success':
            if args.mode == 'collect':
                print(f"Collected {result.get('raw_posts_collected', 0)} posts")
                print(f"Found {result.get('trending_topics_found', 0)} trending topics")
                if not args.dry_run:
                    print(f"Saved {result.get('trending_posts_saved', 0)} trending posts to database")
            else:
                print(f"Analyzed {result.get('posts_analyzed', 0)} posts")
                print(f"Found {result.get('trending_topics_found', 0)} trending topics")
        
    except KeyboardInterrupt:
        print("\nInterrupted by user")
    except Exception as e:
        print(f"Fatal error: {e}")
        traceback.print_exc()
        sys.exit(1)

if __name__ == '__main__':
    main()