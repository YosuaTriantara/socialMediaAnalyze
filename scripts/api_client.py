#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI Trends Collector API Client
Command-line client for interacting with the API server
"""

import argparse
import requests
import json
import time
import sys
from typing import Dict, Any, Optional

class APIClient:
    """Client for AI Trends Collector API"""
    
    def __init__(self, base_url: str, api_token: Optional[str] = None):
        self.base_url = base_url.rstrip('/')
        self.headers = {'Content-Type': 'application/json'}
        
        if api_token:
            self.headers['Authorization'] = f'Bearer {api_token}'
        
        self.session = requests.Session()
        self.session.headers.update(self.headers)
    
    def health_check(self) -> Dict[str, Any]:
        """Check API health"""
        response = self.session.get(f'{self.base_url}/health')
        response.raise_for_status()
        return response.json()
    
    def get_stats(self) -> Dict[str, Any]:
        """Get system statistics"""
        response = self.session.get(f'{self.base_url}/stats')
        response.raise_for_status()
        return response.json()
    
    def trigger_job(self, mode: str = 'collect', dry_run: bool = False, 
                   hours_back: int = 24, force: bool = False) -> Dict[str, Any]:
        """Trigger a new job"""
        data = {
            'mode': mode,
            'dry_run': dry_run,
            'hours_back': hours_back,
            'force': force
        }
        
        response = self.session.post(f'{self.base_url}/jobs/trigger', json=data)
        response.raise_for_status()
        return response.json()
    
    def get_job_status(self, job_id: str) -> Dict[str, Any]:
        """Get job status"""
        response = self.session.get(f'{self.base_url}/jobs/{job_id}')
        response.raise_for_status()
        return response.json()
    
    def list_jobs(self, limit: int = 10, status: Optional[str] = None) -> Dict[str, Any]:
        """List recent jobs"""
        params = {'limit': limit}
        if status:
            params['status'] = status
        
        response = self.session.get(f'{self.base_url}/jobs', params=params)
        response.raise_for_status()
        return response.json()
    
    def wait_for_job(self, job_id: str, timeout: int = 300, poll_interval: int = 5) -> Dict[str, Any]:
        """Wait for job completion"""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            status = self.get_job_status(job_id)
            
            if status['status'] in ['completed', 'failed', 'cancelled']:
                return status
            
            print(f"Job {job_id} status: {status['status']}, waiting {poll_interval}s...")
            time.sleep(poll_interval)
        
        raise TimeoutError(f"Job {job_id} did not complete within {timeout} seconds")
    
    def trigger_and_wait(self, mode: str = 'collect', dry_run: bool = False,
                        hours_back: int = 24, force: bool = False,
                        timeout: int = 300) -> Dict[str, Any]:
        """Trigger job and wait for completion"""
        # Trigger job
        job_response = self.trigger_job(mode, dry_run, hours_back, force)
        job_id = job_response['job_id']
        
        print(f"Started job {job_id} in {mode} mode")
        
        # Wait for completion
        final_status = self.wait_for_job(job_id, timeout)
        
        return final_status

def format_output(data: Dict[str, Any], format_type: str = 'json') -> str:
    """Format output data"""
    if format_type == 'json':
        return json.dumps(data, indent=2, ensure_ascii=False)
    elif format_type == 'summary':
        if 'result' in data and data['result']:
            result = data['result']
            lines = [
                f"Job ID: {data['job_id']}",
                f"Status: {data['status']}",
                f"Mode: {data['mode']}",
                f"Duration: {data.get('duration_seconds', 0):.2f}s",
            ]
            
            if result.get('status') == 'success':
                lines.extend([
                    f"Posts Collected: {result.get('raw_posts_collected', 0)}",
                    f"Posts Processed: {result.get('processed_posts', 0)}",
                    f"Trending Topics: {result.get('trending_topics_found', 0)}",
                    f"Posts Saved: {result.get('trending_posts_saved', 0)}"
                ])
            elif 'error' in result:
                lines.append(f"Error: {result['error']}")
            
            return '\n'.join(lines)
        else:
            return f"Job {data['job_id']}: {data['status']}"
    
    return str(data)

def main():
    parser = argparse.ArgumentParser(description='AI Trends Collector API Client')
    
    # Global options
    parser.add_argument('--url', default='http://localhost:8000', 
                       help='API base URL')
    parser.add_argument('--token', help='API token')
    parser.add_argument('--format', choices=['json', 'summary'], default='summary',
                       help='Output format')
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Health command
    health_parser = subparsers.add_parser('health', help='Check API health')
    
    # Stats command
    stats_parser = subparsers.add_parser('stats', help='Get system statistics')
    
    # Trigger command
    trigger_parser = subparsers.add_parser('trigger', help='Trigger a new job')
    trigger_parser.add_argument('--mode', choices=['collect', 'analyze'], 
                               default='collect', help='Job mode')
    trigger_parser.add_argument('--dry-run', action='store_true', 
                               help='Dry run mode')
    trigger_parser.add_argument('--hours-back', type=int, default=24,
                               help='Hours back for analyze mode')
    trigger_parser.add_argument('--force', action='store_true',
                               help='Force start even if another job is running')
    trigger_parser.add_argument('--wait', action='store_true',
                               help='Wait for job completion')
    trigger_parser.add_argument('--timeout', type=int, default=300,
                               help='Timeout for waiting (seconds)')
    
    # Status command
    status_parser = subparsers.add_parser('status', help='Get job status')
    status_parser.add_argument('job_id', help='Job ID')
    
    # List command
    list_parser = subparsers.add_parser('list', help='List recent jobs')
    list_parser.add_argument('--limit', type=int, default=10, 
                            help='Maximum number of jobs to list')
    list_parser.add_argument('--status', help='Filter by status')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Create client
    client = APIClient(args.url, args.token)
    
    try:
        if args.command == 'health':
            data = client.health_check()
            print(format_output(data, args.format))
            
        elif args.command == 'stats':
            data = client.get_stats()
            print(format_output(data, args.format))
            
        elif args.command == 'trigger':
            if args.wait:
                data = client.trigger_and_wait(
                    mode=args.mode,
                    dry_run=args.dry_run,
                    hours_back=args.hours_back,
                    force=args.force,
                    timeout=args.timeout
                )
            else:
                data = client.trigger_job(
                    mode=args.mode,
                    dry_run=args.dry_run,
                    hours_back=args.hours_back,
                    force=args.force
                )
            print(format_output(data, args.format))
            
        elif args.command == 'status':
            data = client.get_job_status(args.job_id)
            print(format_output(data, args.format))
            
        elif args.command == 'list':
            data = client.list_jobs(limit=args.limit, status=args.status)
            print(format_output(data, args.format))
    
    except requests.exceptions.HTTPError as e:
        print(f"HTTP Error: {e}")
        if e.response.text:
            try:
                error_data = e.response.json()
                print(f"Error details: {error_data.get('detail', 'Unknown error')}")
            except:
                print(f"Response: {e.response.text}")
        sys.exit(1)
    
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()