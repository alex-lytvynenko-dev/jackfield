"""What the control center asks of the computer it runs on: where secrets are kept and where other programs are. One place for what
differs between macOS and Windows."""
import contextlib
import ctypes
import os
import shutil
import subprocess
import sys

WINDOWS = sys.platform == "win32"
NAME = "windows" if WINDOWS else "mac"      # the page names the computer accordingly, see i18n.js
DIRECT = not WINDOWS                        # whether the analyzer can use this computer's own Ethernet port
SERVICE = "jackfield"


def data_folder():
    """Where the data is kept: not with the program, so that removing or replacing that leaves it alone."""
    if WINDOWS:     # not in AppData: what the Python of the Microsoft Store puts there goes away with that Python
        return os.path.join(os.path.expanduser("~"), "Jackfield")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Jackfield")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "jackfield")


def show_folder(path):
    if WINDOWS:
        os.startfile(path)
    else:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", path], capture_output=True, timeout=20)


def first(paths):
    return next((p for p in paths if p and os.path.isfile(p)), None)


def programs(*paths):
    """Each path in the folders where Windows keeps programs: for everybody, 32-bit ones, for this user."""
    folders = [os.environ.get(v) for v in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    return [os.path.join(f, p) for p in paths for f in dict.fromkeys(folders) if f]


def ssh():
    """The command. On Windows the one that comes with it also when it is not in the PATH."""
    return not shutil.which("ssh") and WINDOWS and first([os.path.expandvars(r"%SystemRoot%\System32\OpenSSH\ssh.exe")]) or "ssh"


def claude():
    if WINDOWS:     # not claude.cmd: a batch file garbles the quotes in what it is given
        return shutil.which("claude.exe") or first([os.path.expanduser(r"~\.local\bin\claude.exe"),
                                                    os.path.expandvars(r"%APPDATA%\npm\node_modules\@anthropic-ai\claude-code\bin\claude.exe")])
    return shutil.which("claude") or first([os.path.expanduser("~/.local/bin/claude"), "/opt/homebrew/bin/claude", "/usr/local/bin/claude"])


def tailscale():
    return shutil.which("tailscale") or first(programs(r"Tailscale\tailscale.exe") if WINDOWS else
                                              ["/Applications/Tailscale.app/Contents/MacOS/Tailscale", "/opt/homebrew/bin/tailscale", "/usr/local/bin/tailscale"])


def browser():
    """One that can print a page into a PDF."""
    if WINDOWS:
        return first(programs(r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe",
                              r"BraveSoftware\Brave-Browser\Application\brave.exe", r"Chromium\Application\chrome.exe"))
    return first(f"{folder}/{name}.app/Contents/MacOS/{name}" for folder in ("/Applications", os.path.expanduser("~/Applications"))
                 for name in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium", "Google Chrome Canary"))


# ---------------------------------------------------------------- secrets: printable ASCII text under a name

class _Keychain:
    """The Keychain of the Mac."""

    def read(self, name):
        p = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-a", name, "-w"], capture_output=True, text=True)
        return p.stdout.strip() if p.returncode == 0 else None

    def save(self, name, secret):
        # Through standard input, so that it never shows up in the process list.
        p = subprocess.run(["security", "-i"], capture_output=True, text=True, input=f'add-generic-password -U -s {SERVICE} -a {name} -w "{secret}"\n')
        return p.returncode == 0

    def forget(self, name):
        subprocess.run(["security", "delete-generic-password", "-s", SERVICE, "-a", name], capture_output=True)


class _CredentialManager:
    """The Credential Manager of Windows, where the entries are called jackfield/NAME."""
    GENERIC, THIS_COMPUTER = 1, 2

    def __init__(self):
        from ctypes import wintypes as w

        class Credential(ctypes.Structure):
            _fields_ = [("Flags", w.DWORD), ("Type", w.DWORD), ("TargetName", w.LPWSTR), ("Comment", w.LPWSTR), ("LastWritten", w.FILETIME),
                        ("CredentialBlobSize", w.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_char)), ("Persist", w.DWORD),
                        ("AttributeCount", w.DWORD), ("Attributes", w.LPVOID), ("TargetAlias", w.LPWSTR), ("UserName", w.LPWSTR)]
        self.Credential, self.api = Credential, ctypes.WinDLL("advapi32", use_last_error=True)
        self.api.CredReadW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.POINTER(ctypes.POINTER(Credential))]
        self.api.CredWriteW.argtypes = [ctypes.POINTER(Credential), w.DWORD]
        self.api.CredDeleteW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD]
        self.api.CredFree.argtypes, self.api.CredFree.restype = [w.LPVOID], None

    def read(self, name):
        found = ctypes.POINTER(self.Credential)()
        if not self.api.CredReadW(f"{SERVICE}/{name}", self.GENERIC, 0, ctypes.byref(found)):
            return None
        try:
            return ctypes.string_at(found.contents.CredentialBlob, found.contents.CredentialBlobSize).decode("ascii", "replace")
        finally:
            self.api.CredFree(found)

    def save(self, name, secret):
        data = secret.encode("ascii")
        new = self.Credential(Type=self.GENERIC, TargetName=f"{SERVICE}/{name}", UserName=name, Persist=self.THIS_COMPUTER,
                              CredentialBlobSize=len(data), CredentialBlob=ctypes.create_string_buffer(data, len(data)))
        return bool(self.api.CredWriteW(ctypes.byref(new), 0))

    def forget(self, name):
        self.api.CredDeleteW(f"{SERVICE}/{name}", self.GENERIC, 0)


_vault = _CredentialManager() if WINDOWS else _Keychain()


def read_secret(name):
    """None when there is none."""
    try:
        return _vault.read(name)
    except FileNotFoundError:       # neither macOS nor Windows
        return None


def save_secret(name, secret):
    """Whether it is really there now."""
    try:
        return _vault.save(name, secret) and _vault.read(name) == secret
    except FileNotFoundError:
        return False


def forget_secret(name):
    with contextlib.suppress(FileNotFoundError):
        _vault.forget(name)
