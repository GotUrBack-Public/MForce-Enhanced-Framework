"""Check host commands without installing anything."""
import shutil
import subprocess

# The Bash runtime refuses to start without these.
REQUIRED = ("bash", "jq", "python3")
# Used by the menu and individual modules (coreutils, ncurses, iproute2);
# a missing command degrades features but does not stop the runtime.
RECOMMENDED = ("stty", "tput", "ip")
OPTIONAL = ("git", "shellcheck")
MIN_BASH_MAJOR = 4


def bash_major(path=None):
    """Return the major version of the bash found on PATH, or None."""
    bash = shutil.which("bash", path=path)
    if not bash:
        return None
    try:
        result = subprocess.run([bash, "-c", 'printf %s "${BASH_VERSINFO[0]}"'],
                                capture_output=True, text=True, timeout=5,
                                stdin=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    value = result.stdout.strip()
    return int(value) if value.isdigit() else None


def inspect(path=None):
    """Report which commands are found; ``path`` overrides $PATH for tests."""
    def found(names):
        return {name: bool(shutil.which(name, path=path)) for name in names}
    return {"required": found(REQUIRED), "recommended": found(RECOMMENDED),
            "optional": found(OPTIONAL)}
