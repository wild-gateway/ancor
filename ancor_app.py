#!/usr/bin/env python3
"""Entry point for Ancor.

    Ancor              the window
    Ancor --agent      one scheduler round, no window (started by launchd)
    Ancor --run <id>   run one backup now, no window
"""
import sys

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-psn_")]
    if args[:1] in (["--agent"], ["--run"]):
        from ancor.agent import main as agent_main
        sys.exit(agent_main(args))
    from ancor.app import main
    main()
