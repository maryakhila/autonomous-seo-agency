
"""Basic SEO crawler with URL, network and robots.txt safeguards."""

from collections import deque
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.robotparser import RobotFileParser
import ipaddress
import socket
import time

import requests
from bs4 import BeautifulSoup


HEADERS = {"User-Agent": "AutonomousSEOAgencyBot/1.0"}
TIMEOUT = 10
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MIN_REQUEST_DELAY = 1.0

last_request_time = 0.0


def validate_public_url(url):
    """Allow only public HTTP/HTTPS destinations."""

    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only HTTP and HTTPS URLs are allowed.")

    if not parsed.hostname:
        raise ValueError("Invalid website hostname.")

    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not allowed.")

    try:
        port = parsed.port
    except ValueError:
        raise ValueError("Invalid website port.")

    expected_port = 443 if parsed.scheme == "https" else 80

    if port is not None and port != expected_port:
        raise ValueError("Non-standard ports are not allowed.")

    hostname = parsed.hostname.lower().rstrip(".")

    if (
        hostname == "localhost"
        or hostname.endswith(".localhost")
        or hostname.endswith(".local")
    ):
        raise ValueError("Local network hostnames are not allowed.")

    try:
        addresses = socket.getaddrinfo(
            hostname,
            expected_port,
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror:
        raise ValueError("Website hostname could not be resolved.")

    if not addresses:
        raise ValueError("No IP address found for website.")

    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])

        if not ip.is_global:
            raise ValueError(
                "Private or non-public IP addresses are not allowed."
            )

    return parsed


def safe_fetch(session, url):
    """Fetch a URL without automatically following redirects."""

    global last_request_time

    validate_public_url(url)

    wait_time = MIN_REQUEST_DELAY - (
        time.monotonic() - last_request_time
    )

    if wait_time > 0:
        time.sleep(wait_time)

    last_request_time = time.monotonic()

    response = session.get(
        url,
        timeout=TIMEOUT,
        allow_redirects=False,
        stream=True,
    )

    content_length = response.headers.get("Content-Length")

    if content_length:
        try:
            if int(content_length) > MAX_RESPONSE_BYTES:
                response.close()
                raise ValueError("Page exceeds the allowed size.")
        except ValueError as exc:
            response.close()
            if "allowed size" in str(exc):
                raise
            raise ValueError("Invalid Content-Length header.")

    content = bytearray()

    try:
        for chunk in response.iter_content(chunk_size=16384):
            content.extend(chunk)

            if len(content) > MAX_RESPONSE_BYTES:
                raise ValueError("Page exceeds the allowed size.")
    except Exception:
        response.close()
        raise

    return response, bytes(content)


def audit_website(start_url, max_pages=20):
    """Crawl one public website and return basic SEO findings."""

    start_url = start_url.strip()
    parsed_start = validate_public_url(start_url)

    if parsed_start.query or parsed_start.fragment:
        start_url = parsed_start._replace(
            query="",
            fragment="",
        ).geturl()

    domain = parsed_start.hostname.lower().rstrip(".")
    max_pages = max(1, min(int(max_pages), 20))

    queue = deque([start_url])
    visited = set()
    results = []

    session = requests.Session()
    session.headers.update(HEADERS)
    session.trust_env = False

    robots_url = (
        f"{parsed_start.scheme}://{parsed_start.netloc}/robots.txt"
    )

    robot_parser = RobotFileParser()
    robot_parser.set_url(robots_url)

    try:
        robots_response, robots_content = safe_fetch(
            session,
            robots_url,
        )

        try:
            if robots_response.status_code == 200:
                robot_parser.parse(
                    robots_content.decode(
                        "utf-8", errors="replace"
                    ).splitlines()
                )
            elif robots_response.status_code in (404, 410):
                robot_parser.parse(
                    ["User-agent: *", "Allow: /"]
                )
            else:
                raise ValueError(
                    "Could not verify robots.txt permission. "
                    "Crawling stopped for safety."
                )
        finally:
            robots_response.close()

    except Exception as exc:
        session.close()
        raise ValueError(f"Robots.txt check failed: {exc}")

    try:
        while queue and len(visited) < max_pages:
            url = urldefrag(queue.popleft())[0]

            if url in visited:
                continue

            parsed_url = urlparse(url)

            if (
                parsed_url.hostname.lower().rstrip(".") != domain
                or parsed_url.scheme != parsed_start.scheme
            ):
                continue

            try:
                validate_public_url(url)
            except ValueError:
                continue

            if not robot_parser.can_fetch(
                HEADERS["User-Agent"], url
            ):
                continue

            visited.add(url)

            page = {
                "url": url,
                "status_code": None,
                "title": "",
                "meta_description": "",
                "h1_count": 0,
                "h1": [],
                "h2_count": 0,
                "images_missing_alt": 0,
                "internal_links": 0,
                "issues": [],
            }

            try:
                response, content = safe_fetch(session, url)

                try:
                    page["status_code"] = response.status_code

                    if 300 <= response.status_code < 400:
                        page["issues"].append(
                            "Redirect detected. Redirect target was not followed."
                        )
                        results.append(page)
                        continue

                    if response.status_code >= 400:
                        page["issues"].append(
                            f"HTTP error: {response.status_code}"
                        )
                        results.append(page)
                        continue

                    content_type = response.headers.get(
                        "Content-Type", ""
                    )

                finally:
                    response.close()

                if "text/html" not in content_type.lower():
                    results.append(page)
                    continue

                soup = BeautifulSoup(content, "html.parser")

                if soup.title:
                    page["title"] = soup.title.get_text(strip=True)

                if not page["title"]:
                    page["issues"].append("Missing title tag")
                elif len(page["title"]) > 60:
                    page["issues"].append(
                        "Title is longer than 60 characters"
                    )

                description = soup.find(
                    "meta",
                    attrs={"name": "description"},
                )

                if description:
                    page["meta_description"] = description.get(
                        "content", ""
                    ).strip()

                if not page["meta_description"]:
                    page["issues"].append(
                        "Missing meta description"
                    )

                headings = soup.find_all("h1")

                page["h1"] = [
                    heading.get_text(" ", strip=True)
                    for heading in headings
                ]

                page["h1_count"] = len(headings)
                page["h2_count"] = len(soup.find_all("h2"))

                if not headings:
                    page["issues"].append("Missing H1 heading")
                elif len(headings) > 1:
                    page["issues"].append(
                        "Multiple H1 headings"
                    )

                images = soup.find_all("img")

                page["images_missing_alt"] = sum(
                    1 for image in images
                    if not image.has_attr("alt")
                )

                if page["images_missing_alt"]:
                    page["issues"].append(
                        f"{page['images_missing_alt']} images missing alt text"
                    )

                for link in soup.find_all("a", href=True):
                    target = urldefrag(
                        urljoin(url, link["href"])
                    )[0]

                    parsed_target = urlparse(target)

                    if (
                        parsed_target.scheme == parsed_start.scheme
                        and parsed_target.hostname
                        and parsed_target.hostname.lower().rstrip(".") == domain
                        and target not in visited
                        and target not in queue
                    ):
                        page["internal_links"] += 1
                        queue.append(target)

                results.append(page)

            except Exception as exc:
                page["issues"].append(
                    f"Could not audit page: {str(exc)}"
                )
                results.append(page)

    finally:
        session.close()

    return {
        "website": start_url,
        "pages_crawled": len(results),
        "results": results,
    }
