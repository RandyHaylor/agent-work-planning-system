"""Count server.log requests by method, normalised path (ids replaced) and status. server.log has no timestamps,
only order."""
import collections
import pathlib
import re

LOG = pathlib.Path(__file__).resolve().parent.parent / "server.log"
REQ = re.compile(r'"(GET|POST|PATCH|PUT|DELETE) (\S+) HTTP/1.1" (\d+)')


def norm(path):
    path = path.split("?")[0]
    path = re.sub(r"rev-[0-9a-f-]+", "{rev}", path)
    path = re.sub(r"ref-[0-9a-f]+", "{ref}", path)
    return re.sub(r"/\d+", "/{n}", path)


def requests():
    for line in LOG.read_text().splitlines():
        m = REQ.search(line)
        if m:
            yield m.group(1), m.group(2), m.group(3)


if __name__ == "__main__":
    c = collections.Counter((m, norm(p), s) for m, p, s in requests())
    for (m, p, s), n in sorted(c.items(), key=lambda x: -x[1]):
        print(f"{n:6d} {m} {p} {s}")
