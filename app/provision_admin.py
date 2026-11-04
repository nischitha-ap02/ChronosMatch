"""Interactively provision the one-time local ChronosMatch administrator."""

from getpass import getpass

from pydantic import ValidationError
from pymongo.errors import DuplicateKeyError, PyMongoError

from .auth import hash_password
from .schemas import SignupRequest
from .settings import load_settings
from .storage import InitialAdminAlreadyProvisioned, MongoRepository


def main() -> int:
    repository = None
    try:
        settings = load_settings()
        repository = MongoRepository(settings.mongodb_uri, settings.mongodb_database)
        print("Provision the initial local ChronosMatch administrator.")
        display_name = input("Administrator name: ").strip()
        email = input("Administrator email: ").strip()
        password = getpass("Administrator password (hidden): ")
        confirmation = getpass("Confirm password (hidden): ")
        if password != confirmation:
            print("The passwords did not match.")
            return 1
        account = SignupRequest(
            display_name=display_name,
            email=email,
            password=password,
        )
        user = repository.provision_initial_admin(
            account.display_name,
            account.email,
            hash_password(account.password),
        )
        print(f"Administrator account provisioned for {user['email']}.")
        print("Sign in at the local /admin/login page.")
        return 0
    except InitialAdminAlreadyProvisioned:
        print("An administrator is already provisioned; no account was changed.")
        return 1
    except DuplicateKeyError:
        print("That email address is already registered; no account was changed.")
        return 1
    except ValidationError as exc:
        print("The supplied account details are invalid.")
        for error in exc.errors(include_input=False):
            print(" - " + error["msg"])
        return 1
    except PyMongoError:
        print("Could not save the administrator to the configured local MongoDB database.")
        return 1
    except (OSError, ValueError) as exc:
        print(f"Could not provision an administrator: {exc}")
        return 1
    finally:
        if repository is not None:
            repository.close()


if __name__ == "__main__":
    raise SystemExit(main())
