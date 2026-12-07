FROM python:3.11-slim

WORKDIR /app

COPY 1_skrip_python/hasil_slr/analisis_citation/dashboard_citation.html /app/index.html

EXPOSE 8503

CMD ["python", "-m", "http.server", "8503", "--bind", "0.0.0.0", "--directory", "/app"]
