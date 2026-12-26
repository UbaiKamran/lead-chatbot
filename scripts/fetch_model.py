"""Save the search model in model/ so a host with little disk space can ship it with the app."""
from pathlib import Path

from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2 as Model

Model.DOWNLOAD_PATH = Path(__file__).resolve().parent.parent / "model"
Model(preferred_providers=["CPUExecutionProvider"])(["ready"])
(Model.DOWNLOAD_PATH / Model.ARCHIVE_FILENAME).unlink(missing_ok=True)
print("Search model saved in", Model.DOWNLOAD_PATH)
