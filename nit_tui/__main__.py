# SPDX-License-Identifier: Apache-2.0
import argparse
import logging
from .app import DiaryApp


def main():
    parser = argparse.ArgumentParser(description="NIT diary TUI (restores your remembered login)")
    parser.add_argument("--demo", action="store_true", help="Open synthetic demo without accessing saved credentials or NIT")
    parser.add_argument("--login", action="store_true", help="Open explicit NIT sign-in form")
    args = parser.parse_args()
    if args.demo and args.login:
        parser.error("Choose --demo or --login.")
    logging.getLogger("nit_tools").disabled = True
    logging.getLogger("nit_tools").setLevel(logging.CRITICAL)
    DiaryApp(login=not args.demo, auto_connect=not args.demo and not args.login).run()


if __name__ == "__main__":
    main()
