"""Run the MIRAGE API locally."""

import uvicorn


if __name__ == "__main__":
    uvicorn.run("mirage.api:app", app_dir="src", host="127.0.0.1", port=8000, reload=False)
