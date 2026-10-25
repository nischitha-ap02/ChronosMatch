"""Start the ChronosMatch local web application."""

import uvicorn

from app.settings import load_settings


def main() -> None:
    settings = load_settings()
    print(f"ChronosMatch is starting at http://{settings.host}:{settings.port}")
    print("Press Ctrl+C to stop the local simulator.")
    uvicorn.run("app.web:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    main()
