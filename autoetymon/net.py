"""HTTP for every outside call: no redirects, a size cap, and no secrets in errors."""
import urllib.error
import urllib.parse
import urllib.request

MAX_BYTES = 8_000_000


TRUSTED = ("google.com", "google.dev")  # Google's docs moved to aistudio.google.com


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib forwards headers on a redirect. A request with the API key never follows one;
    a request without it may follow an https redirect to a Google host."""

    def redirect_request(self, request, fp, code, message, headers, new_url):
        target = urllib.parse.urlsplit(new_url)
        safe = target.scheme == "https" and (target.hostname or "").endswith(TRUSTED)
        if request.has_header("X-goog-api-key") or not safe:
            raise urllib.error.HTTPError(request.full_url, code, f"redirect refused ({code})", headers, fp)
        return super().redirect_request(request, fp, code, message, headers, new_url)


_opener = urllib.request.build_opener(NoRedirect)


def get(request, timeout, limit=MAX_BYTES):
    """Return the response body. Raise ValueError if it is larger than limit."""
    with _opener.open(request, timeout=timeout) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError(f"response is larger than {limit} bytes")
    return body
