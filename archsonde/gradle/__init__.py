# SPDX-License-Identifier: GPL-3.0-only
"""Публичный интерфейс статического анализа Gradle."""
from .analyzer import CONFIG, dependencies, gradle_graph, includes, tokens

__all__ = ["CONFIG", "dependencies", "gradle_graph", "includes", "tokens"]
