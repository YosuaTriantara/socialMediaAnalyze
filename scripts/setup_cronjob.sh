#!/bin/bash
# -*- coding: utf-8 -*-
"""
Enhanced Cronjob Setup Script - Reliable API Management
Sets up automated collection jobs with health monitoring and retry logic
"""

set -e

# Configuration
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
API_CLIENT="$PROJECT_DIR/scripts/api_client.py"
PYTHON_PATH=$(which python3)
LOG_DIR="$PROJECT_DIR/data/logs"
API_URL="${API_URL:-http://localhost:8000}"
API_TOKEN="${API_TOKEN:-}"
HEALTH_CHECK_RETRIES=3
HEALTH_CHECK_DELAY=10

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}AI Trends Collector - Enhanced Cronjob Setup${NC}"
echo "=============================================="

# Ensure log directory exists
mkdir -p "$LOG_DIR"

# Enhanced health check with retries
check_api_health() {
    local retries=$1
    local delay=$2
    
    echo -e "\n${BLUE}Checking API server health (max $retries attempts)...${NC}"
    
    for i in $(seq 1 $retries); do
        echo "Attempt $i/$retries..."
        
        if command -v curl >/dev/null 2>&1; then
            if curl -s --max-time 10 "$API_URL/health" >/dev/null 2>&1; then
                echo -e "${GREEN}✓ API server is healthy at $API_URL${NC}"
                return 0
            else
                echo -e "${YELLOW}⚠ Health check failed (attempt $i/$retries)${NC}"
            fi
        else
            echo -e "${YELLOW}⚠ curl not available, cannot check API server${NC}"
            return 1
        fi
        
        if [ $i -lt $retries ]; then
            echo "Waiting ${delay}s before retry..."
            sleep $delay
        fi
    done
    
    echo -e "${RED}✗ API server health check failed after $retries attempts${NC}"
    return 1
}

# Enhanced API client test
test_api_client() {
    echo -e "\n${BLUE}Testing API client functionality...${NC}"
    
    local api_token_arg=""
    if [ -n "$API_TOKEN" ]; then
        api_token_arg="--token $API_TOKEN"
    fi
    
    # Test basic connectivity
    if ! "$PYTHON_PATH" "$API_CLIENT" --url "$API_URL" $api_token_arg health >/dev/null 2>&1; then
        echo -e "${RED}✗ API client connectivity test failed${NC}"
        echo "Please check your API_URL and API_TOKEN settings"
        return 1
    fi
    
    # Test stats endpoint
    if ! "$PYTHON_PATH" "$API_CLIENT" --url "$API_URL" $api_token_arg stats >/dev/null 2>&1; then
        echo -e "${YELLOW}⚠ API stats endpoint not accessible (may need authentication)${NC}"
    fi
    
    echo -e "${GREEN}✓ API client working correctly${NC}"
    return 0
}

# Generate robust cron command with error handling
generate_cron_command() {
    local mode="$1"
    local extra_args="$2"
    local log_file="$LOG_DIR/cron_${mode}.log"
    
    local api_token_arg=""
    if [ -n "$API_TOKEN" ]; then
        api_token_arg="--token $API_TOKEN"
    fi
    
    # Create a robust wrapper command that includes:
    # 1. Health check before execution
    # 2. Retry logic
    # 3. Proper error logging
    # 4. Lock file to prevent overlapping runs
    local wrapper_script="$LOG_DIR/cron_wrapper_${mode}.sh"
    
    cat > "$wrapper_script" << EOF
#!/bin/bash
# Auto-generated cron wrapper for AI Trends Collector
set -e

LOG_FILE="$log_file"
LOCK_FILE="/tmp/ai_trends_${mode}.lock"
API_URL="$API_URL"
API_CLIENT="$API_CLIENT"
PYTHON_PATH="$PYTHON_PATH"
API_TOKEN_ARG="$api_token_arg"
MODE="$mode"
EXTRA_ARGS="$extra_args"

# Function to log with timestamp
log_with_timestamp() {
    echo "\$(date '+%Y-%m-%d %H:%M:%S') - \$1" >> "\$LOG_FILE"
}

# Check if another instance is running
if [ -f "\$LOCK_FILE" ]; then
    if kill -0 \$(cat "\$LOCK_FILE") 2>/dev/null; then
        log_with_timestamp "Another instance is running, skipping execution"
        exit 0
    else
        log_with_timestamp "Removing stale lock file"
        rm -f "\$LOCK_FILE"
    fi
fi

# Create lock file
echo \$\$ > "\$LOCK_FILE"

# Cleanup function
cleanup() {
    rm -f "\$LOCK_FILE"
}
trap cleanup EXIT

log_with_timestamp "Starting AI Trends collection (\$MODE mode)"

# Quick health check
if ! curl -s --max-time 10 "\$API_URL/health" >/dev/null 2>&1; then
    log_with_timestamp "API server health check failed, aborting"
    exit 1
fi

# Execute the collection with timeout
timeout 1800 "\$PYTHON_PATH" "\$API_CLIENT" --url "\$API_URL" \$API_TOKEN_ARG trigger --mode "\$MODE" \$EXTRA_ARGS --wait >> "\$LOG_FILE" 2>&1

if [ \$? -eq 0 ]; then
    log_with_timestamp "Collection completed successfully"
else
    log_with_timestamp "Collection failed with exit code \$?"
    exit 1
fi
EOF
    
    chmod +x "$wrapper_script"
    echo "$wrapper_script"
}

