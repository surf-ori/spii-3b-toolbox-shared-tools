"""Read the address from an issue made with the form "Check an address" (environment variable BODY).

Prints `address=...` and `slug=...` for $GITHUB_OUTPUT, or `error=...` when the issue has no usable address.
Only a plain public http(s) address is accepted.
"""

import os
import re
from urllib.parse import urlsplit

body = os.environ.get("BODY", "")
m = re.search(r"### Address\s+(\S+)", body)
url = m[1].strip() if m else ""
ok = re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::\d+)?(/[A-Za-z0-9._~%/+-]*)?", url or "")
host = urlsplit(url).hostname or "" if ok else ""
private = host in ("localhost",) or host.endswith(".local") or re.match(r"^(\d+\.){3}\d+$", host or "")
if ok and not private:
    print(f"address={url}")
    print("slug=address-" + re.sub(r"[^a-z0-9]+", "-", urlsplit(url).netloc.lower()).strip("-"))
else:
    print("error=No public http(s) address found in the issue. Please give one in the field Address, for example https://example.org/")
