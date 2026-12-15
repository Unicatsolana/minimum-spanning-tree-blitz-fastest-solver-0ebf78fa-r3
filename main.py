"""Exact MST total weight: fastest exact solver (benchmarked variants, entry 3).

Reads the only file in the input directory (<id>.in: "n m" then m lines
"u v w") and writes one integer to the output directory (<id>.out): the
MST total weight, or -1 when the graph is disconnected. A single vertex
answers 0; loops never join the tree; weights and the total are exact
Python integers (the answer can exceed 2**63).

Entry 3 attacks entry 2's measured regressions (chain, star,
disconnected-two, loops/repeated). Benchmarking those shapes showed
entry 2 paid for an isolated-vertex sweep on every m < 3*n input
(about 5 ms at these sizes, wasted whenever no vertex is isolated),
and sorted the many-repeated-weights shape instead of bucketing it.
Speed choices here:

- Parsing: the input is digits separated by single spaces/newlines, so
  translating those separators to commas turns it into a JSON array of
  integers, which the standard library's C JSON scanner parses far
  faster than map(int, data.split()). The scanner is built once at
  import; importing the json package instead costs several ms.
- The isolated-vertex sweep runs only where it can pay: m between
  2*n and 3.1*n (dense enough that the sort it skips is expensive,
  sparse enough that an isolated vertex is plausible) and a weight
  sample that is mostly large (when most weights are small, argsort
  is cheap and the sweep saves little). Everywhere else Kruskal
  itself finds the -1. The sweep also runs before the weight slice
  and union-find arrays are built, so the disconnected-by-one-vertex
  shape skips those too.
- Ordering from a 512-edge weight sample. At most 4 distinct sampled
  weights (e.g. every weight 1, 2 or 3): bucket edge indices by
  weight in one pass and scan buckets in weight order; no sort at
  all. Mostly distinct sampled weights (over 90%): sorting packed
  integers (w<<32)|(u<<16)|v (exact, n <= 50,000 < 2**16) beats
  argsort on median CPU time and the scan reads one sequential
  list; this held for the chain, star, loops/repeated and
  disconnected-two shapes alike once the variants were timed
  interleaved instead of in blocks. Otherwise (many repeated
  weights, zeros mixed with giants): argsort of the weights wins
  by a wide margin, because Timsort merges the equal keys cheaply
  while packed building and sorting cost the same as ever.
- Dense shapes (m > 8*n, e.g. a 390-clique with 77,865 edges):
  Kruskal stops after n-1 accepted edges, so heapifying packed
  integers and popping only until the tree is complete beats
  sorting every edge.
- Union-find is iterative with path halving and union by size,
  inlined in each scan loop; every scan exits as soon as n-1 edges
  are taken. The cyclic GC is disabled: the run builds no cycles,
  and the zip/enumerate tuples of the building passes otherwise
  trigger collections that scan for cycles that cannot exist.
"""

import gc
import os

try:
    from _json import make_scanner as _make_scanner
except ImportError:  # pragma: no cover - _json ships with CPython
    _make_scanner = None

_SEP_TO_COMMA = bytes.maketrans(b" \n", b",,")


def _build_scanner():
    class _Context:
        pass

    ctx = _Context()
    ctx.object_hook = None
    ctx.object_pairs_hook = None
    ctx.parse_int = int
    ctx.parse_float = float
    ctx.parse_constant = int
    ctx.strict = True
    ctx.memo = {}
    return _make_scanner(ctx)


_SCAN = _build_scanner() if _make_scanner is not None else None


def _parse(data):
    """All integers in the input, as a list [n, m, u0, v0, w0, u1, ...]."""
    if _SCAN is None:
        return list(map(int, data.split()))
    # The file ends with LF, which became a trailing comma; a final 0
    # closes the array and lands past the last edge, where the stride-3
    # slices below never read it as an endpoint or weight.
    if data.endswith(b"\n"):
        text = (b"[" + data.translate(_SEP_TO_COMMA) + b"0]").decode()
    else:
        text = (b"[" + data.translate(_SEP_TO_COMMA) + b"]").decode()
    return _SCAN(text, 0)[0]


