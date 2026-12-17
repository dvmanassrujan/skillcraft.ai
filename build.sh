#!/usr/bin/env bash
# Render Build Script for SkillCraft AI EdTech LMS
set -o errexit

echo "--- Installing Python Dependencies ---"
pip install --upgrade pip
pip install -r requirements.txt

echo "--- Compiling Locale Messages ---"
python manage.py compilemessages || true

echo "--- Collecting Static Files ---"
python manage.py collectstatic --noinput

echo "--- Build Completed Successfully ---"
