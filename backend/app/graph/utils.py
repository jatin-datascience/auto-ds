from pathlib import Path                          # modern, cross-platform file paths

DATA_DIR = Path("data/runs")                      # relative to backend/ (always run commands from there)


def get_run_dir(state) -> Path:
    """Folder where this run saves its files, e.g. data/runs/test/"""
    run_dir = DATA_DIR / state.get("run_id", "local")  # "local" if no run_id was given
    run_dir.mkdir(parents=True, exist_ok=True)    # create it (and parents); no error if it exists
    return run_dir