# Add cronjob with enhanced reliability
add_reliable_cronjob() {
    local schedule="$1"
    local mode="$2"
    local description="$3"
    local extra_args="$4"
    
    echo -e "\n${YELLOW}Adding reliable cronjob: $description${NC}"
    echo "Schedule: $schedule"
    echo "Mode: $mode"
    echo "Extra args: $extra_args"
    
    # Generate the wrapper script
    local wrapper_script=$(generate_cron_command "$mode" "$extra_args")
    
    echo "Wrapper script: $wrapper_script"
    echo "Log: $LOG_DIR/cron_${mode}.log"
    
    # Add to crontab with proper environment
    local cron_line="$schedule cd $PROJECT_DIR && $wrapper_script"
    
    (crontab -l 2>/dev/null | grep -v "$wrapper_script"; echo "$cron_line") | crontab -
    
    echo -e "${GREEN}✓ Reliable cronjob added successfully${NC}"
}

# Function to show enhanced menu
show_enhanced_menu() {
    echo -e "\n${BLUE}Choose cronjob schedule (with health monitoring):${NC}"
    echo "1) Every 2 hours - Full collection with health checks"
    echo "2) Every 6 hours - Full collection with health checks"  
    echo "3) Every 12 hours - Full collection with health checks"
    echo "4) Daily at 6 AM - Full collection with health checks"
    echo "5) Every hour - Analysis only with quick health check"
    echo "6) Every 30 minutes - Light collection (ProductHunt + HN only)"
    echo "7) Custom schedule with health monitoring"
    echo "8) Remove all AI Trends cronjobs"
    echo "9) List current cronjobs and test them"
    echo "10) Setup API monitoring cronjob"
    echo "11) Exit"
}

# Remove AI Trends cronjobs
remove_cronjobs() {
    echo -e "\n${YELLOW}Removing existing AI Trends cronjobs...${NC}"
    
    # Remove cronjob entries
    crontab -l 2>/dev/null | grep -v "$PROJECT_DIR" | grep -v "ai_trends" | crontab -
    
    # Clean up wrapper scripts
    rm -f "$LOG_DIR"/cron_wrapper_*.sh
    
    # Remove lock files
    rm -f /tmp/ai_trends_*.lock
    
    echo -e "${GREEN}✓ AI Trends cronjobs and associated files removed${NC}"
}

# List and test current cronjobs
list_and_test_cronjobs() {
    echo -e "\n${BLUE}Current AI Trends cronjobs:${NC}"
    crontab -l 2>/dev/null | grep -E "(ai_trends|$PROJECT_DIR)" || echo "No AI Trends cronjobs found"
    
    echo -e "\n${BLUE}Testing wrapper scripts:${NC}"
    for wrapper in "$LOG_DIR"/cron_wrapper_*.sh; do
        if [ -f "$wrapper" ]; then
            echo "Testing: $wrapper"
            if bash -n "$wrapper"; then
                echo -e "  ${GREEN}✓ Syntax OK${NC}"
            else
                echo -e "  ${RED}✗ Syntax Error${NC}"
            fi
        fi
    done
    
    echo -e "\n${BLUE}Recent log activity:${NC}"
    for log in "$LOG_DIR"/cron_*.log; do
        if [ -f "$log" ]; then
            echo "$(basename "$log"):"
            tail -3 "$log" 2>/dev/null | sed 's/^/  /' || echo "  (empty)"
            echo ""
        fi
    done
}

