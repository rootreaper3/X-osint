FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    python3-tk \
    libxslt1-dev \
    libxml2-dev \
    curl \
    wget \
    git \
    tor \
    && rm -rf /var/lib/apt/lists/*

# Copy project files
COPY . .

# Upgrade pip
RUN pip install --upgrade pip

# Install Python dependencies from requirements.txt
RUN pip install -r requirements.txt

# Install additional required packages
RUN pip install cinemagoer vininfo find-github-email

# Download spacy language model
RUN python -m spacy download en_core_web_sm

# Make xosint executable
RUN chmod +x xosint

# Set up X-osint for the container
RUN cp xosint /usr/local/bin/xosint && \
    cp -r subdomains.txt /usr/local/bin/ && \
    cp -r templates /usr/local/bin/ && \
    cp -r static /usr/local/bin/

# Expose Flask port (default for web interface)
EXPOSE 5000

# Default command - run interactive xosint
CMD ["python", "-u", "xosint"]
