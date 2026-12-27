#!/usr/bin/env bash
# Recorded demo: pipeline, answer, privacy, bad inputs, tests.
set -e
cd "$(dirname "$0")/.."

echo "$ python run.py --data data --out out"
python3 run.py --data data --out out

echo
echo "$ python demo/demo.py"
python3 demo/demo.py

echo
echo "$ python tests/make_bad_inputs.py"
python3 tests/make_bad_inputs.py

echo
echo "$ python -m unittest tests.test_pipeline"
python3 -m unittest tests.test_pipeline
