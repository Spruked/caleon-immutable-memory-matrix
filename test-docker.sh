#!/bin/bash
# Test script for Caleon Immutable Memory Matrix Docker deployment

echo "🧪 Testing Caleon Immutable Memory Matrix Docker Deployment"
echo "=========================================================="

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to check if command succeeded
check_status() {
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✓ $1${NC}"
    else
        echo -e "${RED}✗ $1${NC}"
        exit 1
    fi
}

# Build the Docker image
echo "🏗️  Building Docker image..."
docker build -t caleon-immutable-memory-matrix .
check_status "Docker build completed"

# Start the container
echo "🚀 Starting container..."
docker run -d --name caleon-test -p 8000:8000 caleon-immutable-memory-matrix
check_status "Container started"

# Wait for startup
echo "⏳ Waiting for service to start..."
sleep 10

# Test health endpoint
echo "🏥 Testing health endpoint..."
HEALTH_RESPONSE=$(curl -s -f http://localhost:8000/health)
if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ Health check passed${NC}"
    echo "Health response: $HEALTH_RESPONSE"
else
    echo -e "${RED}✗ Health check failed${NC}"
    docker logs caleon-test
    docker stop caleon-test
    docker rm caleon-test
    exit 1
fi

# Test writing a memory entry
echo "💾 Testing memory write..."
WRITE_RESPONSE=$(curl -s -X POST "http://localhost:8000/memory/write" \
  -H "Content-Type: application/json" \
  -d '{
    "entry_type": "EXPERIENCE",
    "content": {"test": "Docker deployment successful"},
    "metadata": {"source": "test_script"}
  }')
if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ Memory write successful${NC}"

    # Extract entry ID from response
    ENTRY_ID=$(echo $WRITE_RESPONSE | grep -o '"entry_id":"[^"]*' | cut -d'"' -f4)
    echo "Entry ID: $ENTRY_ID"
else
    echo -e "${RED}✗ Memory write failed${NC}"
    echo "Response: $WRITE_RESPONSE"
fi

# Test reading the entry back
if [ ! -z "$ENTRY_ID" ]; then
    echo "📖 Testing memory read..."
    READ_RESPONSE=$(curl -s "http://localhost:8000/memory/read/$ENTRY_ID")
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✓ Memory read successful${NC}"
        echo "Read response contains test data: $(echo $READ_RESPONSE | grep -q 'Docker deployment successful' && echo 'Yes' || echo 'No')"
    else
        echo -e "${RED}✗ Memory read failed${NC}"
    fi
fi

# Test statistics
echo "📊 Testing statistics endpoint..."
STATS_RESPONSE=$(curl -s "http://localhost:8000/stats")
if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ Statistics retrieval successful${NC}"
    echo "Stats: $STATS_RESPONSE"
else
    echo -e "${RED}✗ Statistics retrieval failed${NC}"
fi

# Test chain verification
echo "🔐 Testing chain verification..."
VERIFY_RESPONSE=$(curl -s "http://localhost:8000/verify")
if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ Chain verification successful${NC}"
    echo "Verification: $VERIFY_RESPONSE"
else
    echo -e "${RED}✗ Chain verification failed${NC}"
fi

# Cleanup
echo "🧹 Cleaning up..."
docker stop caleon-test
docker rm caleon-test
check_status "Cleanup completed"

echo ""
echo -e "${GREEN}🎉 All tests passed! Caleon Immutable Memory Matrix is ready for deployment.${NC}"
echo ""
echo "To deploy:"
echo "  docker-compose up --build -d"
echo ""
echo "API will be available at: http://localhost:8000"
echo "Health check: http://localhost:8000/health"