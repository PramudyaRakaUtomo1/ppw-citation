from __future__ import annotations

import ipaddress
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import deque
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.robotparser import RobotFileParser

import tldextract


HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))
USER_AGENT = "WebRankBot/1.0"
MAX_DEPTH = 3
MAX_PAGE_BYTES = 2 * 1024 * 1024
MAX_ROBOTS_BYTES = 512 * 1024
REQUEST_TIMEOUT = 8
MIN_REQUEST_INTERVAL = 1.0
SITE_EXTRACTOR = tldextract.TLDExtract(
    include_psl_private_domains=True,
    suffix_list_urls=(),
    fallback_to_snapshot=True,
)

JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


class CrawlError(ValueError):
    pass


def canonicalize_url(value: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 2048:
        raise CrawlError("URL kosong atau terlalu panjang.")

    try:
        parsed = urllib.parse.urlsplit(value.strip())
        scheme = parsed.scheme.lower()
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise CrawlError("Format URL tidak valid.") from exc

    if scheme not in {"http", "https"} or not hostname:
        raise CrawlError("Gunakan URL lengkap dengan skema http:// atau https://.")
    if parsed.username is not None or parsed.password is not None:
        raise CrawlError("URL yang memuat kredensial tidak diizinkan.")
    expected_port = 80 if scheme == "http" else 443
    if port not in (None, expected_port):
        raise CrawlError("Crawler hanya menggunakan port standar HTTP atau HTTPS.")

    try:
        ipaddress.ip_address(hostname)
        host_for_url = "[{}]".format(hostname) if ":" in hostname else hostname
    except ValueError:
        if hostname.lower() == "localhost" or hostname.lower().endswith(".local"):
            raise CrawlError("Alamat lokal tidak diizinkan.")
        try:
            host_for_url = hostname.encode("idna").decode("ascii").lower()
        except UnicodeError as exc:
            raise CrawlError("Nama host tidak valid.") from exc

    netloc = host_for_url
    if port is not None:
        netloc = "{}:{}".format(host_for_url, port)
    path = urllib.parse.quote(
        parsed.path or "/",
        safe="!$&'()*+,;=:@/-._~%",
    )
    query = urllib.parse.quote(
        parsed.query,
        safe="!$&'()*+,;=:@/?-._~%",
    )
    return urllib.parse.urlunsplit(
        (scheme, netloc, path, query, "")
    )


def validate_public_host(url: str) -> None:
    parsed = urllib.parse.urlsplit(url)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        addresses = {
            item[4][0]
            for item in socket.getaddrinfo(
                parsed.hostname, port, type=socket.SOCK_STREAM
            )
        }
    except OSError as exc:
        raise CrawlError("Nama host tidak dapat ditemukan.") from exc

    if not addresses:
        raise CrawlError("Nama host tidak memiliki alamat IP.")
    for address in addresses:
        try:
            public = ipaddress.ip_address(address).is_global
        except ValueError:
            public = False
        if not public:
            raise CrawlError("Crawler hanya dapat mengakses alamat IP publik.")


def site_domain_for_host(hostname: str) -> str:
    try:
        ipaddress.ip_address(hostname)
        return hostname.lower()
    except ValueError:
        extracted = SITE_EXTRACTOR(hostname.lower())
        return extracted.top_domain_under_public_suffix.lower() or hostname.lower()


def ensure_same_site(url: str, expected_domain: str) -> str:
    canonical = canonicalize_url(url)
    hostname = urllib.parse.urlsplit(canonical).hostname
    if hostname is None:
        raise CrawlError("Tautan tidak memiliki nama host.")
    hostname = hostname.lower()
    if hostname != expected_domain and not hostname.endswith("." + expected_domain):
        raise CrawlError("Tautan keluar dari domain awal diblokir.")
    return canonical


class SameSiteRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, expected_domain: str):
        super().__init__()
        self.expected_domain = expected_domain

    def redirect_request(self, request, response, code, message, headers, new_url):
        try:
            redirect_url = ensure_same_site(
                urllib.parse.urljoin(request.full_url, new_url), self.expected_domain
            )
            validate_public_host(redirect_url)
        except CrawlError as exc:
            raise urllib.error.HTTPError(
                request.full_url, code, str(exc), headers, response
            ) from exc
        return super().redirect_request(
            request, response, code, message, headers, redirect_url
        )


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.links: list[str] = []
        self.in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "title":
            self.in_title = True
        elif tag.lower() == "a":
            href = next((value for name, value in attrs if name.lower() == "href"), None)
            if href and len(self.links) < 2000:
                self.links.append(href.strip())

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.in_title and data.strip():
            self.title_parts.append(data.strip())


def build_opener(expected_domain: str) -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        SameSiteRedirectHandler(expected_domain),
    )


