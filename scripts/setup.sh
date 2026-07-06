#!/bin/bash
# setup.sh — One-command project setup
# Usage: bash scripts/setup.sh

set -e

echo "🚀 Setting up AI HR Agent..."

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 required. Install from https://python.org"
    exit 1
fi

# Create virtualenv
echo "📦 Creating virtual environment..."
python3 -m venv venv
source venv/bin/activate

# Install dependencies
echo "📥 Installing dependencies (this may take a few minutes first time)..."
pip install --upgrade pip -q
pip install -r requirements.txt -q

# Copy env file
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "✅ Created .env file"
    echo "⚠️  IMPORTANT: Add your Groq API key to .env"
    echo "   Get a free key at: https://console.groq.com"
fi

# Create data dir
mkdir -p data

# Seed the database and vector store
echo "🌱 Seeding database..."
python3 -c "
from backend.db.seed_data import seed_jobs
from backend.retriever.vector_store import initialize_vector_store
seed_jobs()
initialize_vector_store('./data/company_kb.txt')
print('✅ Database and vector store ready')
"

echo ""
echo "════════════════════════════════════════════════"
echo "  ✅ Setup complete!"
echo "════════════════════════════════════════════════"
echo ""
echo "  1. Add your Groq API key to .env:"
echo "     GROQ_API_KEY=your_key_here"
echo ""
echo "  2. Start the backend:"
echo "     source venv/bin/activate"
echo "     uvicorn backend.main:app --reload"
echo ""
echo "  3. Open the frontend:"
echo "     Open frontend/index.html in your browser"
echo ""
echo "  4. API docs at: http://localhost:8000/docs"
echo "════════════════════════════════════════════════"
