#!/bin/bash
# Backend Server Startup Script
#
# This script starts both the Dagster UI and the REST API server.
# The REST API is what the Next.js frontend communicates with.

cd "$(dirname "$0")"

# Load environment variables
source .env 2>/dev/null || true

echo "🚀 Starting Databricks-Snowflake Connector Backend..."
echo ""
echo "📍 REST API will be available at: http://localhost:${API_PORT:-3001}"
echo "📍 Dagster UI will be available at: http://localhost:3002"
echo ""

# Start the REST API server
python -m connector.definitions
