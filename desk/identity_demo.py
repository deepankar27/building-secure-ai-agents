"""Chapter 5: acting for a user versus running a job.

A fixture issuer mints opaque access tokens with a 60-second lifetime.
- Delegated: the agent's workload (`desk-agent`) presents Alice's session and
  gets a single-use assertion, which the target app's token service redeems for
  a token with that app's audience, subject `alice`, and actor `desk-agent`.
- Autonomous: the nightly sync uses its own job principal, no employee session.
Login and workload authentication are fixtures, not a real identity provider.
"""

import itertools

from desk.access import Denied
from desk.business_apps import Apps

TOKEN_LIFETIME = 60
WORKLOAD = "desk-agent"
JOB = "nightly-sync"


class Issuer:
    def __init__(self, clock=lambda: 0):
        self.clock = clock
        self._ids = itertools.count(1)
        self._tokens = {}
        self._assertions = {}

    def _mint(self, table, prefix, claims):
        handle = f"{prefix}-{next(self._ids)}"     # opaque: the value carries no claims
        table[handle] = dict(claims, exp=self.clock() + TOKEN_LIFETIME)
        return handle

    def assertion(self, subject, actor, audience):
        return self._mint(self._assertions, "asr", {"sub": subject, "act": actor, "aud": audience})

    def redeem(self, assertion, scope):
        claims = self._assertions.pop(assertion, None)   # single use
        if claims is None:
            raise Denied("assertion already used or unknown")
        return self._mint(self._tokens, "tok", dict(claims, scope=[scope]))

    def client_credentials(self, client, audience, scope):
        return self._mint(self._tokens, "tok", {"sub": client, "act": client,
                                                "aud": audience, "scope": [scope]})

    def introspect(self, token):
        claims = self._tokens.get(token)
        if claims is None or claims["exp"] <= self.clock():
            return None
        return claims


class IdentityLab:
    def __init__(self, clock=lambda: 0):
        self.issuer = Issuer(clock)
        self.apps = Apps(self.issuer)
        self.audit = []

    def delegated(self, record, subject="alice"):
        assertion = self.issuer.assertion(subject, WORKLOAD, record.app)
        token = self.issuer.redeem(assertion, record.scope)
        self._log(token, record)
        return token

    def autonomous(self, record):
        token = self.issuer.client_credentials(JOB, record.app, record.scope)
        self._log(token, record)
        return token

    def _log(self, token, record):
        claims = self.issuer.introspect(token)
        # Record who and what, never the token value.
        self.audit.append({"subject": claims["sub"], "actor": claims["act"],
                           "app": record.app, "action": record.scope})


def outcome(call, *args):
    try:
        return call(*args)
    except Denied as error:
        return str(error)
