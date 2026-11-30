import time
from .db import DATA


def heartbeat(service):
    path = DATA / (service + ".heartbeat")
    if not path.exists() or time.time() - path.stat().st_mtime > 10:
        path.touch()


def service_status(service, ttl):
    path = DATA / (service + ".heartbeat")
    if not path.exists():
        return "Awaiting first heartbeat"
    age = max(0, int(time.time() - path.stat().st_mtime))
    return ("Ready" if age < ttl else "Stale") + " · " + str(age) + "s since heartbeat"
