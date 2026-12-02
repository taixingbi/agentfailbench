"""Read the model-call count a P8 GPU step reported (last top-level JSON object in its log)."""

import json
import sys
from pathlib import Path

txt = Path(f"results/tables/p8/step_{sys.argv[1]}.log").read_text(errors="ignore")
i = txt.rfind("\n{")
obj = {}
if i >= 0:
    try:
        obj = json.loads(txt[i + 1 :])
    except json.JSONDecodeError:
        obj = {}
print(int(obj.get("own_calls", obj.get("calls", 0)) or 0))
