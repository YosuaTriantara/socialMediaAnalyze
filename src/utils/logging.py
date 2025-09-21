#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Logging Configuration
Centralized logging setup for the application
"""

import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Optional
import datetime as dt

class ColoredFormatter(logging.Formatter):
    """Colored console formatter"""
    
    COLORS = {
        'DEBUG': '\033[36m',    # Cyan
        'INFO': '\033[32m',     # Green
        'WARNING': '\033[33m',  # Yellow
        'ERROR': '\033[31m',    # Red
        'CRITICAL': '\033[35m', # Magenta
    }
    RESET = '\033[0m'
    
    def format(self, record):
        log_color = self.COLORS.get(record.levelname, self.RESET)
        record.levelname = f"{log_color}{record.levelname}{self.RESET}"
        return super().format(record)

def setup_logging(
    level: str = "INFO",
    log_file: Optional[str] = None,
    logger_name: str = "ai_trends"
) -> logging.Logger:
    """Setup application logging"""
    
    # Create logger
    logger = logging.getLogger(logger_name)
    logger.setLevel(getattr(logging, level.upper()))
    
    # Clear existing handlers
    logger.handlers.clear()
    
    # Console handler with colors
    console_handler = logging.StreamHandler(sys.stdout)
    console_formatter = ColoredFormatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)
    
    # File handler if specified
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=10*1024*1024,  # 10MB
            backupCount=5
        )
        file_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
        )
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)
    
    return logger

def get_logger(name: str = "ai_trends") -> logging.Logger:
    """Get logger instance"""
    return logging.getLogger(name)

class LoggerMixin:
    """Mixin class to add logging capability"""
    
    @property
    def logger(self) -> logging.Logger:
        class_name = self.__class__.__name__
        return get_logger(f"ai_trends.{class_name}")

def log_function_call(func):
    """Decorator to log function calls"""
    def wrapper(*args, **kwargs):
        logger = get_logger()
        func_name = f"{func.__module__}.{func.__name__}"
        logger.debug(f"Calling {func_name} with args={args}, kwargs={kwargs}")
        
        start_time = dt.datetime.now()
        try:
            result = func(*args, **kwargs)
            duration = (dt.datetime.now() - start_time).total_seconds()
            logger.debug(f"{func_name} completed in {duration:.2f}s")
            return result
        except Exception as e:
            duration = (dt.datetime.now() - start_time).total_seconds()
            logger.error(f"{func_name} failed after {duration:.2f}s: {e}")
            raise
    
    return wrapper