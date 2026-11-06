#!/bin/bash
PROJECT_DIR="/mnt/d/Project - based learning/PBL 4/PBL4"
cd "$PROJECT_DIR"
export PYTHONPATH=.
python3 network/run_real_mininet_pipeline.py "$@"
