import sys

import pytest

from apps.engine.windows_secrets import protect, unprotect


@pytest.mark.skipif(sys.platform != "win32", reason="Uses the real Windows DPAPI")
def test_windows_protection_round_trip():
    source = "temporary test token".encode("utf-8")
    protected = protect(source)
    assert source not in protected
    assert unprotect(protected) == source
    with pytest.raises(OSError):
        unprotect(b"not a DPAPI blob")
