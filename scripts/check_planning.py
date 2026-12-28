"""Check M00 planning deliverables and their local Markdown links."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = (
    "AGENTS.md", "PLAN.md", "PROGRESS.md", "RESEARCH.md", "README.md",
    "docs/IMPLEMENTATION_TASKS.md", "docs/RELEASE_CHECKLIST.md",
    "docs/architecture/ARCHITECTURE.md", "docs/architecture/DATA_FLOW.md",
    "docs/architecture/DECISIONS.md", "docs/contracts/CONTRACTS.md",
    "docs/security/THREAT_MODEL.md", "docs/security/EXECUTION_ISOLATION.md",
    "docs/algorithms/ALTERNATIVE_HISTORY.md", "docs/algorithms/SEARCH_STRATEGIES.md",
    "docs/experiments/EXPERIMENT_PROTOCOL.md",
)

def main() -> None:
    errors = []
    for name in REQUIRED:
        path = ROOT / name
        if not path.is_file() or not path.read_text(encoding="utf-8").strip():
            errors.append(f"missing or empty: {name}")
            continue
        for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            if not link.startswith(("https://", "http://", "#")):
                target = path.parent / link.split("#", 1)[0]
                if not target.exists():
                    errors.append(f"{name}: missing link {link}")
    plan = (ROOT / "PLAN.md").read_text(encoding="utf-8")
    for number in range(25):
        if f"M{number:02}" not in plan:
            errors.append(f"missing milestone M{number:02}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {len(REQUIRED)} planning files, local links and 25 milestone IDs.")

if __name__ == "__main__":
    main()
