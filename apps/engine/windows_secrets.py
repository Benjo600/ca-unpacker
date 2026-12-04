"""Small current-user Windows DPAPI wrapper for local authentication secrets."""

from __future__ import annotations

import sys


def _transform(value: bytes, *, decrypt: bool) -> bytes:
    if sys.platform != "win32":
        raise OSError("Windows secret storage is unavailable.")

    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]

    buffer = ctypes.create_string_buffer(value)
    source = Blob(len(value), ctypes.cast(buffer, ctypes.c_void_p))
    target = Blob()
    pointer = ctypes.POINTER(Blob)
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    free = kernel32.LocalFree
    free.argtypes = (ctypes.c_void_p,)
    free.restype = ctypes.c_void_p
    function = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    function.argtypes = (
        pointer, ctypes.c_void_p, pointer, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, pointer,
    )
    function.restype = wintypes.BOOL
    # UI_FORBIDDEN, with no LOCAL_MACHINE flag: keep the secret user-scoped.
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        ctypes.memset(target.data, 0, target.size)
        free(target.data)


def protect(value: bytes) -> bytes:
    return _transform(value, decrypt=False)


def unprotect(value: bytes) -> bytes:
    return _transform(value, decrypt=True)
