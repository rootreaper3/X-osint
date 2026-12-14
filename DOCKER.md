# Docker Setup Guide for X-OSINT

This guide provides instructions for running X-OSINT in a Docker container for easy deployment and isolation.

## Prerequisites

- Docker (version 20.10 or higher)
- Docker Compose (version 1.29 or higher)
- At least 2GB of available disk space
- Internet connection for downloading dependencies

## Installation

### 1. Build the Docker Image

```bash
docker build -t xosint:latest .
```

Or using docker-compose:

```bash
docker-compose build
```

## Usage

### Option 1: Using Docker Compose (Recommended)

#### 1. Configure API Keys (Optional)

Copy the example environment file:

```bash
cp .env.example .env
```

Edit `.env` and add your API keys for the services you want to use:
- Shodan
- Hunter.io
- OpenCage
- Google Search API
- NumVerify
- Vonage

#### 2. Start the Container

```bash
docker-compose up -d
```

#### 3. Access X-OSINT

Interactive CLI mode:
```bash
docker-compose exec xosint python -u xosint
```

Or run xosint command:
```bash
docker-compose exec -it xosint xosint
```

#### 4. Stop the Container

```bash
docker-compose down
```

View logs:
```bash
docker-compose logs -f xosint
```

### Option 2: Using Docker Directly

#### 1. Build the Image

```bash
docker build -t xosint:latest .
```

#### 2. Run the Container

**Interactive mode:**
```bash
docker run -it --rm \
  -v $(pwd):/app \
  --name xosint-container \
  xosint:latest \
  python -u xosint
```

**With API keys:**
```bash
docker run -it --rm \
  -v $(pwd):/app \
  -e SHODAN_API_KEY=your_key \
  -e HUNTER_API_KEY=your_key \
  --name xosint-container \
  xosint:latest \
  python -u xosint
```

**Background mode:**
```bash
docker run -d \
  -v $(pwd):/app \
  -p 5000:5000 \
  --name xosint-container \
  xosint:latest
```

#### 3. Access Running Container

```bash
docker exec -it xosint-container bash
```

#### 4. Stop the Container

```bash
docker stop xosint-container
```

#### 5. View Logs

```bash
docker logs -f xosint-container
```

## Volume Mounts

The docker-compose configuration includes the following volumes:

- **Application code**: Current directory mounted to `/app`
- **Spacy models**: `spacy-models` volume for language models
- **Cache**: `xosint-cache` volume for caching

## Port Configuration

- **Port 5000**: Flask web interface (if applicable)

Change the port mapping in `docker-compose.yml`:
```yaml
ports:
  - "8080:5000"  # Maps host port 8080 to container port 5000
```

## API Keys Configuration

### Method 1: Using .env File

Create `.env` from `.env.example`:
```bash
cp .env.example .env
```

Fill in your API keys, then start the container.

### Method 2: Using Command Line

```bash
docker-compose run --rm \
  -e SHODAN_API_KEY=your_key \
  -e HUNTER_API_KEY=your_key \
  xosint python -u xosint
```

### Method 3: Using Docker run

```bash
docker run -it --rm \
  -e SHODAN_API_KEY=your_key \
  xosint:latest \
  python -u xosint
```

## Getting API Keys

