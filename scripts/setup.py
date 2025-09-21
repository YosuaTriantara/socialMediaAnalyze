#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Setup Script for AI Trends Collector
Initializes project structure and validates environment
"""

import os
import sys
import subprocess
from pathlib import Path

def create_directories():
    """Create necessary directories"""
    directories = [
        "data/logs",
        "data/exports", 
        "data/cache",
        "config",
        "src/collectors",
        "src/processing",
        "src/database",
        "src/utils",
        "scripts",
        "tests"
    ]
    
    print("Creating project directories...")
    for directory in directories:
        Path(directory).mkdir(parents=True, exist_ok=True)
        print(f"  ✓ {directory}")

def create_init_files():
    """Create __init__.py files for Python packages"""
    packages = [
        "src",
        "src/collectors",
        "src/processing", 
        "src/database",
        "src/utils",
        "config"
    ]
    
    print("\nCreating __init__.py files...")
    for package in packages:
        init_file = Path(package) / "__init__.py"
        init_file.touch()
        print(f"  ✓ {init_file}")

def setup_environment():
    """Setup environment file if it doesn't exist"""
    env_file = Path(".env")
    env_example = Path(".env.example")
    
    if not env_file.exists() and env_example.exists():
        print("\nCopying .env.example to .env...")
        import shutil
        shutil.copy(env_example, env_file)
        print("  ✓ .env file created")
        print("  ⚠️  Please edit .env with your actual configuration values")
    else:
        print("\n.env file already exists or .env.example not found")

def install_dependencies():
    """Install Python dependencies"""
    requirements_file = Path("requirements.txt")
    
    if requirements_file.exists():
        print("\nInstalling dependencies...")
        try:
            subprocess.run([
                sys.executable, "-m", "pip", "install", "-r", "requirements.txt"
            ], check=True)
            print("  ✓ Dependencies installed successfully")
        except subprocess.CalledProcessError as e:
            print(f"  ❌ Failed to install dependencies: {e}")
            return False
    else:
        print("\nrequirements.txt not found, skipping dependency installation")
    
    return True

def download_nltk_data():
    """Download required NLTK data"""
    print("\nDownloading NLTK data...")
    try:
        import nltk
        
        # Create NLTK data directory
        nltk_dir = Path.home() / "nltk_data"
        nltk_dir.mkdir(exist_ok=True)
        
        # Download required packages
        packages = [
            'punkt',
            'punkt_tab',
            'stopwords',
            'averaged_perceptron_tagger',
            'averaged_perceptron_tagger_eng',
            'words'
        ]
        
        for package in packages:
            try:
                nltk.download(package, quiet=True)
                print(f"  ✓ {package}")
            except Exception as e:
                print(f"  ⚠️  {package}: {e}")
                
    except ImportError:
        print("  ⚠️  NLTK not installed, skipping NLTK data download")

def validate_configuration():
    """Validate basic configuration"""
    print("\nValidating configuration...")
    
    try:
        # Add project root to path
        sys.path.insert(0, str(Path.cwd()))
        
        from config.settings import validate_environment
        
        if validate_environment():
            print("  ✓ Configuration is valid")
            return True
        else:
            print("  ❌ Configuration validation failed")
            print("  Please check your .env file and fix any issues")
            return False
            
    except ImportError as e:
        print(f"  ❌ Cannot import configuration module: {e}")
        return False
    except Exception as e:
        print(f"  ❌ Configuration validation error: {e}")
        return False

def main():
    """Main setup function"""
    print("AI Trends Collector Setup")
    print("=" * 50)
    
    # Create project structure
    create_directories()
    create_init_files()
    
    # Setup environment
    setup_environment()
    
    # Install dependencies
    if not install_dependencies():
        print("\n❌ Setup incomplete due to dependency installation failure")
        return False
    
    # Download NLTK data
    download_nltk_data()
    
    # Validate configuration
    if not validate_configuration():
        print("\n⚠️  Setup completed but configuration needs attention")
        print("Please edit your .env file with correct values before running the collector")
        return False
    
    print("\n" + "=" * 50)
    print("✅ Setup completed successfully!")
    print("\nNext steps:")
    print("1. Edit .env file with your API keys and database configuration")
    print("2. Run database migration in Supabase SQL editor")
    print("3. Test the collector: python src/main.py --mode collect --dry-run")
    print("4. Run full collection: python src/main.py --mode collect")
    
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)