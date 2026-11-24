"""Auto-recovery for the USB mic dropping out behind the Dell monitor's hub chain.

Restarting the hub requires admin rights (pnputil /restart-device), so the actual
restart runs via a pre-registered Scheduled Task (Speech2Text_USBRecover, created
once with "run with highest privileges") instead of elevating this process directly.
"""

import subprocess
import time

TASK_NAME = "Speech2Text_USBRecover"
COOLDOWN_SECONDS = 10  # re-enumeration takes a few seconds; don't restart on top of itself

_last_trigger_time = 0.0


def trigger() -> str:
    """Ask the scheduled task to restart the webcam's USB hub.

    Returns "triggered", "cooling_down" (a restart from moments ago is still
    settling — retrying immediately would just reset that one), or "failed".
    """
    global _last_trigger_time

    if time.monotonic() - _last_trigger_time < COOLDOWN_SECONDS:
        return "cooling_down"

    try:
        subprocess.run(
            ["schtasks", "/run", "/tn", TASK_NAME],
            check=True,
            capture_output=True,
            timeout=10,
        )
        _last_trigger_time = time.monotonic()
        return "triggered"
    except Exception:
        return "failed"