def _solve(nums):
    n = nums[0]
    m = nums[1]
    if n == 1:
        return 0
    if m < n - 1:
        return -1
    need = n - 1

    if m > 8 * n:
        # Dense: heapify packed edges, pop only until the tree is done.
        try:
            from _heapq import heapify, heappop
        except ImportError:  # pragma: no cover - _heapq ships with CPython
            from heapq import heapify, heappop

        us = nums[2::3]
        vs = nums[3::3]
        ws = nums[4::3]
        edges = [
            (w << 32) | (u << 16) | v
            for u, v, w in zip(us, vs, ws)
        ]
        heapify(edges)
        parent = list(range(n))
        size = [1] * n
        total = 0
        taken = 0
        while edges:
            e = heappop(edges)
            u = (e >> 16) & 65535
            v = e & 65535
            ru = parent[u]
            if ru != u:
                while parent[ru] != ru:
                    parent[ru] = parent[parent[ru]]
                    ru = parent[ru]
                parent[u] = ru
            rv = parent[v]
            if rv != v:
                while parent[rv] != rv:
                    parent[rv] = parent[parent[rv]]
                    rv = parent[rv]
                parent[v] = rv
            if ru != rv:
                if size[ru] < size[rv]:
                    ru, rv = rv, ru
                parent[rv] = ru
                size[ru] += size[rv]
                total += e >> 32
                taken += 1
                if taken == need:
                    return total
        return -1

    step = m // 512 or 1
    sample = nums[4::3 * step]

    if 2 * n < m and 10 * m < 31 * n:
        # A vertex on no edge means disconnected, whatever the
        # weights; finding it here skips the sort and scan. The
        # sample guard keeps the sweep off inputs whose weights are
        # mostly small, where argsort is cheap anyway.
        small = sum(w < (1 << 40) for w in sample)
        if small * 4 <= len(sample):
            seen = bytearray(n)
            for u in nums[2::3]:
                seen[u] = 1
            if sum(seen) < n:
                for v in nums[3::3]:
                    seen[v] = 1
                if sum(seen) < n:
                    return -1

    us = nums[2::3]
    vs = nums[3::3]
    ws = nums[4::3]
    parent = list(range(n))
    size = [1] * n
    total = 0
    taken = 0
    distinct = len(set(sample))

    if distinct <= 4:
        # A handful of distinct weights: bucket, do not sort.
        buckets = {}
        for i, w in enumerate(ws):
            b = buckets.get(w)
            if b is None:
                buckets[w] = [i]
            else:
                b.append(i)
        for w in sorted(buckets):
            for i in buckets[w]:
                u = us[i]
                v = vs[i]
                ru = parent[u]
                if ru != u:
                    while parent[ru] != ru:
                        parent[ru] = parent[parent[ru]]
                        ru = parent[ru]
                    parent[u] = ru
                rv = parent[v]
                if rv != v:
                    while parent[rv] != rv:
                        parent[rv] = parent[parent[rv]]
                        rv = parent[rv]
                    parent[v] = rv
                if ru != rv:
                    if size[ru] < size[rv]:
                        ru, rv = rv, ru
                    parent[rv] = ru
                    size[ru] += size[rv]
                    total += w
                    taken += 1
                    if taken == need:
                        return total
        return -1

    if distinct * 10 > len(sample) * 9:
        # Mostly distinct weights: packed-integer sort. When the
        # sample shows many loops (u == v), drop them while building
        # instead of sorting and scanning them first.
        loops = sum(
            u == v for u, v in zip(us[::step], vs[::step])
        )
        if loops * 50 > len(sample):
            edges = [
                (w << 32) | (u << 16) | v
                for u, v, w in zip(us, vs, ws)
                if u != v
            ]
        else:
            edges = [
                (w << 32) | (u << 16) | v
                for u, v, w in zip(us, vs, ws)
            ]
        edges.sort()
        for e in edges:
            u = (e >> 16) & 65535
            v = e & 65535
            ru = parent[u]
            if ru != u:
                while parent[ru] != ru:
                    parent[ru] = parent[parent[ru]]
                    ru = parent[ru]
                parent[u] = ru
            rv = parent[v]
            if rv != v:
                while parent[rv] != rv:
                    parent[rv] = parent[parent[rv]]
                    rv = parent[rv]
                parent[v] = rv
            if ru != rv:
                if size[ru] < size[rv]:
                    ru, rv = rv, ru
                parent[rv] = ru
                size[ru] += size[rv]
                total += e >> 32
                taken += 1
                if taken == need:
                    return total
        return -1

    order = sorted(range(m), key=ws.__getitem__)
    for i in order:
        u = us[i]
        v = vs[i]
        ru = parent[u]
        if ru != u:
            while parent[ru] != ru:
                parent[ru] = parent[parent[ru]]
                ru = parent[ru]
            parent[u] = ru
        rv = parent[v]
        if rv != v:
            while parent[rv] != rv:
                parent[rv] = parent[parent[rv]]
                rv = parent[rv]
            parent[v] = rv
        if ru != rv:
            if size[ru] < size[rv]:
                ru, rv = rv, ru
            parent[rv] = ru
            size[ru] += size[rv]
            total += ws[i]
            taken += 1
            if taken == need:
                return total
    return -1


def main():
    gc.disable()
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    name = os.listdir(in_dir)[0]
    with open(in_dir + "/" + name, "rb") as f:
        data = f.read()
    answer = _solve(_parse(data))
    stem = name[:-3] if name.endswith(".in") else name
    os.makedirs(out_dir, exist_ok=True)
    with open(out_dir + "/" + stem + ".out", "w") as f:
        f.write(str(answer) + "\n")


if __name__ == "__main__":
    main()
