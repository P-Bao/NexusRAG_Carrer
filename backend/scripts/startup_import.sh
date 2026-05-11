#!/bin/bash
# Script to wait for backend to be ready and then import career path data
# This can be used as a command in docker-compose or run manually after startup

set -e

echo "Waiting for NexusRAG backend to be ready..."

# Wait for backend health endpoint to respond
MAX_WAIT=120  # Maximum wait time in seconds
WAIT_TIME=0
while [ $WAIT_TIME -lt $MAX_WAIT ]; do
    if curl -s -f "http://localhost:8080/health" > /dev/null; then
        echo "Backend is healthy! Starting career path data import..."
        break
    fi
    echo "Still waiting for backend... ($WAIT_TIME/$MAX_WAIT seconds)"
    sleep 5
    WAIT_TIME=$((WAIT_TIME + 5))
done

if [ $WAIT_TIME -ge $MAX_WAIT ]; then
    echo "Error: Backend did not become healthy within $MAX_WAIT seconds"
    exit 1
fi

# Run the import script
echo "Running career path data import script..."
python /app/backend/scripts/import_career_path_data.py

IMPORT_RESULT=$?
if [ $IMPORT_RESULT -eq 0 ]; then
    echo "Career path data import completed successfully!"
else
    echo "Career path data import failed with exit code $IMPORT_RESULT"
    exit $IMPORT_RESULT
fi

echo "Startup process completed."