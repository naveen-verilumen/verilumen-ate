"""M8.3 - vectorised scoring for the card-order / socket search.

Same objective and same greedy pairwise-swap search as loadboard_advisor.optimise_slots(), with the
per-route Python loop replaced by numpy. loadboard_advisor.py is NOT modified; this is opt-in.

Objective (unchanged): sum(length * weight) + lam * max(SerDes length), lam = 0.25 * sum(weights)
length = hypot(card_centre - socket) * Route_Detour_Factor + Escape_Length

Speed-up trick: routes are pre-aggregated into a (site x card) weight matrix W and a SerDes mask H,
so one cost evaluation is a few small array operations instead of ~920 Python iterations.
"""
import math
import numpy as np


class FastCost:
    def __init__(self, N, D, sock):
        brd = D["brd"]
        util = D["util"].dropna(subset=["Card"])
        inst = D["inst"].set_index("Card_Type")
        self.cards = list(util.sort_values("Slot")["Card"])
        self.widths = {c: int(inst.loc[t, "Slots_per_Card"]) for c, t in zip(util["Card"], util["Card_Type"])}
        self.sites = sorted(sock, key=lambda s: int(s[1:]))
        self.sock = sock
        self.det, self.esc = float(brd["Route_Detour_Factor"]), float(brd["Escape_Length"])
        n = int(brd["Slots_On_Ring"]); R = float(brd["Pogo_Ring_Radius"])
        k = np.arange(1, 4 * n + 1)                         # slot numbers (generous upper bound)
        a = 2 * math.pi * (k - 0.5) / n
        self.slot_xy = np.stack([R * np.cos(a), R * np.sin(a)], axis=1)   # index = slot-1
        cidx = {c: i for i, c in enumerate(self.cards)}
        sidx = {s: i for i, s in enumerate(self.sites)}
        w = N["weight"].to_numpy(float)
        hs = (N["Group_Port"] == "SERDES").to_numpy()
        ci = N["Card"].map(cidx).to_numpy(); si = N["Site"].map(sidx).to_numpy()
        self.W = np.zeros((len(self.sites), len(self.cards)))
        self.H = np.zeros_like(self.W, dtype=bool)
        np.add.at(self.W, (si, ci), w)
        self.H[si[hs], ci[hs]] = True
        self.lam = 0.25 * w.sum()
        self.has_hs = bool(hs.any())
        self.wvec = np.array([self.widths[c] for c in self.cards])

    def centres(self, order):
        """(n_cards, 2) centre of each card, indexed like self.cards, for a given card order."""
        out = np.zeros((len(self.cards), 2))
        slot = 1
        for c in order:
            w = self.widths[c]
            out[self.cards.index(c)] = self.slot_xy[slot - 1: slot - 1 + w].mean(axis=0)
            slot += w
        return out

    def cost(self, order, perm):
        cc = self.centres(order)
        sk = np.array([self.sock[p] for p in perm])          # site i uses socket perm[i]
        d = np.hypot(cc[None, :, 0] - sk[:, None, 0], cc[None, :, 1] - sk[:, None, 1]) * self.det + self.esc
        total = float((self.W * d).sum())
        if self.has_hs and self.H.any():
            total += self.lam * float(d[self.H].max())
        return total


def optimise_slots_fast(N, D, sock):
    """Drop-in for loadboard_advisor.optimise_slots(): same arguments, same return tuple."""
    fc = FastCost(N, D, sock)
    base, sites = list(fc.cards), fc.sites
    order, perm = base[:], sites[:]
    c0 = bc = fc.cost(order, perm)
    improved = True
    while improved:
        improved = False
        for i in range(len(order)):
            for j in range(i + 1, len(order)):
                cand = order[:]; cand[i], cand[j] = cand[j], cand[i]
                c = fc.cost(cand, perm)
                if c < bc - 1e-6:
                    order, bc, improved = cand, c, True
        for i in range(len(perm)):
            for j in range(i + 1, len(perm)):
                cand = perm[:]; cand[i], cand[j] = cand[j], cand[i]
                c = fc.cost(order, cand)
                if c < bc - 1e-6:
                    perm, bc, improved = cand, c, True
    sock_new = {s: sock[p] for s, p in zip(sites, perm)}
    socket_of = dict(zip(sites, perm))
    return base, order, fc.widths, c0, bc, sock_new, socket_of
