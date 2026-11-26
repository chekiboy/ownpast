from importlib.metadata import version

__version__ = version("ownpast")


def main() -> None:
    from ownpast.cli.main import app

    app()
