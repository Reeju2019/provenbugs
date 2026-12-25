"""Cut a list of words into chunks for a search index."""


def chunks(words, size, overlap=0):
    """Return chunks of at most `size` words that share `overlap` words."""
    if not 0 <= overlap < size:
        raise ValueError("overlap must be smaller than size")
    step = size - overlap
    last = max(len(words) - overlap, 1)
    return [words[i : i + size] for i in range(0, last, step)]
