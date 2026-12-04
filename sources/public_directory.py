"""Opt-in adapter for public directory pages. No default targets are configured."""
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
from bs4 import BeautifulSoup
from config import USER_AGENT
from utils.net import get

def fetch_public_page(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Only HTTPS public directory URLs are accepted")
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    robots = RobotFileParser()
    robots.set_url(robots_url)
    try:
        robots.read()
    except Exception as exc:
        raise PermissionError(f"Could not verify robots.txt for {parsed.netloc}; skipping source") from exc
    if not robots.can_fetch(USER_AGENT, url):
        raise PermissionError("robots.txt disallows this URL")
    response = get(url)
    return response.text

def visible_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for node in soup(["script", "style", "noscript"]):
        node.decompose()
    return soup.get_text(" ", strip=True)
