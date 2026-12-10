"""Run the read-only Windows accessibility probe for Teams call controls."""

import asyncio
import os
from pathlib import Path
import subprocess


async def observe_call_status(accept, stopped, *, on_chat=None):
    powershell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    script = Path(__file__).with_suffix(".ps1")
    while not stopped():
        process = None
        try:
            process = await asyncio.create_subprocess_exec(
                str(powershell), "-NoProfile", "-NonInteractive", "-Mta", "-File", str(script),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            while not stopped():
                async with asyncio.timeout(6):
                    signal = await process.stdout.readline()
                if not signal:
                    break
                status = signal.strip().decode("ascii", errors="ignore")
                if status in {"idle", "active", "ringing", "unknown"}:
                    accept(status)
                elif status == "chat" and on_chat is not None:
                    on_chat()
        except OSError:
            pass
        finally:
            if process is not None and process.returncode is None:
                try:
                    process.terminate()
                except ProcessLookupError:
                    pass
                await process.wait()
            if not stopped():
                accept("unknown")
        for _ in range(10):
            if stopped():
                break
            await asyncio.sleep(.25)
