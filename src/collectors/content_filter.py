#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Enhanced Content Filter Mixin - Updated for Events & Web3
Provides advanced keyword filtering with event-specific patterns
"""

import re
from typing import List, Any, Dict, Set
from dataclasses import dataclass

@dataclass
class KeywordGroup:
    """Represents a group of related keywords"""
    name: str
    keywords: List[str]
    weight: float = 1.0
    required: bool = False

class EnhancedContentFilterMixin:
    """Enhanced mixin with event and web3 specific filtering capabilities"""

    def __init__(self, filter_config, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        self.filter_config = filter_config
        self._compiled_patterns = None
        self._keyword_groups = None
        
        if getattr(self.filter_config, "enabled", False):
            self._prepare_enhanced_filter_patterns()
            if hasattr(self, "logger"):
                self.logger.info(
                    f"Enhanced content filter enabled: {self.filter_config.mode} mode with "
                    f"{len(self.filter_config.keywords)} keywords"
                )
    
    def _get_default_keyword_groups(self) -> List[KeywordGroup]:
        """Define default keyword groups for events and web3"""
        return [
            KeywordGroup(
                name="events_speakers",
                keywords=[
                    "speaker", "speakers", "keynote", "presenter", "talk", "conference",
                    "summit", "meetup", "workshop", "webinar", "panel", "discussion",
                    "artist", "musician", "performer", "creator", "founder", "CEO"
                ],
                weight=2.0
            ),
            KeywordGroup(
                name="events_invitations",
                keywords=[
                    "join us", "register", "sign up", "invitation", "invite", "rsvp",
                    "tickets", "free", "attend", "participate", "coming soon",
                    "save the date", "limited seats", "early bird"
                ],
                weight=1.8
            ),
            KeywordGroup(
                name="events_types",
                keywords=[
                    "hackathon", "bootcamp", "masterclass", "demo day", "pitch",
                    "networking", "launch", "release", "announcement", "reveal",
                    "showcase", "exhibition", "festival", "concert", "performance"
                ],
                weight=1.5
            ),
            KeywordGroup(
                name="ai_solutions",
                keywords=[
                    "ai agent", "ai agents", "artificial intelligence", "machine learning",
                    "automation", "chatbot", "llm", "gpt", "neural network",
                    "deep learning", "computer vision", "nlp", "generative ai"
                ],
                weight=2.2
            ),
            KeywordGroup(
                name="digital_problems",
                keywords=[
                    "problem", "solution", "challenge", "issue", "bug", "fix",
                    "improvement", "optimization", "efficiency", "productivity",
                    "innovation", "breakthrough", "tool", "platform", "framework"
                ],
                weight=1.3
            ),
            KeywordGroup(
                name="web3_polkadot",
                keywords=[
                    "polkadot", "dot", "kusama", "substrate", "parachain",
                    "web3", "blockchain", "crypto", "defi", "nft", "dao",
                    "smart contract", "dapp", "decentralized", "token"
                ],
                weight=2.5
            ),
            KeywordGroup(
                name="event_formats",
                keywords=[
                    "online", "virtual", "in-person", "hybrid", "live", "streaming",
                    "zoom", "discord", "twitter space", "clubhouse", "ama",
                    "q&a", "interactive", "hands-on"
                ],
                weight=1.2
            )
        ]
    
    def _prepare_enhanced_filter_patterns(self):
        """Prepare enhanced filtering patterns with keyword groups"""
        self._keyword_groups = self._get_default_keyword_groups()
        
        # Add custom keywords to appropriate groups
        custom_keywords = getattr(self.filter_config, "keywords", [])
        if custom_keywords:
            custom_group = KeywordGroup(
                name="custom",
                keywords=custom_keywords,
                weight=1.5
            )
            self._keyword_groups.append(custom_group)
        
        # Compile all patterns
        self._compiled_patterns = {}
        
        for group in self._keyword_groups:
            group_patterns = []
            for keyword in group.keywords:
                if not keyword or not keyword.strip():
                    continue
                    
                flags = 0 if getattr(self.filter_config, "case_sensitive", False) else re.IGNORECASE
                escaped = re.escape(keyword.strip())
                
                # Create multiple pattern variations
                patterns = [
                    rf"\b{escaped}\b",  # Exact word boundary
                    rf"{escaped}",      # Partial match for compound words
                ]
                
                # Add plural/singular variations for common terms
                if keyword.endswith('s') and len(keyword) > 3:
                    singular = keyword[:-1]
                    patterns.append(rf"\b{re.escape(singular)}\b")
                elif not keyword.endswith('s'):
                    plural = keyword + 's'
                    patterns.append(rf"\b{re.escape(plural)}\b")
                
                for pattern_str in patterns:
                    try:
                        pattern = re.compile(pattern_str, flags)
                        group_patterns.append((keyword, pattern))
                    except re.error as e:
                        if hasattr(self, "logger"):
                            self.logger.warning(f"Invalid regex pattern for keyword '{keyword}': {e}")
            
            self._compiled_patterns[group.name] = {
                'patterns': group_patterns,
                'weight': group.weight,
                'required': group.required
            }
    
    def _extract_text_content(self, post) -> str:
        """Enhanced text extraction with title emphasis"""
        title = content = ""
        
        if isinstance(post, dict):
            title = post.get("title", "") or ""
            if not getattr(self.filter_config, "match_title_only", False):
                content = post.get("content", "") or ""
                # Also check description, summary, excerpt fields
                content += " " + (post.get("description", "") or "")
                content += " " + (post.get("summary", "") or "")
                content += " " + (post.get("excerpt", "") or "")
        elif hasattr(post, "__dict__"):
            title = getattr(post, "title", "") or ""
            if not getattr(self.filter_config, "match_title_only", False):
                content = getattr(post, "content", "") or ""
        else:
            title = str(post)
        
        # Emphasize title content by duplicating it
        text_parts = []
        if title:
            text_parts.append(title)
            text_parts.append(title)  # Double weight for title
        if content:
            text_parts.append(content)
        
        return " ".join(text_parts).lower()
    
    def _calculate_content_score(self, text: str) -> Dict[str, Any]:
        """Calculate content relevance score based on keyword groups"""
        if not text or not self._compiled_patterns:
            return {"total_score": 0, "group_scores": {}, "matched_keywords": set()}
        
        group_scores = {}
        all_matched_keywords = set()
        total_score = 0
        
        for group_name, group_info in self._compiled_patterns.items():
            group_matches = set()
            group_score = 0
            
            for keyword, pattern in group_info['patterns']:
                matches = pattern.findall(text)
                if matches:
                    group_matches.add(keyword.lower())
                    # Score based on frequency and position
                    match_count = len(matches)
                    keyword_score = min(match_count * 0.5, 2.0)  # Cap individual keyword score
                    group_score += keyword_score
            
            if group_matches:
                # Apply group weight
                weighted_score = group_score * group_info['weight']
                group_scores[group_name] = {
                    'score': weighted_score,
                    'matches': list(group_matches),
                    'match_count': len(group_matches)
                }
                total_score += weighted_score
                all_matched_keywords.update(group_matches)
        
        return {
            "total_score": total_score,
            "group_scores": group_scores,
            "matched_keywords": all_matched_keywords
        }
    
    def should_include_post(self, post) -> bool:
        """Enhanced inclusion logic with scoring"""
        if not getattr(self.filter_config, "enabled", False):
            return True
        
        if not self._compiled_patterns:
            return True
        
        text = self._extract_text_content(post)
        if not text:
            return True
        
        score_info = self._calculate_content_score(text)
        total_score = score_info["total_score"]
        group_scores = score_info["group_scores"]
        
        # Enhanced inclusion logic
        if self.filter_config.mode == "inclusive":
            # Require minimum score threshold
            min_score = getattr(self.filter_config, "min_score_threshold", 1.0)
            
            # Check for required groups
            required_groups_met = True
            for group_name, group_info in self._compiled_patterns.items():
                if group_info.get('required', False):
                    if group_name not in group_scores:
                        required_groups_met = False
                        break
            
            # Must meet score threshold AND required groups
            return total_score >= min_score and required_groups_met
        
        else:  # exclusive mode
            # Exclude if any matches found
            return total_score == 0
    
    def filter_posts_with_scores(self, posts: List[Any]) -> List[Dict[str, Any]]:
        """Filter posts and return with relevance scores"""
        if not getattr(self.filter_config, "enabled", False):
            return [{"post": post, "score": 0, "matches": []} for post in posts]
        
        scored_posts = []
        for post in posts:
            text = self._extract_text_content(post)
            score_info = self._calculate_content_score(text)
            
            if self.should_include_post(post):
                scored_posts.append({
                    "post": post,
                    "relevance_score": score_info["total_score"],
                    "group_scores": score_info["group_scores"],
                    "matched_keywords": list(score_info["matched_keywords"])
                })
        
        # Sort by relevance score
        scored_posts.sort(key=lambda x: x["relevance_score"], reverse=True)
        
        if hasattr(self, "logger") and posts:
            original_count = len(posts)
            filtered_count = len(scored_posts)
            filter_rate = (original_count - filtered_count) / original_count * 100
            
            avg_score = sum(sp["relevance_score"] for sp in scored_posts) / len(scored_posts) if scored_posts else 0
            
            self.logger.info(
                f"Enhanced filter: {filtered_count}/{original_count} posts kept "
                f"({filter_rate:.1f}% filtered), avg score: {avg_score:.2f}"
            )
        
        return scored_posts
    
    def filter_posts(self, posts: List[Any]) -> List[Any]:
        """Standard filter interface - returns just the posts"""
        scored_posts = self.filter_posts_with_scores(posts)
        return [sp["post"] for sp in scored_posts]
    
    def get_enhanced_filter_stats(self, posts: List[Any]) -> Dict[str, Any]:
        """Get detailed filter statistics"""
        if not getattr(self.filter_config, "enabled", False):
            return {"filter_enabled": False}
        
        scored_posts = self.filter_posts_with_scores(posts)
        total_posts = len(posts)
        kept_posts = len(scored_posts)
        
        # Aggregate keyword statistics
        keyword_stats = {}
        group_stats = {}
        
        for scored_post in scored_posts:
            for keyword in scored_post["matched_keywords"]:
                keyword_stats[keyword] = keyword_stats.get(keyword, 0) + 1
            
            for group_name, group_data in scored_post["group_scores"].items():
                if group_name not in group_stats:
                    group_stats[group_name] = {"posts": 0, "total_score": 0}
                group_stats[group_name]["posts"] += 1
                group_stats[group_name]["total_score"] += group_data["score"]
        
        # Calculate average scores per group
        for group_name in group_stats:
            if group_stats[group_name]["posts"] > 0:
                group_stats[group_name]["avg_score"] = (
                    group_stats[group_name]["total_score"] / group_stats[group_name]["posts"]
                )
        
        return {
            "filter_enabled": True,
            "filter_mode": self.filter_config.mode,
            "total_posts": total_posts,
            "included_posts": kept_posts,
            "excluded_posts": total_posts - kept_posts,
            "filter_rate": (total_posts - kept_posts) / total_posts * 100 if total_posts else 0,
            "avg_relevance_score": sum(sp["relevance_score"] for sp in scored_posts) / len(scored_posts) if scored_posts else 0,
            "keyword_matches": keyword_stats,
            "group_statistics": group_stats,
            "top_scored_posts": [
                {
                    "title": getattr(sp["post"], "title", str(sp["post"])[:100]),
                    "score": sp["relevance_score"],
                    "keywords": sp["matched_keywords"][:5]  # Top 5 keywords
                }
                for sp in scored_posts[:5]  # Top 5 posts
            ]
        }