"""Check host commands without installing anything."""
import shutil
import subprocess

# The Bash runtime refuses to start without these.
REQUIRED = ("bash", "jq", "python3")
# Used by the menu and individual modules (coreutils, ncurses, iproute2);
# a missing command degrades features but does not stop the runtime.
RECOMMENDED = ("stty", "tput", "ip")
OPTIONAL = ("git", "shellcheck")
# External security tools the adapters can drive when present; always optional,
# never required to start, and never installed implicitly by the runtime.
EXTERNAL = ("nmap", "tcpdump", "john", "msfconsole")
MIN_BASH_MAJOR = 4

# Package names per manager for the installable required/recommended commands,
# used only by the opt-in bootstrap installer. External security tools are not
# listed here on purpose: they are installed by the operator, not automatically.
PACKAGES = {
    "jq": {"apt": "jq", "pkg": "jq", "dnf": "jq", "pacman": "jq", "brew": "jq"},
    "python3": {"apt": "python3", "pkg": "python", "dnf": "python3",
                "pacman": "python", "brew": "python"},
    "bash": {"apt": "bash", "pkg": "bash", "dnf": "bash", "pacman": "bash", "brew": "bash"},
    "tput": {"apt": "ncurses-bin", "pkg": "ncurses-utils", "dnf": "ncurses",
             "pacman": "ncurses", "brew": "ncurses"},
    "stty": {"apt": "coreutils", "pkg": "coreutils", "dnf": "coreutils",
             "pacman": "coreutils", "brew": "coreutils"},
    "ip": {"apt": "iproute2", "pkg": "iproute2", "dnf": "iproute", "pacman": "iproute2"},
    "git": {"apt": "git", "pkg": "git", "dnf": "git", "pacman": "git", "brew": "git"},
}

# How each manager refreshes its package index before an install. Running this
# first is what makes a fresh clone's `apt-get install jq` succeed instead of
# failing on a stale cache -- the most common first-run dependency failure.
REFRESH = {
    "apt": ["apt-get", "update"],
    "pkg": ["pkg", "update"],
    "dnf": ["dnf", "makecache"],
    "pacman": ["pacman", "-Sy"],
    "brew": ["brew", "update"],
}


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
            "optional": found(OPTIONAL), "external": found(EXTERNAL)}


def missing_required(path=None):
    """Return the required commands that are not on PATH."""
    return [name for name in REQUIRED if not shutil.which(name, path=path)]


def detect_manager(path=None):
    """Return the first supported package manager found on PATH, or None."""
    for manager in ("apt-get", "pkg", "dnf", "pacman", "brew"):
        if shutil.which(manager, path=path):
            return "apt" if manager == "apt-get" else manager
    return None


def install_plan(names, manager):
    """Return (packages, command) to install *names* with *manager*.

    Unknown or unmapped commands are skipped. The command is returned as an
    argv list for the caller to run; this function installs nothing itself.
    """
    packages = []
    for name in names:
        mapping = PACKAGES.get(name, {})
        if manager in mapping:
            packages.append(mapping[manager])
    if not packages:
        return [], []
    base = {
        "apt": ["apt-get", "install", "-y"],
        "pkg": ["pkg", "install", "-y"],
        "dnf": ["dnf", "install", "-y"],
        "pacman": ["pacman", "-S", "--noconfirm"],
        "brew": ["brew", "install"],
    }[manager]
    return packages, base + packages


def refresh_command(manager):
    """Return the argv that refreshes *manager*'s package index, or []."""
    return list(REFRESH.get(manager, []))


def install_commands(names, manager, use_sudo=False):
    """Return the ordered argv commands to install *names* with *manager*.

    The list is ``[refresh, install]`` (refresh omitted when the manager has
    none). ``use_sudo`` prefixes each command with ``sudo`` for a non-root
    operator. Returns ``[]`` when nothing is installable, so callers can treat
    an empty result as "nothing to do". Runs nothing itself.
    """
    _packages, install = install_plan(names, manager)
    if not install:
        return []
    commands = []
    refresh = refresh_command(manager)
    if refresh:
        commands.append(refresh)
    commands.append(install)
    if use_sudo:
        commands = [["sudo"] + command for command in commands]
    return commands
