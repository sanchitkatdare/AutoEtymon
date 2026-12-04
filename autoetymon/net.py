"""HTTP for every outside call: no redirects, a size cap, and no secrets in errors."""
import urllib.error
import urllib.request

MAX_BYTES = 8_000_000


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would forward the API key header to the new address, so it is an error."""

    def redirect_request(self, request, fp, code, message, headers, new_url):
        raise urllib.error.HTTPError(request.full_url, code, f"redirect refused ({code})", headers, fp)


_opener = urllib.request.build_opener(NoRedirect)


def get(request, timeout, limit=MAX_BYTES):
    """Return the response body. Raise ValueError if it is larger than limit."""
    with _opener.open(request, timeout=timeout) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError(f"response is larger than {limit} bytes")
    return body
