import os
import shutil
import subprocess


def run_privileged(cmd, use_pkexec=True):
    """
    Run a command, optionally prepending pkexec for privilege escalation.

    Args:
        cmd: list of command arguments
        use_pkexec: if True and pkexec is available, prepend pkexec

    Returns:
        subprocess.CompletedProcess result
    """
    if use_pkexec and shutil.which("pkexec"):
        cmd = ["pkexec"] + list(cmd)
    else:
        cmd = list(cmd)

    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=30,
    )


def check_root():
    """Returns True if the current process is running as root."""
    return os.geteuid() == 0
