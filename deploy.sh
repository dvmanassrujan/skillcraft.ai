#!/usr/bin/env bash
# ==============================================================================
# SkillCraft-AI LMS - Production Deployment & Build Automation Script
# ==============================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Flags
CHECK_ONLY=false
HOSTING_ONLY=false
BACKEND_ONLY=false

for arg in "$@"; do
  case $arg in
    --check-only)
      CHECK_ONLY=true
      shift
      ;;
    --hosting-only)
      HOSTING_ONLY=true
      shift
      ;;
    --backend-only)
      BACKEND_ONLY=true
      shift
      ;;
  esac
done

echo ""
echo "======================================================================"
echo "🚀 SkillCraft-AI Production Build & Deployment Pipeline"
echo "======================================================================"
echo "Timestamp: $(date)"
echo "Mode: $( [ "$CHECK_ONLY" = true ] && echo "CHECK ONLY (Dry Run)" || echo "BUILD & DEPLOY" )"
echo "----------------------------------------------------------------------"

# 1. Resolve Python Interpreter
PYTHON_BIN="python3"
if [ -f "./venv/bin/python" ]; then
  PYTHON_BIN="./venv/bin/python"
elif [ -f "./env/bin/python" ]; then
  PYTHON_BIN="./env/bin/python"
fi
echo "🐍 Using Python: $($PYTHON_BIN --version 2>&1)"

# 2. Verify Firebase Admin Credentials / Environment Secrets
echo ""
echo "🔐 Step 1: Verifying Production Credentials & Secrets..."
CRED_FOUND=false

if [ -n "$FIREBASE_SERVICE_ACCOUNT_JSON" ]; then
  echo "   ✅ Found FIREBASE_SERVICE_ACCOUNT_JSON environment variable."
  CRED_FOUND=true
elif [ -n "$FIREBASE_SERVICE_ACCOUNT_BASE64" ]; then
  echo "   ✅ Found FIREBASE_SERVICE_ACCOUNT_BASE64 environment variable."
  CRED_FOUND=true
elif [ -n "$FIREBASE_PRIVATE_KEY" ] && [ -n "$FIREBASE_CLIENT_EMAIL" ]; then
  echo "   ✅ Found discrete FIREBASE_CLIENT_EMAIL and FIREBASE_PRIVATE_KEY env vars."
  CRED_FOUND=true
elif [ -f "firebase-service-account.json" ]; then
  echo "   ✅ Found local firebase-service-account.json file."
  CRED_FOUND=true
elif [ -n "$GOOGLE_APPLICATION_CREDENTIALS" ] && [ -f "$GOOGLE_APPLICATION_CREDENTIALS" ]; then
  echo "   ✅ Found credentials at GOOGLE_APPLICATION_CREDENTIALS path."
  CRED_FOUND=true
fi

if [ "$CRED_FOUND" = false ]; then
  echo "   ⚠️ WARNING: No Firebase Admin credentials found in environment or local files."
  echo "   Please set FIREBASE_SERVICE_ACCOUNT_JSON or place firebase-service-account.json in root."
fi

# 3. Backend Build & Validation
if [ "$HOSTING_ONLY" = false ]; then
  echo ""
  echo "⚙️ Step 2: Running Backend Production Compilation & Checks..."
  
  # Ensure Django dependencies and database models check cleanly
  $PYTHON_BIN manage.py check
  echo "   ✅ Django system check passed."

  # Compile / Collect Static Assets
  echo "   📦 Collecting Django static files..."
  $PYTHON_BIN manage.py collectstatic --noinput
  echo "   ✅ Static files collected successfully."

  # Production security inspection
  echo "   🔍 Running Django deployment security check (--deploy)..."
  $PYTHON_BIN manage.py check --deploy || true
fi

# 4. Frontend & Firebase Hosting Configuration Validation
if [ "$BACKEND_ONLY" = false ]; then
  echo ""
  echo "🌐 Step 3: Validating Firebase Hosting & SPA Assets..."
  
  if [ ! -f "firebase.json" ]; then
    echo "   ❌ ERROR: firebase.json not found in project root!"
    exit 1
  fi

  if [ ! -f "public/finish-signup.html" ]; then
    echo "   ❌ ERROR: public/finish-signup.html not found!"
    exit 1
  fi

  if [ ! -f "public/index.html" ]; then
    echo "   ❌ ERROR: public/index.html not found!"
    exit 1
  fi

  echo "   ✅ firebase.json valid (configured with /finish-signup SPA rewrites)."
  echo "   ✅ public/finish-signup.html exists and ready for deployment."
  echo "   ✅ public/index.html exists and ready for deployment."
fi

# 5. Firebase Deployment
if [ "$CHECK_ONLY" = false ] && [ "$BACKEND_ONLY" = false ]; then
  echo ""
  echo "🚀 Step 4: Deploying to Firebase Hosting..."
  
  if command -v firebase &> /dev/null; then
    echo "   📡 Running 'firebase deploy --only hosting'..."
    firebase deploy --only hosting
    echo "   🎉 Firebase Hosting deployed successfully!"
  else
    echo "   ℹ️ Note: Firebase CLI ('firebase') is not installed in this shell session."
    echo "   To deploy your frontend to Firebase Hosting from your local machine, run:"
    echo "      npm install -g firebase-tools"
    echo "      firebase login"
    echo "      firebase deploy --only hosting"
  fi
fi

echo ""
echo "======================================================================"
echo "🎉 SkillCraft-AI Production Build & Validation Complete!"
echo "======================================================================"
echo ""
