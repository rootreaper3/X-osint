#!/usr/bin/env python3
"""X-osint Lab — web workbench with live passive lookups.

Serves the OSINT lab page at / and a small JSON API under /api/.
Every lookup is passive: public DNS-over-HTTPS, RDAP, certificate
transparency, the Wayback Machine, and plain HTTP/TLS requests to the
target. No port scanning, no SMTP probing, no logins.

Run:  python lab/server.py            (http://127.0.0.1:8080)
      docker compose up lab           (see DOCKER.md)
"""
import ipaddress
import os
import re
import socket
import ssl
import time
from datetime import datetime, timezone
from functools import wraps
from urllib.parse import urlparse

import requests
from flask import Flask, jsonify, request, send_from_directory

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=os.path.join(HERE, "static"), static_url_path="/static")

UA = "X-osint-Lab/1.0 (+https://github.com/rootreaper3/X-osint)"
TIMEOUT = float(os.environ.get("LAB_TIMEOUT", "12"))
S = requests.Session()
S.headers["User-Agent"] = UA

DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$", re.I)
USER_RE = re.compile(r"^[A-Za-z0-9-]{1,39}$")
DNS_TYPES = ["A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "CAA"]
DNS_CODES = {1: "A", 28: "AAAA", 5: "CNAME", 15: "MX", 2: "NS", 16: "TXT", 6: "SOA", 257: "CAA", 12: "PTR"}

_cache = {}
CACHE_TTL = 300


class BadInput(ValueError):
    pass


def api(fn):
    """JSON wrapper: caching, input errors -> 400, upstream errors -> 502."""
    @wraps(fn)
    def inner():
        key = (fn.__name__, tuple(sorted(request.args.items())))
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return jsonify(hit[1])
        try:
            data = fn()
        except BadInput as e:
            return jsonify(error=str(e)), 400
        except requests.RequestException as e:
            return jsonify(error=f"Upstream request failed: {e.__class__.__name__}"), 502
        except (socket.error, ssl.SSLError) as e:
            return jsonify(error=f"Connection failed: {e}"), 502
        _cache[key] = (time.time(), data)
        if len(_cache) > 500:
            _cache.pop(next(iter(_cache)))
        return jsonify(data)
    return inner


def arg(name):
    v = (request.args.get(name) or "").strip()
    if not v:
        raise BadInput(f"Missing '{name}'")
    if len(v) > 2048:
        raise BadInput("Input too long")
    return v


def clean_domain(v):
    v = v.lower().strip().rstrip(".")
    if v.startswith(("http://", "https://")):
        v = urlparse(v).hostname or ""
    v = v.split("@")[-1]
    if not DOMAIN_RE.match(v):
        raise BadInput("Not a valid domain")
    return v


def clean_ip(v):
    try:
        return str(ipaddress.ip_address(v.strip()))
    except ValueError:
        raise BadInput("Not a valid IP address")


def is_public_host(host):
    """Resolve host and refuse private/loopback/link-local targets (SSRF guard)."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        raise BadInput("Host does not resolve")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise BadInput("Refusing to connect to a non-public address")
    return True


# ---------------------------------------------------------------- lookups

def doh(name, rtype):
    r = S.get("https://cloudflare-dns.com/dns-query", params={"name": name, "type": rtype},
              headers={"accept": "application/dns-json"}, timeout=TIMEOUT)
    r.raise_for_status()
    j = r.json()
    return [{"type": DNS_CODES.get(a.get("type"), str(a.get("type"))), "ttl": a.get("TTL"),
             "data": a.get("data", "").strip('"') if rtype == "TXT" else a.get("data")}
            for a in j.get("Answer", []) if DNS_CODES.get(a.get("type")) == rtype]


@app.get("/api/dns")
@api
def dns():
    name = clean_domain(arg("q"))
    out = {t: doh(name, t) for t in DNS_TYPES}
    return {"query": name, "records": out}


@app.get("/api/mail")
@api
def mail():
    """Mail posture of a domain (or email address): MX, SPF, DMARC, common DKIM selectors."""
    name = clean_domain(arg("q"))
    mx = doh(name, "MX")
    txt = [r["data"] for r in doh(name, "TXT")]
    spf = [t for t in txt if t.lower().startswith("v=spf1")]
    dmarc = [r["data"] for r in doh("_dmarc." + name, "TXT") if r["data"].lower().startswith("v=dmarc1")]
    dkim = {}
    for sel in ["default", "google", "selector1", "selector2", "k1", "s1", "mail", "dkim"]:
        recs = [r["data"] for r in doh(f"{sel}._domainkey.{name}", "TXT")]
        if recs:
            dkim[sel] = recs[0][:120]
    policy = None
    if dmarc:
        m = re.search(r"(?:^|;)\s*p=(\w+)", dmarc[0])  # not the sp= tag
        policy = m.group(1) if m else None
    findings = []
    if not mx:
        findings.append("No MX records — domain does not receive mail")
    if not spf:
        findings.append("No SPF record — spoofing is easier")
    elif len(spf) > 1:
        findings.append("Multiple SPF records — SPF will permerror")
    elif spf[0].rstrip().endswith("+all"):
        findings.append("SPF ends in +all — allows anyone to send")
    if not dmarc:
        findings.append("No DMARC record")
    elif policy == "none":
        findings.append("DMARC policy is p=none (monitor only)")
    return {"query": name, "mx": [r["data"] for r in mx], "spf": spf, "dmarc": dmarc,
            "dmarc_policy": policy, "dkim_selectors_found": dkim, "findings": findings}


@app.get("/api/rdap")
@api
def rdap():
    q = arg("q")
    try:
        ip = clean_ip(q)
        url, kind = f"https://rdap.org/ip/{ip}", "ip"
    except BadInput:
        url, kind = f"https://rdap.org/domain/{clean_domain(q)}", "domain"
    r = S.get(url, timeout=TIMEOUT, headers={"accept": "application/rdap+json"})
    if r.status_code == 404:
        return {"query": q, "kind": kind, "found": False}
    r.raise_for_status()
    j = r.json()
    events = {e.get("eventAction"): e.get("eventDate") for e in j.get("events", [])}
    ents = []
    for e in j.get("entities", []):
        name = None
        for item in (e.get("vcardArray") or [None, []])[1]:
            if item and item[0] in ("fn", "org"):
                name = item[3]
                break
        ents.append({"roles": e.get("roles", []), "name": name, "handle": e.get("handle")})
    out = {"query": q, "kind": kind, "found": True, "handle": j.get("handle"), "name": j.get("name") or j.get("ldhName"),
           "status": j.get("status", []), "registered": events.get("registration"),
           "updated": events.get("last changed"), "expires": events.get("expiration"),
           "nameservers": [n.get("ldhName") for n in j.get("nameservers", [])], "entities": ents}
    if kind == "ip":
        out.update(range=f"{j.get('startAddress')} – {j.get('endAddress')}", country=j.get("country"), type=j.get("type"))
    if out["registered"]:
        try:
            age = datetime.now(timezone.utc) - datetime.fromisoformat(out["registered"].replace("Z", "+00:00"))
            out["age_days"] = age.days
        except ValueError:
            pass
    return out


@app.get("/api/crtsh")
@api
def crtsh():
    name = clean_domain(arg("q"))
    r = S.get("https://crt.sh/", params={"q": f"%.{name}", "output": "json"}, timeout=max(TIMEOUT, 30))
    if r.status_code == 404:  # crt.sh answers "no certificates" with a 404
        return {"query": name, "count": 0, "subdomains": [], "issuers": {}, "first_cert": None, "latest_cert": None}
    r.raise_for_status()
    subs, issuers, first, last = set(), {}, None, None
    for c in r.json():
        for n in c.get("name_value", "").split("\n"):
            n = n.strip().lower().lstrip("*.")
            if n == name or n.endswith("." + name):
                subs.add(n)
        # O= may be quoted when it contains a comma: O="CLOUDFLARE, INC."
        iss = re.search(r'(?:^|,\s*)O=(?:"((?:[^"\\]|\\.)*)"|([^,]+))', c.get("issuer_name", ""))
        if iss:
            org = (iss.group(1) or iss.group(2)).strip()
            issuers[org] = issuers.get(org, 0) + 1
        nb = c.get("not_before")
        if nb:
            first = nb if not first or nb < first else first
            last = nb if not last or nb > last else last
    return {"query": name, "count": len(subs), "subdomains": sorted(subs),
            "issuers": dict(sorted(issuers.items(), key=lambda x: -x[1])), "first_cert": first, "latest_cert": last}


@app.get("/api/ip")
@api
def ipinfo():
    ip = clean_ip(arg("q"))
    out = {"query": ip}
    try:
        out["ptr"] = socket.gethostbyaddr(ip)[0]
    except (socket.herror, socket.gaierror, OSError):
        out["ptr"] = None
    addr = ipaddress.ip_address(ip)
    out["public"] = addr.is_global
    if addr.is_global:
        r = S.get(f"https://ipinfo.io/{ip}/json", timeout=TIMEOUT)
        if r.ok:
            j = r.json()
            out.update({k: j.get(k) for k in ("hostname", "city", "region", "country", "loc", "org", "timezone")})
    return out


@app.get("/api/wayback")
@api
def wayback():
    q = arg("q")
    target = q if "://" in q else clean_domain(q)
    r = S.get("https://web.archive.org/cdx/search/cdx",
              params={"url": target, "output": "json", "fl": "timestamp,original,statuscode",
                      "collapse": "timestamp:6", "limit": "2000"}, timeout=max(TIMEOUT, 30))
    r.raise_for_status()
    rows = r.json()[1:] if r.text.strip() else []
    fmt = lambda ts: f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
    years = {}
    for ts, _, _ in rows:
        years[ts[:4]] = years.get(ts[:4], 0) + 1
    return {"query": target, "months_captured": len(rows),
            "first": fmt(rows[0][0]) if rows else None, "last": fmt(rows[-1][0]) if rows else None,
            "by_year": years,
            "first_url": f"https://web.archive.org/web/{rows[0][0]}/{rows[0][1]}" if rows else None}


SEC_HEADERS = ["strict-transport-security", "content-security-policy", "x-frame-options",
               "x-content-type-options", "referrer-policy", "permissions-policy"]


@app.get("/api/http")
@api
def http():
    q = arg("q")
    url = q if q.startswith(("http://", "https://")) else "https://" + clean_domain(q)
    host = urlparse(url).hostname or ""
    is_public_host(host)
    chain, cur, max_redirects = [], url, 8
    for hop in range(max_redirects + 1):
        is_public_host(urlparse(cur).hostname or "")
        r = S.get(cur, timeout=TIMEOUT, allow_redirects=False, stream=True)
        chain.append({"url": cur, "status": r.status_code})
        # On the last hop keep the response open so final_url is a page we actually fetched
        if r.is_redirect and r.headers.get("location") and hop < max_redirects:
            cur = requests.compat.urljoin(cur, r.headers["location"])
            r.close()
            continue
        break
    body = r.raw.read(200_000, decode_content=True).decode(r.encoding or "utf-8", "replace")
    r.close()
    title = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    gen = re.search(r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)', body, re.I)
    h = {k.lower(): v for k, v in r.headers.items()}
    return {"query": url, "final_url": cur, "chain": chain, "status": r.status_code,
            "redirects_truncated": bool(r.is_redirect),
            "title": title.group(1).strip()[:200] if title else None,
            "server": h.get("server"), "powered_by": h.get("x-powered-by"),
            "generator": gen.group(1) if gen else None,
            "security_headers": {k: (k in h) for k in SEC_HEADERS},
            "headers": dict(list(h.items())[:40])}


@app.get("/api/tls")
@api
def tls():
    host = clean_domain(arg("q"))
    is_public_host(host)
    ctx = ssl.create_default_context()
    verified = True
    try:
        with socket.create_connection((host, 443), timeout=TIMEOUT) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as s:
                cert, ver, cipher = s.getpeercert(), s.version(), s.cipher()
    except ssl.SSLCertVerificationError as e:
        verified, err = False, str(e)
        ctx = ssl._create_unverified_context()
        with socket.create_connection((host, 443), timeout=TIMEOUT) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as s:
                ver, cipher = s.version(), s.cipher()
        return {"query": host, "verified": False, "error": err, "protocol": ver, "cipher": cipher[0]}
    flat = lambda t: {k: v for part in t for k, v in part}
    exp = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
    return {"query": host, "verified": verified, "protocol": ver, "cipher": cipher[0],
            "subject": flat(cert.get("subject", ())), "issuer": flat(cert.get("issuer", ())),
            "not_before": cert.get("notBefore"), "not_after": cert.get("notAfter"),
            "days_left": (exp - datetime.now(timezone.utc)).days,
            "san": [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"][:100]}


@app.get("/api/github")
@api
def github():
    u = arg("q").lstrip("@")
    if not USER_RE.match(u):
        raise BadInput("Not a valid GitHub username")
    r = S.get(f"https://api.github.com/users/{u}", timeout=TIMEOUT,
              headers={"accept": "application/vnd.github+json"})
    if r.status_code == 404:
        return {"query": u, "found": False}
    r.raise_for_status()
    j = r.json()
    keep = ["login", "name", "company", "blog", "location", "bio", "twitter_username",
            "public_repos", "followers", "following", "created_at", "updated_at", "html_url"]
    return {"query": u, "found": True, **{k: j.get(k) for k in keep}}


@app.get("/api/health")
def health():
    return jsonify(ok=True, endpoints=["dns", "mail", "rdap", "crtsh", "ip", "wayback", "http", "tls", "github"])


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


if __name__ == "__main__":
    host = os.environ.get("LAB_HOST", "127.0.0.1")
    port = int(os.environ.get("LAB_PORT", "8080"))
    print(f"X-osint Lab running at http://{'localhost' if host in ('0.0.0.0', '127.0.0.1') else host}:{port}")
    app.run(host=host, port=port, debug=False)
