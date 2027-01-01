"""Start the AskSheet API: `python -m asksheet.server` or `asksheet-server`."""

import argparse
import os


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the AskSheet API server.")
    parser.add_argument("--host", default=os.environ.get("ASKSHEET_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("ASKSHEET_PORT", "8000")))
    args = parser.parse_args()

    import uvicorn

    from asksheet.server.app import create_app

    uvicorn.run(create_app(), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
