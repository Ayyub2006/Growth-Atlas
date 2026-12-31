import os
import stat
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "vpn_setup.sh"
SECRET = "S3cretValue123"


def run(tmp_path, stdin, existing=""):
    env_file = tmp_path / ".env"
    env_file.write_text(existing)
    result = subprocess.run(
        ["bash", str(SCRIPT)], check=False, input=stdin, text=True, capture_output=True,
        env={**os.environ, "ENV_FILE": str(env_file), "VPN_NO_START": "1"},
    )  # fmt: skip
    return result, env_file


def test_credentials_are_written_to_a_private_env_file_and_never_echoed(tmp_path):
    result, env_file = run(
        tmp_path,
        f"nash_user\n{SECRET}\n",
        existing="DATABASE_URL=postgresql://x\nOPENVPN_USER=old\n",
    )
    text = env_file.read_text()
    assert result.returncode == 0
    assert (
        f"OPENVPN_PASSWORD='{SECRET}'" in text
        and "OPENVPN_USER='nash_user'" in text
        and "OPENVPN_USER=old" not in text
    )
    assert (
        "DATABASE_URL=postgresql://x" in text
        and "ATLAS_VPN_PROXY_URL=http://127.0.0.1:8888" in text
    )
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    assert SECRET not in result.stdout + result.stderr


def test_empty_credentials_or_a_single_quote_are_refused_and_leave_the_file_untouched(tmp_path):
    for stdin in ("\n\n", "user\n\n", "user\npa'ss\n"):
        result, env_file = run(tmp_path, stdin, existing="KEEP=1\n")
        assert result.returncode != 0 and env_file.read_text() == "KEEP=1\n"


def test_shell_metacharacters_in_the_password_are_stored_literally_and_never_executed(tmp_path):
    nasty = "ab;touch pwned&(c)$d#e`f\\g h"
    result, env_file = run(tmp_path, f"user\n{nasty}\n")
    assert (
        result.returncode == 0 and not (tmp_path / "pwned").exists() and not Path("pwned").exists()
    )
    reread = subprocess.run(
        ["bash", "-c", f'. {env_file}; printf %s "$OPENVPN_PASSWORD"'],
        capture_output=True,
        text=True,
        check=False,
    )
    assert reread.stdout == nasty and nasty not in result.stdout + result.stderr
