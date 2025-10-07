# /bin/bash

# take first argument as test path, default to current directory
TEST_PATH=${1:-.}
pytest --cov=quantify --cov-report=xml $TEST_PATH