def load_robots(
    start_url: str, opener: urllib.request.OpenerDirector
) -> tuple[RobotFileParser, float]:
    parsed = urllib.parse.urlsplit(start_url)
    robots_url = urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, "/robots.txt", "", "")
    )
    parser = RobotFileParser()
    parser.set_url(robots_url)

    try:
        with opener.open(
            urllib.request.Request(
                robots_url, headers={"User-Agent": USER_AGENT}
            ),
            timeout=REQUEST_TIMEOUT,
        ) as response:
            body = response.read(MAX_ROBOTS_BYTES + 1)
            if len(body) > MAX_ROBOTS_BYTES:
                raise CrawlError("Ukuran robots.txt melebihi batas 512 KB.")
            charset = response.headers.get_content_charset() or "utf-8"
            parser.parse(body.decode(charset, errors="replace").splitlines())
    except urllib.error.HTTPError as exc:
        if 400 <= exc.code < 500 and exc.code != 429:
            parser.parse([])
        else:
            raise CrawlError(
                "robots.txt tidak dapat diakses (HTTP {}). Crawling dihentikan.".format(
                    exc.code
                )
            ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise CrawlError("robots.txt gagal diakses; crawling dihentikan.") from exc

    crawl_delay = parser.crawl_delay(USER_AGENT)
    if crawl_delay is None:
        crawl_delay = parser.crawl_delay("*")
    return parser, max(MIN_REQUEST_INTERVAL, float(crawl_delay or 0))


def fetch_page(
    url: str, opener: urllib.request.OpenerDirector
) -> tuple[str, list[str]] | None:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with opener.open(request, timeout=REQUEST_TIMEOUT) as response:
        content_type = response.headers.get_content_type().lower()
        if content_type not in {"text/html", "application/xhtml+xml"}:
            return None
        length = response.headers.get("Content-Length")
        if length and int(length) > MAX_PAGE_BYTES:
            raise CrawlError("Ukuran halaman melebihi batas 2 MB.")
        body = response.read(MAX_PAGE_BYTES + 1)
        if len(body) > MAX_PAGE_BYTES:
            raise CrawlError("Ukuran halaman melebihi batas 2 MB.")
        charset = response.headers.get_content_charset() or "utf-8"

    page_parser = PageParser()
    page_parser.feed(body.decode(charset, errors="replace"))
    title = " ".join(page_parser.title_parts).strip() or url
    return title[:200], page_parser.links


def calculate_pagerank(
    nodes: list[str],
    edges: list[tuple[str, str]],
    damping: float = 0.85,
    iterations: int = 100,
) -> dict[str, float]:
    if not nodes:
        return {}

    node_set = set(nodes)
    outgoing: dict[str, set[str]] = {node: set() for node in nodes}
    for source, target in edges:
        if source in node_set and target in node_set:
            outgoing[source].add(target)

    rank = {node: 1.0 / len(nodes) for node in nodes}
    for _ in range(iterations):
        dangling_sum = sum(
            rank[node] for node, targets in outgoing.items() if not targets
        )
        next_rank = {
            node: (1.0 - damping) / len(nodes)
            + damping * dangling_sum / len(nodes)
            for node in nodes
        }
        for source, targets in outgoing.items():
            if targets:
                contribution = damping * rank[source] / len(targets)
                for target in targets:
                    next_rank[target] += contribution

        difference = max(abs(next_rank[node] - rank[node]) for node in nodes)
        rank = next_rank
        if difference < 1e-10:
            break

    total = sum(rank.values())
    return {node: score / total for node, score in rank.items()}


def crawl(
    start_url: str,
    max_depth: int,
    job_id: str,
) -> dict[str, Any]:
    parsed_start = urllib.parse.urlsplit(start_url)
    host = parsed_start.hostname
    if host is None:
        raise CrawlError("Nama host tidak valid.")

    site_domain = site_domain_for_host(host)
    opener = build_opener(site_domain)

    queue = deque([(start_url, 0)])
    queued = {start_url}
    pages: dict[str, str] = {}
    discovered_edges: dict[str, set[str]] = {}
    robots_by_origin: dict[str, tuple[RobotFileParser, float]] = {}
    errors: list[str] = []
    attempted = 0
    last_request_by_host: dict[str, float] = {}

    while queue:
        url, depth = queue.popleft()
        parsed_url = urllib.parse.urlsplit(url)
        origin = "{}://{}".format(parsed_url.scheme, parsed_url.netloc)
        hostname = (parsed_url.hostname or "").lower()
        attempted += 1
        with JOBS_LOCK:
            JOBS[job_id]["attempted"] = attempted
            JOBS[job_id]["current"] = url

        if origin not in robots_by_origin:
            try:
                validate_public_host(url)
                robots_by_origin[origin] = load_robots(url, opener)
            except CrawlError as exc:
                errors.append("{}: {}".format(url, exc))
                continue
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                errors.append("{}: {}".format(url, str(exc)[:160]))
                continue

        robots, request_interval = robots_by_origin[origin]
        if not robots.can_fetch(USER_AGENT, url):
            errors.append("Diblokir robots.txt: {}".format(url))
            continue

        last_request = last_request_by_host.get(hostname)
        wait = (
            request_interval - (time.monotonic() - last_request)
            if last_request is not None
            else 0
        )
        if wait > 0:
            time.sleep(wait)
        last_request_by_host[hostname] = time.monotonic()

        try:
            validate_public_host(url)
            result = fetch_page(url, opener)
        except urllib.error.HTTPError as exc:
            errors.append("{}: HTTP {}".format(url, exc.code))
            continue
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            errors.append("{}: {}".format(url, str(exc)[:160]))
            continue
        except CrawlError as exc:
            errors.append("{}: {}".format(url, exc))
            continue

        if result is None:
            errors.append("{}: bukan dokumen HTML.".format(url))
            continue

        title, raw_links = result
        pages[url] = title
        discovered_edges[url] = set()
        for raw_link in raw_links:
            try:
                target = ensure_same_site(
                    urllib.parse.urljoin(url, raw_link), site_domain
                )
            except CrawlError:
                continue
            if target == url:
                continue
            discovered_edges[url].add(target)
            if depth < max_depth and target not in queued:
                queue.append((target, depth + 1))
                queued.add(target)

    edges = sorted(
        (source, target)
        for source, targets in discovered_edges.items()
        for target in targets
        if target in pages
    )
    scores = calculate_pagerank(list(pages), edges)
    nodes = [
        {"url": url, "title": title, "rank": scores[url]}
        for url, title in pages.items()
    ]
    nodes.sort(key=lambda node: (-node["rank"], node["url"]))
    return {
        "nodes": nodes,
        "edges": [{"source": source, "target": target} for source, target in edges],
        "errors": errors[:100],
        "attempted": attempted,
    }


def run_job(job_id: str, start_url: str, max_depth: int) -> None:
    with JOBS_LOCK:
        JOBS[job_id]["status"] = "running"
        JOBS[job_id]["message"] = "Mengambil robots.txt dan memulai crawling."
    try:
        result = crawl(start_url, max_depth, job_id)
    except Exception as exc:
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "failed"
            JOBS[job_id]["message"] = str(exc) or "Crawling gagal."
            JOBS[job_id]["current"] = ""
        return

    with JOBS_LOCK:
        JOBS[job_id].update(
            {
                "status": "completed",
                "message": "Crawling selesai.",
                "current": "",
                "result": result,
            }
        )


class AppHandler(BaseHTTPRequestHandler):
    server_version = "WebRank/1.0"

    def send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/api/status":
            job_id = urllib.parse.parse_qs(parsed.query).get("id", [""])[0]
            with JOBS_LOCK:
                job = JOBS.get(job_id)
                if job is None:
                    self.send_json(404, {"error": "Job tidak ditemukan."})
                    return
                payload = {
                    "status": job["status"],
                    "message": job["message"],
                    "current": job["current"],
                    "attempted": job["attempted"],
                }
                if "result" in job:
                    payload.update(job["result"])
            self.send_json(200, payload)
            return

        files = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/styles.css": ("styles.css", "text/css; charset=utf-8"),
            "/app.js": ("app.js", "text/javascript; charset=utf-8"),
        }
        file_info = files.get(parsed.path)
        if file_info is None:
            self.send_error(404)
            return
        filename, content_type = file_info
        try:
            with open(filename, "rb") as file:
                body = file.read()
        except OSError:
            self.send_error(500, "File aplikasi tidak dapat dibaca.")
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if urllib.parse.urlsplit(self.path).path != "/api/crawl":
            self.send_error(404)
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(400, {"error": "Panjang permintaan tidak valid."})
            return
        if content_length <= 0 or content_length > 8192:
            self.send_json(400, {"error": "Ukuran permintaan tidak valid."})
            return
        try:
            data = json.loads(self.rfile.read(content_length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json(400, {"error": "Body harus berupa JSON yang valid."})
            return
        if not isinstance(data, dict):
            self.send_json(400, {"error": "Body harus berupa objek JSON."})
            return

        try:
            start_url = canonicalize_url(data.get("url"))
            max_depth = data.get("max_depth", 2)
            if type(max_depth) is not int or not 1 <= max_depth <= MAX_DEPTH:
                raise CrawlError("Kedalaman crawling harus antara 1 dan 3.")
            validate_public_host(start_url)
        except CrawlError as exc:
            self.send_json(400, {"error": str(exc)})
            return

        with JOBS_LOCK:
            if any(job["status"] in {"queued", "running"} for job in JOBS.values()):
                self.send_json(
                    409, {"error": "Crawling lain sedang berjalan. Coba lagi nanti."}
                )
                return
            JOBS.clear()
            job_id = uuid.uuid4().hex
            JOBS[job_id] = {
                "status": "queued",
                "message": "Job masuk antrean.",
                "current": "",
                "attempted": 0,
            }

        worker = threading.Thread(
            target=run_job,
            args=(job_id, start_url, max_depth),
            daemon=True,
        )
        worker.start()
        self.send_json(202, {"job_id": job_id})

    def log_message(self, format: str, *args: Any) -> None:
        print("{} - {}".format(self.address_string(), format % args))


class AppServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    print("Web Crawling & PageRank berjalan di http://{}:{}".format(HOST, PORT))
    print("Tekan Ctrl+C untuk menghentikan server.")
    with AppServer((HOST, PORT), AppHandler) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nServer dihentikan.")
