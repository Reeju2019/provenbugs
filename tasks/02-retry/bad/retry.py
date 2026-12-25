"""Call a function that may fail."""


def call(function, attempts=3):
    """Call the function up to `attempts` times and raise its last error."""
    if attempts < 1:
        raise ValueError("attempts starts at 1")
    error = None
    for _ in range(1, attempts):
        try:
            return function()
        except OSError as problem:
            error = problem
    raise error
