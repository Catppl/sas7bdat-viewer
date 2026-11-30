"""Optional per-user Windows association support for SAS dataset files."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

SAS_EXTENSIONS = (".sas7bdat", ".xpt")
SAS_PROG_ID = "SASDataViewer.sas"


def _association_path(value: str) -> str:
    # Keep Windows drive-qualified paths intact when the helper is unit-tested
    # on another host; real Windows paths are already absolute here.
    if len(value) >= 2 and value[1] == ":":
        return value
    return str(Path(value).resolve())


def application_command() -> str:
    """Return the command Windows should use for a file association."""
    executable = _association_path(sys.executable)
    if getattr(sys, "frozen", False):
        return f'"{executable}" "%1"'
    script = _association_path(sys.argv[0])
    return f'"{executable}" "{script}" "%1"'


def _command_executable(command: str) -> str:
    value = command.strip()
    if value.startswith('"'):
        return value[1:].split('"', 1)[0]
    return value.split(maxsplit=1)[0] if value else ""


def _same_executable(left: str, right: str) -> bool:
    def normalized(value: str) -> str:
        return os.path.normpath(value.strip().strip('"')).replace("/", "\\").casefold()

    return bool(left and right) and normalized(left) == normalized(right)


def _registry_module() -> Any | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg
    except ImportError:
        return None
    return winreg


def _query_default_command(winreg: Any, extension: str) -> str | None:
    """Read the effective command for one SAS extension from the current user."""
    user_choice_path = (
        "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\"
        f"{extension}\\UserChoice"
    )
    prog_id: str | None = None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, user_choice_path) as key:
            prog_id = str(winreg.QueryValueEx(key, "ProgId")[0])
    except OSError:
        pass

    if not prog_id:
        try:
            with winreg.OpenKey(
                winreg.HKEY_CLASSES_ROOT, extension
            ) as key:
                prog_id = str(winreg.QueryValueEx(key, "")[0])
        except OSError:
            return None

    try:
        with winreg.OpenKey(
            winreg.HKEY_CLASSES_ROOT,
            rf"{prog_id}\shell\open\command",
        ) as key:
            return str(winreg.QueryValueEx(key, "")[0])
    except OSError:
        return None


def is_default_sas_application() -> bool:
    """Return whether this executable handles both SAS dataset extensions."""
    winreg = _registry_module()
    if winreg is None:
        return True
    executable = _command_executable(application_command())
    return all(
        (command := _query_default_command(winreg, extension)) is not None
        and _same_executable(_command_executable(command), executable)
        for extension in SAS_EXTENSIONS
    )


def register_sas_association() -> None:
    """Register both SAS dataset extensions for the current user."""
    winreg = _registry_module()
    if winreg is None:
        raise RuntimeError("Windows file associations are only available on Windows.")
    command = application_command()
    for extension in SAS_EXTENSIONS:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            rf"Software\Classes\{extension}",
            0,
            winreg.KEY_WRITE,
        ) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, SAS_PROG_ID)
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        rf"Software\Classes\{SAS_PROG_ID}",
        0,
        winreg.KEY_WRITE,
    ) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "SASDataViewer SAS Dataset")
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        rf"Software\Classes\{SAS_PROG_ID}\DefaultIcon",
        0,
        winreg.KEY_WRITE,
    ) as key:
        winreg.SetValueEx(
            key,
            "",
            0,
            winreg.REG_SZ,
            f'"{_association_path(sys.executable)}",0',
        )
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        rf"Software\Classes\{SAS_PROG_ID}\shell\open\command",
        0,
        winreg.KEY_WRITE,
    ) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, command)

    # Tell Explorer to refresh its association cache.  Windows may still require
    # the user to confirm in Default Apps when another UserChoice is protected.
    try:
        import ctypes

        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except (AttributeError, ImportError, OSError):
        pass