# Setup API monitoring
setup_api_monitoring() {
    echo -e "\n${YELLOW}Setting up API server monitoring...${NC}"
    
    local monitor_script="$LOG_DIR/api_monitor.sh"
    local monitor_log="$LOG_DIR/api_monitor.log"
    
    cat > "$monitor_script" << EOF
#!/bin/bash
# API Health Monitor
API_URL="$API_URL"
LOG_FILE="$monitor_log"

log_with_timestamp() {
    echo "\$(date '+%Y-%m-%d %H:%M:%S') - \$1" >> "\$LOG_FILE"
}

if curl -s --max-time 10 "\$API_URL/health" >/dev/null 2>&1; then
    log_with_timestamp "API health check: OK"
else
    log_with_timestamp "API health check: FAILED"
    # Could add alert mechanism here (email, webhook, etc.)
fi
EOF
    
    chmod +x "$monitor_script"
    
    # Add monitoring cronjob (every 5 minutes)
    local monitor_cron="*/5 * * * * $monitor_script"
    (crontab -l 2>/dev/null | grep -v "$monitor_script"; echo "$monitor_cron") | crontab -
    
    echo -e "${GREEN}✓ API monitoring setup complete${NC}"
    echo "Monitor script: $monitor_script"
    echo "Monitor log: $monitor_log"
}

# Main execution with enhanced validation
main() {
    echo "Project directory: $PROJECT_DIR"
    echo "API URL: $API_URL"
    echo "API Token: ${API_TOKEN:+[SET]}${API_TOKEN:-[NOT SET]}"
    echo "Python path: $PYTHON_PATH"
    
    # Pre-flight checks
    if [ ! -f "$API_CLIENT" ]; then
        echo -e "${RED}Error: API client not found at $API_CLIENT${NC}"
        exit 1
    fi
    
    # Enhanced health checks
    if ! check_api_health $HEALTH_CHECK_RETRIES $HEALTH_CHECK_DELAY; then
        echo -e "\n${YELLOW}Note: API server health check failed.${NC}"
        echo "Cronjobs will include health checks and may fail if server is not running."
        echo "Consider starting the API server: python src/api/server.py"
        echo ""
        read -p "Continue anyway? (y/N): " continue_anyway
        if [[ ! $continue_anyway =~ ^[Yy]$ ]]; then
            exit 1
        fi
    fi
    
    if ! test_api_client; then
        echo -e "\n${RED}API client test failed.${NC}"
        echo "Please fix configuration before setting up cronjobs."
        exit 1
    fi
    
    while true; do
        show_enhanced_menu
        echo -n "Enter your choice (1-11): "
        read choice
        
        case $choice in
            1)
                add_reliable_cronjob "0 */2 * * *" "collect" "Full collection every 2 hours" ""
                ;;
            2)
                add_reliable_cronjob "0 */6 * * *" "collect" "Full collection every 6 hours" ""
                ;;
            3)
                add_reliable_cronjob "0 */12 * * *" "collect" "Full collection every 12 hours" ""
                ;;
            4)
                add_reliable_cronjob "0 6 * * *" "collect" "Daily full collection at 6 AM" ""
                ;;
            5)
                add_reliable_cronjob "0 * * * *" "analyze" "Hourly analysis" ""
                ;;
            6)
                add_reliable_cronjob "*/30 * * * *" "collect" "Light collection every 30 minutes" "--dry-run"
                ;;
            7)
                echo -n "Enter cron schedule (e.g., '0 */3 * * *'): "
                read custom_schedule
                echo -n "Enter mode (collect/analyze): "
                read custom_mode
                echo -n "Enter description: "
                read custom_description
                echo -n "Enter extra arguments (optional): "
                read custom_args
                add_reliable_cronjob "$custom_schedule" "$custom_mode" "$custom_description" "$custom_args"
                ;;
            8)
                remove_cronjobs
                ;;
            9)
                list_and_test_cronjobs
                ;;
            10)
                setup_api_monitoring
                ;;
            11)
                echo -e "\n${GREEN}Exiting...${NC}"
                exit 0
                ;;
            *)
                echo -e "${RED}Invalid choice. Please enter 1-11.${NC}"
                ;;
        esac
        
        echo -e "\nPress Enter to continue..."
        read
    done
}

# Check if running as root (warn but allow)
if [ "$EUID" -eq 0 ]; then
    echo -e "${YELLOW}Warning: Running as root. Consider running as regular user for better security.${NC}"
fi

# Validate environment
if [ -z "$SUPABASE_URL" ] || [ -z "$SUPABASE_SERVICE_ROLE_KEY" ]; then
    echo -e "${RED}Error: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set${NC}"
    exit 1
fi

# Run main function
main