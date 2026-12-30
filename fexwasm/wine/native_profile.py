"""native_profile.py <log> <symbols> [call]: where native calls spend their time, from the "native:" lines of a log with FEXWASM_TRACE=1.
symbols: the output of llvm-nm -n libwindows.dylib. For each call: the share of samples in which a function is on the stack, and the innermost ones."""
import bisect
import collections
import re
import sys

names, starts = [], []
for line in open(sys.argv[2], errors="replace"):
    p = line.split(" ", 2)
    if len(p) == 3 and p[0] and p[1] in "tT":
        starts.append(int(p[0], 16))
        names.append(p[2].strip())


def name(at):
    if at[0] != "+":
        return at
    i = bisect.bisect_right(starts, int(at[1:], 16)) - 1
    return names[i] if i >= 0 else at


calls = collections.defaultdict(lambda: [0, collections.Counter(), collections.Counter()])
for line in open(sys.argv[1], errors="replace"):
    m = re.search(r"native: (\d+) of process (\d+) thread (\d+) call (\w+):(.*)", line)
    if not m:
        continue
    many, stack = int(m[1]), [name(a) for a in m[5].split()]
    c = calls[f"process {m[2]} thread {m[3]} call {m[4]}"]
    c[0] += many
    c[1][" < ".join(stack[:3])] += many
    for f in set(stack):
        c[2][f] += many
for who, (total, inner, on) in sorted(calls.items(), key=lambda c: -c[1][0]):
    if len(sys.argv) > 3 and not who.endswith(sys.argv[3]):
        continue
    print(f"{who}: {total} samples")
    for title, count in (("innermost", inner), ("on the stack", on)):
        print(f"  {title}")
        for f, n in count.most_common(14 if title == "innermost" else 24):
            print(f"    {100 * n / total:5.1f}%  {f}")
