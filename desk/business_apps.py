"""Chapter 5: two fake business apps that check token audience themselves.

`CASE` stands in for a Salesforce case and `INCIDENT` for a ServiceNow
incident. Each app accepts only tokens minted for its own audience and decides
for itself whether the subject may read the record.
"""

from dataclasses import dataclass

from desk.access import Denied


@dataclass(frozen=True)
class Record:
    app: str
    record_id: str
    scope: str
    readers: frozenset


CASE = Record("salesforce", "C17", "case.read", frozenset({"alice"}))
INCIDENT = Record("servicenow", "I12", "incident.read", frozenset({"nightly-sync"}))


class Apps:
    def __init__(self, issuer):
        self.issuer = issuer

    def call(self, token, record):
        claims = self.issuer.introspect(token)
        if claims is None:
            raise Denied("token expired or unknown")
        if claims["aud"] != record.app:
            raise Denied("wrong audience")
        if record.scope not in claims["scope"]:
            raise Denied("missing scope")
        if claims["sub"] not in record.readers:
            raise Denied("not permitted by app")
        return record.record_id
