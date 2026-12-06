"""CLI for connecting Gmail and checking for application replies."""

from __future__ import annotations

from .config import AppConfig
from .tracker.gmail import GmailError, connect, disconnect
from .tracker.replies import sync_replies


def add_parsers(sub) -> None:
    parser = sub.add_parser("replies", help="Track application replies from Gmail")
    commands = parser.add_subparsers(dest="replies_cmd", required=True)
    commands.add_parser("connect", help="Authorize read-only Gmail access in a browser")
    commands.add_parser("check", help="Check Gmail now for new application replies")
    commands.add_parser("disconnect", help="Disconnect the Gmail account used to check replies")


def dispatch(cfg: AppConfig, args) -> int:
    try:
        if args.replies_cmd == "connect":
            print(f"Connected Gmail account {connect(cfg)}.")
        elif args.replies_cmd == "check":
            print(sync_replies(cfg).summary)
        elif disconnect(cfg):
            print("Disconnected Gmail.")
        else:
            print("Disconnected locally. Remove Job Hunter in your Google account to revoke access.")
            return 1
    except GmailError as exc:
        print(exc)
        return 1
    except OSError:
        print("Could not save the local Gmail connection. Check your user data folder permissions.")
        return 1
    return 0
