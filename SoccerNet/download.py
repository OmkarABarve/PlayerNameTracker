import subprocess
import sys
from pathlib import Path

REPO_ID = "SoccerNet/SoccerNet_raw_HQ"
LOCAL_DIR = "./data/soccernet"


def main() -> None:
    if len(sys.argv) != 2:
        print(
            'Usage: python SoccerNet/download.py "EXACT_MATCH_PATH"',
            file=sys.stderr,
        )
        sys.exit(2)

    match_path = sys.argv[1].strip().strip('"').rstrip("/")
    files = [
        f"{match_path}/1_720p.mkv",
        f"{match_path}/2_720p.mkv",
    ]
    Path(LOCAL_DIR).mkdir(parents=True, exist_ok=True)

    command = [
        "hf",
        "download",
        REPO_ID,
        *files,
        "--repo-type",
        "dataset",
        "--revision",
        "videos-720p",
        "--local-dir",
        LOCAL_DIR,
    ]
    print(" ".join(f'"{part}"' if " " in part else part for part in command))
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
