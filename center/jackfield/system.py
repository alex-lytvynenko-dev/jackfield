"""What the control center asks of the computer it runs on: where secrets are kept and where other programs are. One place for what
differs between macOS, Windows and Linux."""
import contextlib
import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading

WINDOWS = sys.platform == "win32"
LINUX = sys.platform.startswith("linux")
NAME = "windows" if WINDOWS else "linux" if LINUX else "mac"     # the page names the computer accordingly, see i18n.js
DIRECT = not WINDOWS                        # whether the analyzer can use this computer's own Ethernet port
PORT_HELPER = "/run/jackfield-port.sock" if LINUX else "/var/run/jackfield.sock"       # is there when that port has been set up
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
    if LINUX:
        return next(filter(None, map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge",
                                                    "microsoft-edge-stable", "brave-browser", "brave"))), None)
    return first(f"{folder}/{name}.app/Contents/MacOS/{name}" for folder in ("/Applications", os.path.expanduser("~/Applications"))
                 for name in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium", "Google Chrome Canary"))


def work_folder(program):
    """Where the browser can read and write, None for anywhere. One from the Snap Store, as on Ubuntu, sees neither /tmp nor hidden folders."""
    if not (LINUX and program.startswith("/snap/")):
        return None
    folder = os.path.expanduser(f"~/snap/{os.path.basename(program)}/common")
    os.makedirs(folder, exist_ok=True)
    return folder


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


class _Keyring:
    """The keyring of the Linux desktop, through secret-tool. Without one, a file that only this account can read."""

    def __init__(self):
        self.file = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "jackfield", "secrets.json")
        self.lock = threading.Lock()

    @staticmethod
    def _tool(verb, name, *options, secret=""):
        try:        # the desktop may ask for the password of the keyring meanwhile
            p = subprocess.run(["secret-tool", verb, *options, "service", SERVICE, "account", name], capture_output=True, text=True, timeout=60, input=secret)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return p.stdout.strip() if p.returncode == 0 else None

    def _in_file(self):
        try:
            with open(self.file, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _to_file(self, name, secret):
        with self.lock:
            old = self._in_file()
            new = {k: v for k, v in {**old, name: secret}.items() if v is not None}
            if new == old:
                return
            os.makedirs(os.path.dirname(self.file), mode=0o700, exist_ok=True)
            with contextlib.suppress(FileNotFoundError):
                os.unlink(self.file + ".new")
            with open(os.open(self.file + ".new", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
                json.dump(new, f)
            os.replace(self.file + ".new", self.file)

    def read(self, name):
        return self._in_file().get(name) or self._tool("lookup", name) or None

    def save(self, name, secret):
        in_keyring = self._tool("store", name, f"--label=Jackfield: {name}", secret=secret) is not None and self._tool("lookup", name) == secret
        self._to_file(name, None if in_keyring else secret)
        return True

    def forget(self, name):
        self._tool("clear", name)
        self._to_file(name, None)


_vault = _CredentialManager() if WINDOWS else _Keyring() if LINUX else _Keychain()


def secrets_file():
    """The file with the secrets that no keyring took, or None."""
    return _vault.file if LINUX and _vault._in_file() else None


def read_secret(name):
    """None when there is none."""
    try:
        return _vault.read(name)
    except FileNotFoundError:       # a system without the program "security"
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
