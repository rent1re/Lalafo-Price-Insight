import json
import urllib.error
import urllib.parse
import urllib.request
from app.application.ports import MailDomains

# DNS over HTTPS: the Python standard library has no MX lookup. Only the domain is sent
# (for example gmail.com), never the address.
DOH_URL = "https://cloudflare-dns.com/dns-query"
MX = 15


class DohMailDomains(MailDomains):
    def __init__(self, timeout: float = 5, context=None):
        self.timeout, self.context = timeout, context  # context: ssl.SSLContext or None

    def accepts_mail(self, domain):
        query = urllib.parse.urlencode({"name": domain, "type": "MX"})
        request = urllib.request.Request(
            f"{DOH_URL}?{query}", headers={"accept": "application/dns-json"}
        )
        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout, context=self.context
            ) as response:
                answer = json.load(response)
        except (urllib.error.URLError, TimeoutError, ValueError):
            return None
        if answer.get("Status") == 3:  # NXDOMAIN: the domain does not exist
            return False
        if answer.get("Status") != 0:
            return None
        # A null MX ("0 .") means the domain explicitly takes no mail (RFC 7505).
        records = [a for a in answer.get("Answer", []) if a.get("type") == MX]
        return any(not r.get("data", "").rstrip().endswith(" .") for r in records)
