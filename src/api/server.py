#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI Trends Collector API Server
FastAPI server for triggering scraping jobs and monitoring status
"""

import os
import sys
import asyncio
import datetime as dt
from typing import Dict, Any, List, Optional
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import uvicorn

from config.settings import get_config, validate_environment
from src.utils.logging import setup_logging, get_logger
from src.main import AITrendsCollector

# Security
security = HTTPBearer(auto_error=False)

# Global state
app_state = {
    'jobs': {},  # Store job status
    'job_counter': 0,
    'collector': None,
    'config': None
}

class JobRequest(BaseModel):
    """Job request model"""
    mode: str = Field(default="collect", description="Mode: collect or analyze")
    dry_run: bool = Field(default=False, description="Dry run mode")
    hours_back: int = Field(default=24, description="Hours back for analyze mode")
    force: bool = Field(default=False, description="Force run even if another job is running")

class JobResponse(BaseModel):
    """Job response model"""
    job_id: str
    status: str
    message: str
    started_at: str
    estimated_duration: Optional[str] = None

class JobStatus(BaseModel):
    """Job status model"""
    job_id: str
    status: str
    mode: str
    started_at: str
    completed_at: Optional[str] = None
    duration_seconds: Optional[float] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    logs: List[str] = Field(default_factory=list)

# Initialize FastAPI app
app = FastAPI(
    title="AI Trends Collector API",
    description="API for triggering and monitoring AI trends collection jobs",
    version="1.0.0"
)

def verify_token(credentials: HTTPAuthorizationCredentials = Security(security)):
    """Verify API token if configured"""
    api_token = os.getenv('API_TOKEN')
    
    if api_token:
        if not credentials or credentials.credentials != api_token:
            raise HTTPException(
                status_code=401,
                detail="Invalid or missing API token"
            )
    
    return True

@app.on_event("startup")
async def startup_event():
    """Initialize application on startup"""
    try:
        # Validate environment
        if not validate_environment():
            raise RuntimeError("Environment validation failed")
        
        # Load configuration
        config = get_config()
        app_state['config'] = config
        
        # Setup logging
        setup_logging(
            level=config.log_level,
            log_file=config.log_file
        )
        
        logger = get_logger("api")
        logger.info("AI Trends Collector API starting up")
        
        # Initialize collector
        app_state['collector'] = AITrendsCollector()
        
        logger.info("API server initialized successfully")
        
    except Exception as e:
        print(f"Failed to initialize API server: {e}")
        sys.exit(1)

@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": "AI Trends Collector API",
        "version": "1.0.0",
        "status": "running",
        "endpoints": {
            "trigger_job": "/jobs/trigger",
            "job_status": "/jobs/{job_id}",
            "list_jobs": "/jobs",
            "health": "/health",
            "stats": "/stats"
        }
    }

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Test database connection
        collector = app_state['collector']
        if collector and collector.db.test_connection():
            db_status = "healthy"
        else:
            db_status = "unhealthy"
        
        return {
            "status": "healthy",
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
            "database": db_status,
            "active_jobs": len([j for j in app_state['jobs'].values() if j['status'] == 'running']),
            "total_jobs": len(app_state['jobs'])
        }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "error": str(e),
                "timestamp": dt.datetime.now(dt.timezone.utc).isoformat()
            }
        )

@app.get("/stats")
async def get_stats(authorized: bool = Depends(verify_token)):
    """Get system statistics"""
    try:
        collector = app_state['collector']
        if not collector:
            raise HTTPException(status_code=503, detail="Collector not initialized")
        
        # Get database stats
        db_stats = collector.db.get_stats()
        
        # Get job stats
        job_stats = {
            'total_jobs': len(app_state['jobs']),
            'running_jobs': len([j for j in app_state['jobs'].values() if j['status'] == 'running']),
            'completed_jobs': len([j for j in app_state['jobs'].values() if j['status'] == 'completed']),
            'failed_jobs': len([j for j in app_state['jobs'].values() if j['status'] == 'failed']),
        }
        
        return {
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
            "database": db_stats,
            "jobs": job_stats,
            "config": {
                "collectors_enabled": app_state['config'].get_enabled_collectors() if app_state['config'] else [],
                "environment": app_state['config'].environment if app_state['config'] else "unknown"
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/jobs/trigger", response_model=JobResponse)
async def trigger_job(
    request: JobRequest,
    background_tasks: BackgroundTasks,
    authorized: bool = Depends(verify_token)
):
    """Trigger a new scraping job"""
    try:
        # Check if another job is already running
        running_jobs = [j for j in app_state['jobs'].values() if j['status'] == 'running']
        
        if running_jobs and not request.force:
            raise HTTPException(
                status_code=409,
                detail=f"Another job is already running (ID: {running_jobs[0]['job_id']}). Use force=true to override."
            )
        
        # Generate job ID
        app_state['job_counter'] += 1
        job_id = f"job_{app_state['job_counter']}_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        # Create job record
        job_record = {
            'job_id': job_id,
            'status': 'running',
            'mode': request.mode,
            'dry_run': request.dry_run,
            'hours_back': request.hours_back,
            'started_at': dt.datetime.now(dt.timezone.utc).isoformat(),
            'completed_at': None,
            'duration_seconds': None,
            'result': None,
            'error': None,
            'logs': []
        }
        
        app_state['jobs'][job_id] = job_record
        
        # Start background job
        background_tasks.add_task(run_collection_job, job_id, request)
        
        # Estimate duration
        estimated_duration = "2-5 minutes" if request.mode == "collect" else "30-60 seconds"
        
        return JobResponse(
            job_id=job_id,
            status="running",
            message=f"Job started successfully in {request.mode} mode",
            started_at=job_record['started_at'],
            estimated_duration=estimated_duration
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/jobs/{job_id}", response_model=JobStatus)
async def get_job_status(job_id: str, authorized: bool = Depends(verify_token)):
    """Get status of a specific job"""
    if job_id not in app_state['jobs']:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job = app_state['jobs'][job_id]
    return JobStatus(**job)

@app.get("/jobs")
async def list_jobs(
    limit: int = 10,
    status: Optional[str] = None,
    authorized: bool = Depends(verify_token)
):
    """List recent jobs"""
    jobs = list(app_state['jobs'].values())
    
    # Filter by status if provided
    if status:
        jobs = [j for j in jobs if j['status'] == status]
    
    # Sort by started_at (most recent first)
    jobs.sort(key=lambda x: x['started_at'], reverse=True)
    
    # Limit results
    jobs = jobs[:limit]
    
    return {
        "jobs": jobs,
        "total": len(app_state['jobs']),
        "filtered": len(jobs)
    }

@app.delete("/jobs/{job_id}")
async def cancel_job(job_id: str, authorized: bool = Depends(verify_token)):
    """Cancel a running job (not implemented - jobs run to completion)"""
    if job_id not in app_state['jobs']:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job = app_state['jobs'][job_id]
    
    if job['status'] != 'running':
        raise HTTPException(status_code=400, detail="Job is not running")
    
    # Note: Actual cancellation is complex with background tasks
    # For now, just mark as cancelled (job will continue but status shows cancelled)
    job['status'] = 'cancelled'
    job['completed_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
    
    return {"message": "Job marked as cancelled (may continue running)"}

async def run_collection_job(job_id: str, request: JobRequest):
    """Run collection job in background"""
    logger = get_logger("api.job")
    job = app_state['jobs'][job_id]
    
    try:
        logger.info(f"Starting job {job_id} in {request.mode} mode")
        job['logs'].append(f"Job {job_id} started in {request.mode} mode")
        
        collector = app_state['collector']
        if not collector:
            raise RuntimeError("Collector not initialized")
        
        # Run the appropriate job
        if request.mode == "collect":
            result = collector.run_full_cycle(dry_run=request.dry_run)
        elif request.mode == "analyze":
            result = collector.run_analysis_only(hours_back=request.hours_back)
        else:
            raise ValueError(f"Invalid mode: {request.mode}")
        
        # Update job with results
        job['status'] = 'completed' if result['status'] == 'success' else 'failed'
        job['result'] = result
        job['completed_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
        
        # Calculate duration
        started_at = dt.datetime.fromisoformat(job['started_at'])
        completed_at = dt.datetime.fromisoformat(job['completed_at'])
        job['duration_seconds'] = (completed_at - started_at).total_seconds()
        
        job['logs'].append(f"Job {job_id} completed with status: {result['status']}")
        logger.info(f"Job {job_id} completed successfully")
        
    except Exception as e:
        error_msg = str(e)
        job['status'] = 'failed'
        job['error'] = error_msg
        job['completed_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
        job['logs'].append(f"Job {job_id} failed: {error_msg}")
        
        logger.error(f"Job {job_id} failed: {error_msg}")

# Webhook endpoint for external triggers (like GitHub Actions, Zapier, etc.)
@app.post("/webhook/trigger")
async def webhook_trigger(
    background_tasks: BackgroundTasks,
    webhook_data: Dict[str, Any],
    authorized: bool = Depends(verify_token)
):
    """Webhook endpoint for external triggers"""
    
    # Extract parameters from webhook data
    mode = webhook_data.get('mode', 'collect')
    dry_run = webhook_data.get('dry_run', False)
    hours_back = webhook_data.get('hours_back', 24)
    force = webhook_data.get('force', False)
    
    request = JobRequest(
        mode=mode,
        dry_run=dry_run,
        hours_back=hours_back,
        force=force
    )
    
    return await trigger_job(request, background_tasks, authorized)

def run_server(host: str = "0.0.0.0", port: int = 8000, reload: bool = False):
    """Run the API server"""
    uvicorn.run(
        "src.api.server:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info"
    )

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='AI Trends Collector API Server')
    parser.add_argument('--host', default='0.0.0.0', help='Host to bind to')
    parser.add_argument('--port', type=int, default=8000, help='Port to bind to')
    parser.add_argument('--reload', action='store_true', help='Enable auto-reload')
    
    args = parser.parse_args()
    
    run_server(host=args.host, port=args.port, reload=args.reload)