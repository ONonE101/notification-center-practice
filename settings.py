from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parent


def read_config(path=None):
    with (ROOT / "config.example.toml").open("rb") as source:
        config = tomllib.load(source)
    local_file = Path(path) if path else ROOT / "config.toml"
    if local_file.is_file():
        with local_file.open("rb") as source:
            for section, values in tomllib.load(source).items():
                config.setdefault(section, {}).update(values)
    config["app"]["log_file"] = ROOT / config["app"]["log_file"]
    return config
