"""Say one waiting study, on Saturdays: the first name in `data/directory/study-queue.txt` that has not been said."""
import sys
from datetime import date
from pathlib import Path
from typing import List, Mapping, Optional

from analysis.directory import links, publish_study

QUEUE = Path(__file__).resolve().parents[2] / "data" / "directory" / "study-queue.txt"


def names(path: Path = QUEUE) -> List[str]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def said(held: Mapping, name: str) -> bool:
    study = publish_study.STUDIES[name]
    return any(links.record(held, study.ID, p).get("id") for p in links.PLATFORMS)


def next_one(held: Mapping, path: Path = QUEUE) -> Optional[str]:
    for name in names(path):
        if name not in publish_study.STUDIES:
            raise SystemExit("the queue names a study that does not exist: " + name)
        if not said(held, name):
            return name
    return None


def main(argv=None, today: date = None, path: Path = QUEUE) -> int:
    today = today or date.today()
    if today.weekday() != 5:
        print("studies are said on Saturdays; today is not one")
        return 0
    name = next_one(links.load(), path)
    if name is None:
        print("no study is waiting")
        return 0
    return publish_study.main([name])


if __name__ == "__main__":
    sys.exit(main())
