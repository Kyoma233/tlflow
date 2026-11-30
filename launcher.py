#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""launcher.py — exe 入口：默认开窗口；带 --cli 参数时走命令行流程。"""
import os
import sys
import tempfile


def _ensure_std_streams():
    """--windowed 打包后没有控制台，stdout 为 None，这里兜底到日志文件。"""
    log = os.path.join(tempfile.gettempdir(), "tlflow_cli.log")
    if sys.stdout is None:
        sys.stdout = open(log, "a", encoding="utf-8", buffering=1)
    if sys.stderr is None:
        sys.stderr = sys.stdout


def main():
    _ensure_std_streams()
    argv = sys.argv[1:]
    if argv and argv[0] == "--cli":
        sys.argv = [sys.argv[0]] + argv[1:]
        from tlflow.cli import main as cli_main
        return cli_main()
    from tlflow.app import main as gui_main
    return gui_main()


if __name__ == "__main__":
    sys.exit(main() or 0)

