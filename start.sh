#!/usr/bin/env bash

# ==============================================================================
# DRISHTI AI (Digital Repository Intelligence for Scene understanding, Holistic Threat detection and Identification using AI) - Full Stack Startup Script
# Starts both FastAPI Backend (port 8000) and Next.js Frontend (port 3000)
# ==============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Text styling
BOLD='\033[1m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${BOLD}${CYAN}===================================================================${NC}"
echo -e "${BOLD}${CYAN}        DRISHTI AI - Multimodal Video Analysis Pipeline            ${NC}"
echo -e "${BOLD}${CYAN}===================================================================${NC}"

# 1. Determine Python Interpreter
PYTHON_BIN="python"
if [ -f "$SCRIPT_DIR/.venv/bin/python" ]; then
    PYTHON_BIN="$SCRIPT_DIR/.venv/bin/python"
elif command -v uv &> /dev/null; then
    PYTHON_BIN="uv run python"
fi

echo -e "${BLUE}[*] Using Python environment:${NC} $PYTHON_BIN"

# 2. Check and prepare Frontend dependencies
if [ ! -d "$SCRIPT_DIR/frontend/node_modules" ]; then
    echo -e "${YELLOW}[!] node_modules not detected in frontend/. Running npm install...${NC}"
    (cd "$SCRIPT_DIR/frontend" && npm install)
fi

# 3. Clean up child processes on exit
BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
    echo -e "\n${YELLOW}[!] Shutting down servers...${NC}"
    if [ -n "$FRONTEND_PID" ] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
        echo -e "${BLUE}[*] Stopping Next.js Frontend (PID: $FRONTEND_PID)...${NC}"
        kill -SIGTERM "$FRONTEND_PID" 2>/dev/null || true
    fi
    if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
        echo -e "${BLUE}[*] Stopping FastAPI Backend (PID: $BACKEND_PID)...${NC}"
        kill -SIGTERM "$BACKEND_PID" 2>/dev/null || true
    fi
    echo -e "${GREEN}[✓] All servers terminated successfully.${NC}"
    exit 0
}

trap cleanup SIGINT SIGTERM EXIT

# 4. Start FastAPI Backend on Port 8000
echo -e "${GREEN}[+] Starting FastAPI Backend on http://localhost:8000 ...${NC}"
$PYTHON_BIN dashboard.py --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!

# Brief pause to allow backend port binding
sleep 2

# 5. Start Next.js Frontend on Port 3000
echo -e "${GREEN}[+] Starting Next.js Frontend on http://localhost:3000 ...${NC}"
(cd "$SCRIPT_DIR/frontend" && npm run dev -- -p 3000) &
FRONTEND_PID=$!

echo -e ""
echo -e "${BOLD}${GREEN}===================================================================${NC}"
echo -e "${BOLD}${GREEN}  DRISHTI AI is running:${NC}"
echo -e "   - ${BOLD}Frontend Web UI:${NC}    ${CYAN}http://localhost:3000${NC}"
echo -e "   - ${BOLD}Backend REST API:${NC}   ${CYAN}http://localhost:8000${NC}"
echo -e "   - ${BOLD}API Documentation:${NC}  ${CYAN}http://localhost:8000/docs${NC}"
echo -e "${BOLD}${GREEN}===================================================================${NC}"
echo -e "${YELLOW}Press [CTRL+C] at any time to stop both servers.${NC}\n"

# Wait for background processes
wait
