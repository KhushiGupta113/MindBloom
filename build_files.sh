#!/bin/bash
set -e

python3 -m venv .venv_build
.venv_build/bin/python -m pip install --upgrade pip
.venv_build/bin/pip install -r requirements.txt
.venv_build/bin/python manage.py collectstatic --noinput --clear
rm -rf .venv_build
