"""Track the QO-100 wideband beacon from the unshifted RTL power spectrum."""
from collections import deque
from statistics import median

BEACON_HZ = 10_491_500_000
MAX_OFFSET_HZ = 450_000


class BeaconCalibration:
    def __init__(self, frequencies):
        self.frequencies = frequencies
        self.search = [i for i, f in enumerate(frequencies)
                       if abs(f - BEACON_HZ) <= 1_530_000]
        self.candidates = deque(maxlen=5)
        self.offset_hz = None
        self.status = "Suche Bake"

    def measure(self, levels):
        # Take the median of adjacent bins to reduce noise while retaining the beacon edges.
        indices = self.search
        smooth = [median(levels[i - 2:i + 3]) for i in indices]
        ordered = sorted(smooth)
        floor = ordered[len(ordered) // 10]
        plateau = ordered[3 * len(ordered) // 4]
        if plateau - floor < 6:
            return None
        threshold = (floor + plateau) / 2
        edges = []
        for j, (left, right) in enumerate(zip(smooth, smooth[1:])):
            if (left >= threshold) != (right >= threshold):
                f = self.frequencies[indices[j]]
                step = self.frequencies[indices[j + 1]] - f
                edges.append((f + step * (threshold - left) / (right - left), right >= threshold))
        candidates = []
        for (left, rising), (right, next_rising) in zip(edges, edges[1:]):
            center = (left + right) / 2
            if (rising and not next_rising and 1_250_000 <= right - left <= 1_950_000
                    and abs(center - BEACON_HZ) <= MAX_OFFSET_HZ):
                candidates.append(float(center - BEACON_HZ))
        return candidates[0] if len(candidates) == 1 else None

    def update(self, levels):
        measured = self.measure(levels)
        if measured is None:
            self.candidates.clear()
            self.status = "Bake fehlt" if self.offset_hz is None else "Bake fehlt · letzter Wert gehalten"
            return
        self.candidates.append(measured)
        if len(self.candidates) < self.candidates.maxlen or max(self.candidates) - min(self.candidates) > 30_000:
            self.status = "Bake wird eingemessen"
            return
        stable = median(self.candidates)
        if self.offset_hz is None or abs(stable - self.offset_hz) > 60_000:
            self.offset_hz = stable
        else:
            self.offset_hz += 0.15 * (stable - self.offset_hz)
        self.status = "Bake abgeglichen"
