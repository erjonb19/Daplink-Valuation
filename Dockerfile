# Dockerfile
# ----------
# Builds the Daplink valuation app for Google Cloud Run.
#
# HOW TO TEST LOCALLY (before deploying):
#   docker build -t daplink-valuation .
#   docker run -p 8080:8080 \
#     -e GEMINI_API_KEY=your_key \
#     -e NEWS_API_KEY=your_key \
#     daplink-valuation
#   → open http://localhost:8080
#
# DEPLOY TO CLOUD RUN:
#   gcloud builds submit --tag gcr.io/YOUR_PROJECT/daplink-valuation
#   gcloud run deploy daplink-valuation \
#     --image gcr.io/YOUR_PROJECT/daplink-valuation \
#     --platform managed \
#     --region us-central1 \
#     --allow-unauthenticated \
#     --set-env-vars GEMINI_API_KEY=your_key,NEWS_API_KEY=your_key
#
# Cloud Run expects the app to listen on PORT env variable (default 8080).

FROM python:3.11-slim

WORKDIR /app

# Install system deps for pdfminer
RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Cloud Run injects $PORT — Streamlit must bind to it
ENV PORT=8080
EXPOSE 8080

CMD streamlit run Home.py \
    --server.port=$PORT \
    --server.address=0.0.0.0 \
    --server.headless=true \
    --browser.gatherUsageStats=false
