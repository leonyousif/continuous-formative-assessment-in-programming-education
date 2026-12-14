"""Generate one distinct password per synthetic account on initial installation."""
import json
import secrets

with open("/demo/state/credentials.json", "x") as target:
    json.dump({user: "Demo1!" + secrets.token_urlsafe(24)
               for user in ("demoadmin", "task2a", "task2b", "task2connector")}, target)
