"""Export the actual compiled graph locally."""
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import ROOT
from app.workflows.lead_graph import compile_graph


def main() -> None:
    diagram = compile_graph().get_graph().draw_mermaid()
    (ROOT / "docs/langgraph_workflow.mmd").write_text(diagram, encoding="utf8")
    print("Generated docs/langgraph_workflow.mmd")


if __name__ == "__main__":
    main()
