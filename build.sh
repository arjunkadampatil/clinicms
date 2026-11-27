#!/usr/bin/env bash
# Render build step: install, collect static, migrate, load demo data (skipped if already present).
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --no-input
python manage.py migrate --no-input

if [ "${DEMO_MODE:-True}" = "True" ]; then
  python manage.py seed_demo
fi
