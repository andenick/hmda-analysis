# HMDA Stakeholder Dashboard - Production Dockerfile
# Multi-stage build for optimized production deployment

# Build Stage
FROM python:3.11-slim as builder

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir --user -r requirements.txt

# Production Stage
FROM python:3.11-slim

# Create non-root user for security
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Set working directory
WORKDIR /app

# Install system dependencies for production (curl is required by HEALTHCHECK below)
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder stage
COPY --from=builder /root/.local /home/appuser/.local

# Copy application code
COPY . .

# Set environment variables for production
# PYTHONPATH must point at package roots, not at a bin/ directory:
#   /app/Technical          -> makes `src.*` importable
#   /app/Technical/src/api  -> makes `stakeholder_dashboard` importable by module name
ENV PYTHONPATH=/app/Technical:/app/Technical/src/api
ENV PATH=/home/appuser/.local/bin:$PATH
ENV FLASK_ENV=production
ENV FLASK_DEBUG=0

# Change ownership of the app directory to appuser
RUN chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:5000/api/health || exit 1

# Expose port
EXPOSE 5000

# Start the application with Gunicorn
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "4", "--timeout", "120", "--access-logfile", "-", "--error-logfile", "-", "stakeholder_dashboard:app"]