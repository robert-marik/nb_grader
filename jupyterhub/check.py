#!/usr/bin/env python3
"""Default nbcheck script: review the notebook with nb_grader (Gemini, rules in skill.md).

stdin = notebook JSON, env NBCHECK_PATH = its path; stdout = Markdown report;
error -> message on stderr, exit 1. The Gemini key is the user's own key from NBI.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root with grader/ and skill.md
from grader.export import review_to_markdown  # noqa: E402
from grader.notebook import parse_notebook  # noqa: E402
from grader.review import ReviewError, load_skill, review_document  # noqa: E402


def nbi_properties(path: str) -> dict:
    """{id: value} of chat_model properties in an NBI config.json, {} if missing."""
    try:
        props = json.loads(Path(path).expanduser().read_text())["chat_model"]["properties"]
        return {p["id"]: p.get("value") for p in props}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def main() -> None:
    user = nbi_properties("~/.jupyter/nbi/config.json")
    system = nbi_properties("/opt/tljh/user/share/jupyter/nbi/config.json")
    key = user.get("api_key") or os.environ.get("GEMINI_API_KEY")
    if not key:
        sys.exit("Chybí API klíč Gemini. Nastavte ho v levém panelu Notebook Intelligence → Settings.")
    model = user.get("model_id") or system.get("model_id") or "gemini-3.1-flash-lite"

    name = Path(os.environ.get("NBCHECK_PATH") or "notebook.ipynb").name
    doc = parse_notebook(name, sys.stdin.buffer.read())
    if doc.error:
        sys.exit(doc.error)
    try:
        result = review_document(key, model, load_skill(), doc)
    except ReviewError as exc:
        sys.exit(str(exc))

    print(review_to_markdown(result.review, include_checklist=True))
    print(f"\n---\n*Model {result.model}, {result.seconds:.0f} s. Kontrolu dělá jazykový model, může se mýlit.*")


if __name__ == "__main__":
    main()
