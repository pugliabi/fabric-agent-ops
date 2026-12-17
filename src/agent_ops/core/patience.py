"""Waiting for a Fabric SQL database to wake up. Standard library only: embedded in both notebooks."""

import time


def patiently(work, tries=10, wait=15):
    """Run work until it succeeds. An idle database pauses, and refuses logins for a while after it is woken."""
    for attempt in range(1, tries + 1):
        try:
            return work()
        except Exception as e:  # the driver's error type depends on how notebookutils connects
            if attempt == tries:
                raise
            print(f"The registry did not answer, try {attempt} of {tries}: {str(e)[:200]}")
            time.sleep(wait)
