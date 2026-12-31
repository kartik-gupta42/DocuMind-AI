"""Per-process token buckets. Each admission runs synchronously on one event loop."""

from collections import OrderedDict
from math import ceil
from time import monotonic


class TokenBuckets:
    def __init__(self, capacity: int, max_clients: int, clock=monotonic):
        self.capacity = capacity
        self.max_clients = max_clients
        self.clock = clock
        self.clients: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def admit(self, client: str) -> tuple[int, int]:
        """Return remaining whole tokens and seconds until retry (zero if allowed)."""
        now = self.clock()
        while self.clients:
            first = next(iter(self.clients.values()))
            if now - first[0] < 60:
                break
            self.clients.popitem(last=False)

        if client not in self.clients and len(self.clients) >= self.max_clients:
            # Keep active budgets intact even when the address table is full.
            oldest, _ = next(iter(self.clients.values()))
            return 0, max(1, ceil(60 - (now - oldest)))

        last, tokens = self.clients.get(client, (now, self.capacity))
        tokens = min(self.capacity, tokens + (now - last) * self.capacity / 60)
        retry = 0
        if tokens >= 1:
            tokens -= 1
        else:
            retry = max(1, ceil((1 - tokens) * 60 / self.capacity))
        self.clients[client] = (now, tokens)
        self.clients.move_to_end(client)
        return int(tokens), retry
