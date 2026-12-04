import time
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from config import MIN_REQUEST_INTERVAL_SECONDS, REQUEST_TIMEOUT, USER_AGENT

_last_request = 0.0
SESSION = requests.Session()
retry = Retry(total=3, backoff_factor=0.8, status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET", "POST"))
adapter = HTTPAdapter(max_retries=retry)
SESSION.mount("https://", adapter)
SESSION.mount("http://", adapter)
SESSION.headers.update({"User-Agent": USER_AGENT})

def get(url, **kwargs):
    global _last_request
    delay = MIN_REQUEST_INTERVAL_SECONDS - (time.monotonic() - _last_request)
    if delay > 0:
        time.sleep(delay)
    _last_request = time.monotonic()
    response = SESSION.get(url, timeout=kwargs.pop("timeout", REQUEST_TIMEOUT), **kwargs)
    response.raise_for_status()
    return response

def post(url, **kwargs):
    global _last_request
    delay = MIN_REQUEST_INTERVAL_SECONDS - (time.monotonic() - _last_request)
    if delay > 0:
        time.sleep(delay)
    _last_request = time.monotonic()
    response = SESSION.post(url, timeout=kwargs.pop("timeout", REQUEST_TIMEOUT), **kwargs)
    response.raise_for_status()
    return response
