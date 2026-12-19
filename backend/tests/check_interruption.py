"""Manual network drill. Interrupt only the process-owned test socket."""

import socket

from app.stream import TOPIC, connect, run

broken = False


def dial(*args, **kwargs):
    global broken
    client = connect(*args, **kwargs)
    if not broken:
        recv = client.recv

        def interrupt(*a, **kw):
            global broken
            raw = recv(*a, **kw)
            import gzip

            msg = gzip.decompress(raw).decode() if isinstance(raw, bytes) else raw
            if TOPIC in msg:
                broken = True
                client.socket.shutdown(socket.SHUT_RDWR)
            return raw

        client.recv = interrupt
    return client


result = run(60, dial=dial)
assert (
    broken
    and result["ack"] >= 2
    and result["errors"] == 1
    and result["heartbeat"] > 0
    and result["trade"] > 1
)
