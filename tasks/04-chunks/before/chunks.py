"""Cut a list of words into chunks for a search index."""


def chunks(words, size):
    """Return chunks of at most `size` words."""
    return [words[i : i + size] for i in range(0, len(words), size)]
