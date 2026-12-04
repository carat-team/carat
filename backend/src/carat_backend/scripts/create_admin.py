r"""Create an administrator, the first one included. There is no open sign-up, so this is how the first login appears.

    uv run python -m carat_backend.scripts.create_admin admin@example.com

The password is asked for on the terminal. For a script, pass it on standard input instead of in the arguments or the
environment, where other users of the machine could read it:

    printf '%s\n' "$PASSWORD" | uv run python -m carat_backend.scripts.create_admin admin@example.com --password-stdin

Inside the container: docker compose exec backend python -m carat_backend.scripts.create_admin admin@example.com
(add -T and --password-stdin when the password comes from a pipe).
"""

import argparse
import getpass
import logging
import sys
from collections.abc import Sequence
from typing import TextIO

from carat_backend.domain.auth import Role
from carat_backend.domain.errors import ConflictError, InvalidInputError
from carat_backend.services.users import UserService
from carat_backend.settings import DatabaseSettings
from carat_backend.storage.database import create_session_factory

logger = logging.getLogger(__name__)


def main(argv: Sequence[str], users: UserService | None = None, stdin: TextIO | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create an administrator")
    parser.add_argument("email")
    parser.add_argument(
        "--password-stdin", action="store_true", help="read the password from standard input instead of asking"
    )
    args = parser.parse_args(argv)

    if args.password_stdin:
        password = (stdin or sys.stdin).readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat the password: ") != password:
            logger.error("The passwords differ.")
            return 1

    users = users or UserService(create_session_factory(DatabaseSettings().url))
    try:
        user = users.create(args.email, password, Role.ADMIN)
    except InvalidInputError as error:
        logger.error("Not created: %s", error.fields)
        return 1
    except ConflictError as error:
        logger.error("Not created: %s", error)
        return 1
    logger.info("Administrator %s created, id %s", user.email, user.id)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main(sys.argv[1:]))
