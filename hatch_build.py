"""Point wheel builds at the checkout trees, or the copy shipped in an sdist."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        # Editable mode only needs src/ on the path. Packing the trees into
        # that wheel would install a second honepad/ next to site-packages.
        if version != "standard":
            return
        root = Path(self.root)
        force_include: dict[str, str] = build_data["force_include"]
        for name in ("langs", "problems"):
            checkout = root / name
            bundled = root / "src" / "honepad" / "_data" / name
            # Sdist force-include drops the checkout paths, so a wheel built
            # from that sdist has to read the bundled copy.
            if checkout.is_dir():
                source = checkout
            elif bundled.is_dir():
                source = bundled
            else:
                raise FileNotFoundError(checkout)
            force_include[str(source)] = f"honepad/_data/{name}"
