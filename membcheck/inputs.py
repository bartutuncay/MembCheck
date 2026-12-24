"""Shared input format for the browser and command line."""

from dataclasses import asdict
from importlib.resources import files
import json
from pathlib import Path

from .model import Concrete, Panel, Reinforcement


def example() -> dict:
    return json.loads(files("membcheck").joinpath("pv20.json").read_text(encoding="utf8"))


def read_panel(path: Path, model: str | None = None) -> Panel:
    config = json.loads(path.read_text(encoding="utf-8-sig"))
    return panel_from_dict(config, model)


def panel_from_dict(config: dict, model: str | None = None) -> Panel:
    if not isinstance(config, dict):
        raise ValueError("The panel file must contain a JSON object.")
    config = config.copy()
    concrete = config.pop("concrete", {})
    if not isinstance(concrete, dict):
        raise ValueError("The concrete settings must be a JSON object.")
    if model is not None:
        concrete = dict(concrete, model=model)
    panel = Panel(
        Concrete(**concrete),
        Reinforcement(**config.pop("steel_x")),
        Reinforcement(**config.pop("steel_y")),
        **config,
    )
    for section in asdict(panel).values():
        for value in section.values() if isinstance(section, dict) else (section,):
            if isinstance(value, bool):
                raise ValueError("Use numbers for panel properties.")
    return panel