1. **Shodan** (https://shodan.io)
   - Required for: Host finding, Port finding
   - Free tier available

2. **Hunter.io** (https://hunter.io)
   - Required for: Email finding
   - Free tier with limited requests

3. **OpenCage Data** (https://opencagedata.com)
   - Required for: Phone number geolocation
   - 2,500 free requests/day

4. **Google Custom Search** (https://cse.google.com/cse)
   - Required for: ImageHunt OSINT
   - Free tier with 100 queries/day

5. **NumVerify** (https://numverify.com)
   - Required for: Phone number information
   - Free tier available

6. **Vonage API** (https://dashboard.nexmo.com)
   - Required for: Phone number information
   - Free credits available

## Troubleshooting

### Container won't start

**Issue:** `ModuleNotFoundError` for dependencies
```bash
# Rebuild the image
docker-compose build --no-cache
docker-compose up
```

**Issue:** Permission denied
```bash
# Run with elevated permissions
sudo docker-compose up
```

### Spacy model not found

```bash
# Manually download model inside container
docker-compose exec xosint python -m spacy download en_core_web_sm
```

### Out of memory

Increase memory allocation in `docker-compose.yml`:
```yaml
deploy:
  resources:
    limits:
      memory: 4G
```

### Port already in use

```bash
# Change port mapping in docker-compose.yml
ports:
  - "8080:5000"

# Or use a different port with docker run
docker run -p 8080:5000 xosint:latest
```

## Performance Optimization

### 1. Use BuildKit for faster builds

```bash
DOCKER_BUILDKIT=1 docker build -t xosint:latest .
```

### 2. Multi-stage builds (optional)

Modify the Dockerfile to use multi-stage builds for smaller image size:
```dockerfile
# Stage 1: Builder
FROM python:3.11-slim as builder
# ... build steps ...

# Stage 2: Runtime
FROM python:3.11-slim
COPY --from=builder /dependencies /dependencies
# ... runtime setup ...
```

### 3. Resource limits

Configure in `docker-compose.yml`:
```yaml
deploy:
  resources:
    limits:
      cpus: '2'
      memory: 2G
    reservations:
      cpus: '1'
      memory: 1G
```

## Useful Docker Commands

```bash
# List all images
docker images

# Remove image
docker rmi xosint:latest

# Clean up unused resources
docker system prune

# View detailed container info
docker inspect xosint-container

# Copy files from container
docker cp xosint-container:/app/file.txt ./

# Copy files to container
docker cp ./file.txt xosint-container:/app/

# View resource usage
docker stats

# Update image (rebuild)
docker-compose build --no-cache
```

## Security Considerations

1. **API Keys**: Never commit `.env` file with real keys to git
2. **TOR**: The container includes TOR; configure usage in environment
3. **Volume Mounts**: Be cautious with mounted volumes from untrusted sources
4. **Network**: Use docker networks for isolation between containers

## Advanced Configuration

### Custom Docker Network

```bash
docker network create xosint-network
docker run --network xosint-network xosint:latest
```

### Persistence with Named Volumes

```bash
docker volume create xosint-data
docker run -v xosint-data:/app xosint:latest
```

### Docker Compose Override

Create `docker-compose.override.yml` for local development:
```yaml
version: '3.8'
services:
  xosint:
    build:
      context: .
      dockerfile: Dockerfile
      args:
        - BUILDKIT_INLINE_CACHE=1
    environment:
      - DEBUG=true
      - PYTHONUNBUFFERED=1
```

## Support

For issues or questions:
- Check GitHub Issues: https://github.com/TermuxHackz/X-osint/issues
- Visit Docker documentation: https://docs.docker.com/

## License

This Docker setup follows the same license as X-OSINT.

## X-osint Lab (web workbench)

A browser workbench with a case board, pivots to public sources, IOC extractor, email header analyser, EXIF/hash reader, decoder, dork builder, report export — and **live passive lookups** run by a small Flask API.

```bash
docker compose up -d --build lab     # or: make lab
# open http://localhost:8080
```

Without Docker: `pip install flask requests && python3 lab/server.py`

Live lookups (all passive — no port scanning, no SMTP probing):

| Endpoint | What it returns |
|---|---|
| `/api/dns?q=example.com` | A, AAAA, CNAME, MX, NS, TXT, SOA, CAA via DNS-over-HTTPS |
| `/api/mail?q=example.com` | MX, SPF, DMARC policy, common DKIM selectors, findings |
| `/api/rdap?q=example.com` or IP | Registrar/owner, dates, domain age, nameservers |
| `/api/crtsh?q=example.com` | Subdomains from certificate transparency |
| `/api/tls?q=example.com` | Certificate subject, issuer, expiry, SANs |
| `/api/http?q=example.com` | Redirect chain, title, server, security headers |
| `/api/wayback?q=example.com` | Archive history by year, first capture |
| `/api/ip?q=1.1.1.1` | Reverse DNS, ASN/org, geo |
| `/api/github?q=user` | Public GitHub profile |

The port is bound to `127.0.0.1` only. The HTTP/TLS lookups refuse private and loopback addresses. Case data stays in your browser (use Report → JSON backup to move it). Only investigate targets you own or are authorised to assess.
