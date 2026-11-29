"""Build the local bidready-defence model: llama3.1:8b with the checker instructions and the
compliance checklist built into its Modelfile, so the app sends no rules at run time.

Usage: python scripts/build_model.py   (writes model/Modelfile, then runs `ollama create`)
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from checklist import LIBRARY  # noqa: E402
from tender import SYSTEM  # noqa: E402

NAME = "bidready-defence"
BASE = "llama3.1:8b"


def modelfile() -> str:
    knowledge = "\n".join(
        f"- {key} {check.topic}: {check.text} Background: {check.background} Source: {check.source}."
        for key, check in LIBRARY.items()
    )
    system = (
        f"{SYSTEM}\n\nUK DEFENCE PROCUREMENT COMPLIANCE CHECKLIST (built into this model). When the requirement is a "
        f"checklist item C01-C22, judge the supplier passages against it in the same way:\n{knowledge}"
    )
    return f'FROM {BASE}\nPARAMETER temperature 0\nPARAMETER num_ctx 8192\nSYSTEM """{system}"""\n'


if __name__ == "__main__":
    path = ROOT / "model" / "Modelfile"
    path.write_text(modelfile(), encoding="utf-8")
    subprocess.run(["ollama", "create", NAME, "-f", str(path)], check=True)
    print(f"Built {NAME} from {BASE}")
