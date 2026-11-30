"""Narrow native adapters. Never interpret a shell command."""
import ctypes
import os
import subprocess
import uuid
from pathlib import Path


def known_folder(name):
    ids = {"Documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
           "Desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
           "Videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
           "LocalAppData": "F1B32785-6FBA-4FCF-9D55-7B8E7F157091"}
    if os.name != "nt":
        raise OSError("Windows Known Folders require Windows")
    guid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(ids[name]).bytes_le)
    pointer = ctypes.c_wchar_p()
    shell = ctypes.windll.shell32
    result = shell.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(pointer))
    if result != 0:
        raise OSError(f"Cannot resolve Windows {name}: {result}")
    try:
        return Path(pointer.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(pointer)


def open_path(path):
    if os.name != "nt":
        raise OSError("Windows shell is unavailable")
    os.startfile(str(path))
    return f"Launch requested: {path}"


def chrome_path():
    if os.name != "nt":
        raise OSError("Chrome discovery requires Windows")
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe", 0,
                                    winreg.KEY_READ | view) as key:
                    path = Path(winreg.QueryValue(key, None).strip('"'))
                    if path.is_file():
                        return path
            except OSError:
                pass
    raise FileNotFoundError("Chrome is not registered. Configure an installed executable; no fallback was opened.")


def launch(executable, args=()):
    path = Path(executable).resolve(strict=True)
    if path.suffix.lower() != ".exe":
        raise ValueError("Only registered Windows executables may be launched")
    process = subprocess.Popen([str(path), *args], shell=False)
    return {"pid": process.pid, "message": "Launch requested"}


def power(operation):
    if os.name != "nt":
        raise OSError("Windows power APIs unavailable")
    if operation == "lock":
        accepted = ctypes.windll.user32.LockWorkStation()
    elif operation == "sleep":
        if not ctypes.windll.powrprof.IsPwrSuspendAllowed():
            raise OSError("Windows reports that sleep is unsupported")
        accepted = ctypes.windll.powrprof.SetSuspendState(False, False, False)
    else:
        raise ValueError("Only sleep and lock are supported")
    if not accepted:
        raise OSError(f"Windows rejected {operation}")
    return f"Windows {operation} request accepted"
