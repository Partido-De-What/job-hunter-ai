"""Manage the ChatGPT account used by the OpenAI OAuth backend."""

from __future__ import annotations

import httpx
from filelock import Timeout as LockTimeout

from .config import AppConfig
from .llm.client import BackendUnavailable
from .llm.openai_oauth import ChatGPTAuth


def add_parsers(sub) -> None:
    parser = sub.add_parser("openai", help="Manage ChatGPT sign-in for the OpenAI backend")
    commands = parser.add_subparsers(dest="openai_cmd", required=True)
    login = commands.add_parser("login", help="Continue with ChatGPT in your browser")
    choice = login.add_mutually_exclusive_group()
    choice.add_argument("--new", action="store_true", help="Register a different ChatGPT account")
    choice.add_argument("--account", help="Use a saved registration from vjh openai accounts")
    commands.add_parser("accounts", help="List saved ChatGPT registrations")
    commands.add_parser("logout", help="Sign out of the selected ChatGPT account")


def dispatch(cfg: AppConfig, args) -> int:
    auth = ChatGPTAuth.for_project(cfg.root)
    try:
        if args.openai_cmd == "login":
            account = auth.login(new=args.new, account=args.account)
            print(f"ChatGPT connected as {account}.")
        elif args.openai_cmd == "accounts":
            for client_id, label, active in auth.accounts():
                print(f"{'*' if active else ' '} {client_id}  {label}")
        elif auth.logout():
            print("Signed out of ChatGPT.")
        else:
            print("Signed out locally. OpenAI could not confirm revocation. "
                  "Disconnect Job Hunter in ChatGPT Settings to revoke access.")
            return 1
    except BackendUnavailable as exc:
        print(exc)
        return 1
    except (OSError, LockTimeout, httpx.HTTPError):
        print("ChatGPT sign-in could not finish. Check your connection and try again.")
        return 1
    return 0
