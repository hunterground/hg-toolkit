"""Setuptools entry point that bundles ``docs/`` into the ``hg`` package.

The canonical Markdown documentation lives in ``docs/`` at the repository
root so GitHub and contributors read it naturally. When building a wheel (or
``build/lib``), copy it into ``hg/docsite/bundled`` *before* ``build_py``
collects package data, so ``hg docs`` also works from a wheel install without
adding a second copy of the Markdown files to the source tree.
"""

from __future__ import annotations

from pathlib import Path
from setuptools import setup
from setuptools.command.build_py import build_py
import shutil


class BuildPyWithDocs(build_py):
    def run(self) -> None:
        project_root = Path(__file__).resolve().parent
        docs_src = project_root / "docs"
        if docs_src.is_dir():
            bundled_dest = Path(self.build_lib) / "hg" / "docsite" / "bundled"
            if bundled_dest.exists():
                shutil.rmtree(bundled_dest)
            shutil.copytree(
                docs_src,
                bundled_dest,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
            )
        super().run()


setup(cmdclass={"build_py": BuildPyWithDocs})
