
"""Basic website crawler for technical and on-page SEO audits."""

from collections import deque
from urllib.parse import urljoin, urlparse, urldefrag
import requests
from bs4 import BeautifulSoup


HEADERS = {
    "User-Agent": "AutonomousSEOAgencyBot/1.0 (+SEO audit)"
}


def audit_website(start_url, max_pages=20):
    """Crawl pages on one website and return SEO findings."""

    parsed_start = urlparse(start_url.strip())

    if parsed_start.scheme not in ("http", "https") or not parsed_start.netloc:
        raise ValueError("Please enter a valid HTTP or HTTPS website URL.")

    domain = parsed_start.netloc.lower()
    queue = deque([start_url.strip()])
    visited = set()
    results = []

    session = requests.Session()
    session.headers.update(HEADERS)

    while queue and len(visited) < max_pages:
        url = queue.popleft()
        url = urldefrag(url)[0]

        if url in visited:
            continue

        visited.add(url)

        try:
            response = session.get(
                url,
                timeout=15,
                allow_redirects=True,
            )

            final_url = response.url
            content_type = response.headers.get("Content-Type", "")

            page = {
                "url": final_url,
                "status_code": response.status_code,
                "title": "",
                "meta_description": "",
                "h1_count": 0,
                "h1": [],
                "h2_count": 0,
                "images_missing_alt": 0,
                "internal_links": 0,
                "issues": [],
            }

            if response.status_code >= 400:
                page["issues"].append(
                    f"HTTP error: {response.status_code}"
                )

            if "text/html" not in content_type.lower():
                results.append(page)
                continue

            soup = BeautifulSoup(response.text, "html.parser")

            if soup.title:
                page["title"] = soup.title.get_text(strip=True)

            if not page["title"]:
                page["issues"].append("Missing title tag")
            elif len(page["title"]) > 60:
                page["issues"].append("Title is longer than 60 characters")

            description = soup.find(
                "meta",
                attrs={"name": "description"}
            )

            if description:
                page["meta_description"] = description.get(
                    "content", ""
                ).strip()

            if not page["meta_description"]:
                page["issues"].append("Missing meta description")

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
                page["issues"].append("Multiple H1 headings")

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
                target = urljoin(final_url, link["href"])
                target = urldefrag(target)[0]
                parsed_target = urlparse(target)

                if (
                    parsed_target.scheme in ("http", "https")
                    and parsed_target.netloc.lower() == domain
                ):
                    page["internal_links"] += 1

                    if target not in visited and target not in queue:
                        queue.append(target)

            results.append(page)

        except requests.RequestException as exc:
            results.append({
                "url": url,
                "status_code": None,
                "title": "",
                "meta_description": "",
                "h1_count": 0,
                "h1": [],
                "h2_count": 0,
                "images_missing_alt": 0,
                "internal_links": 0,
                "issues": [f"Could not fetch page: {str(exc)}"],
            })

    return {
        "website": start_url,
        "pages_crawled": len(results),
        "results": results,
    }

