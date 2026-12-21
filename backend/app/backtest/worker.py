import os
import resource
import sys

from .jobs import execute, finish


def main(key):
    os.nice(10)
    limit = 3 * 1024**3
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    try:
        execute(key)
    except InterruptedError:
        return
    except Exception as e:
        reason = str(e)[:150] if isinstance(e, ValueError) else type(e).__name__
        finish(key, "已失败", reason)


if __name__ == "__main__":
    main(sys.argv[1])
