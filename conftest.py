# -*- coding: utf-8 -*-
"""Pytest bootstrap: run PySide6 GUI tests headlessly.

Many tests construct a QApplication at import time. On machines without a
display (CI, Cloud Agents) Qt aborts unless an offscreen platform plugin is
selected, so default to it while still honoring an explicit override.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
