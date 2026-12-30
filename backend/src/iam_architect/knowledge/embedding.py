from functools import lru_cache

MODEL = "BAAI/bge-small-en-v1.5"


@lru_cache
def _model():  # type: ignore[no-untyped-def]
    from fastembed import TextEmbedding

    # The model is baked into the image, so no document text leaves the machine.
    return TextEmbedding(MODEL, cache_dir="/opt/models", local_files_only=True, threads=2)


def embed(texts: list[str]) -> list[list[float]]:
    return [vector.tolist() for vector in _model().embed(texts)]
