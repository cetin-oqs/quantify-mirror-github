# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
Backend package for compilation and hardware backends.

The package root intentionally exposes only lightweight, stable entry points.
Backend-specific functionality should be imported from the relevant subpackage.
"""

from .graph_compilation import SerialCompiler

__all__ = ["SerialCompiler"]
