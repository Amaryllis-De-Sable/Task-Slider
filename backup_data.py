"""打包前把各处的 tasks.json 复制到 backup/，防止重新打包误删数据。"""
import os
import shutil
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "backup"
STAMP = time.strftime("%Y%m%d-%H%M%S")

SOURCES = {
    "data": ROOT / "data" / "tasks.json",
    "legacy": ROOT / "dist" / "Task Slider" / "TodoBubblesData" / "tasks.json",
}
for key, env in (("appdata", "APPDATA"), ("localappdata", "LOCALAPPDATA")):
    base = os.environ.get(env)
    if base:
        SOURCES[key] = Path(base) / "TodoBubbles" / "tasks.json"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for label, path in SOURCES.items():
        try:
            if path.is_file():
                target = OUT / f"prebuild-{label}-{STAMP}.json"
                shutil.copy2(path, target)
                print(f"backed up: {target}")
        except OSError:
            continue


if __name__ == "__main__":
    main()
