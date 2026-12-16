"""PyInstaller entry script.

Do not freeze apps/desktop/__main__.py. PyInstaller names the entry script
__main__, and analysing the package's own __main__.py drops apps.desktop.app
from the bundle (InvalidSourceModule). That is the boot error
"No module named 'apps.desktop.app'".

The same executable also runs a parser worker, so an installed build has a
throwaway process to read a document in without a Python interpreter beside it.
"""

import sys

if __name__ == "__main__":
    if "--parse-worker" in sys.argv[1:]:
        from apps.engine.parse_worker import main as worker_main

        raise SystemExit(worker_main(sys.argv[2:]))
    if "--packaged-smoke-test" in sys.argv[1:]:
        from apps.engine.packaged_smoke import main as smoke_main

        index = sys.argv.index("--packaged-smoke-test")
        raise SystemExit(smoke_main(sys.argv[index + 1:]))
    from apps.desktop.app import main

    main()
