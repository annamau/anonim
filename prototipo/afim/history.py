"""Bounded review commands; approval/revision/artifact state is never restored."""
import copy
import json


MAX_ENTRIES = 30
MAX_BYTES = 8 * 1024 * 1024


class ReviewHistory:
    """LIFO of {regions: {page_index: regions}, terms: [...]}, copied at each edge.

    Call capture BEFORE an edit; it rejects an oversized edit before any deep
    copy. Push that snapshot only after validation/success. The caller restores
    regions/terms and invalidates revisions, approvals and all artifacts itself.
    Constructor limits can only lower the hard caps (useful for small tests).
    """

    def __init__(self, *, max_entries=MAX_ENTRIES, max_bytes=MAX_BYTES):
        if (type(max_entries) is not int or not 1 <= max_entries <= MAX_ENTRIES
                or type(max_bytes) is not int or not 1 <= max_bytes <= MAX_BYTES):
            raise ValueError("Límite de historial inválido.")
        self._max_entries, self._max_bytes = max_entries, max_bytes
        self._snapshots = []
        self._bytes = 0

    def __len__(self):
        return len(self._snapshots)

    @property
    def available(self):
        return bool(self._snapshots)

    @property
    def size_bytes(self):
        return self._bytes

    def _size(self, snapshot):
        if (not isinstance(snapshot, dict) or set(snapshot) != {"regions", "terms"}
                or not isinstance(snapshot["regions"], dict)
                or not isinstance(snapshot["terms"], list)
                or any(type(index) is not int or not isinstance(regions, list)
                       for index, regions in snapshot["regions"].items())):
            raise ValueError("Entrada de historial inválida.")
        total = 0
        try:
            encoder = json.JSONEncoder(ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            for fragment in encoder.iterencode(snapshot):
                total += len(fragment.encode("utf-8"))
                if total > self._max_bytes:
                    raise ValueError("El cambio supera el límite del historial; no se ha aplicado.")
        except (TypeError, UnicodeError, RecursionError) as exc:
            raise ValueError("Entrada de historial inválida.") from exc
        return total

    def capture(self, pages, terms):
        snapshot = {"regions": {page["index"]: page["regions"] for page in pages}, "terms": terms}
        self._size(snapshot)
        return copy.deepcopy(snapshot)

    def push(self, snapshot):
        size = self._size(snapshot)
        saved = copy.deepcopy(snapshot)
        while self._snapshots and (len(self._snapshots) >= self._max_entries
                                  or self._bytes + size > self._max_bytes):
            _, removed_size = self._snapshots.pop(0)
            self._bytes -= removed_size
        self._snapshots.append((saved, size))
        self._bytes += size

    def pop(self):
        if not self._snapshots:
            return None
        snapshot, size = self._snapshots.pop()
        self._bytes -= size
        return snapshot
