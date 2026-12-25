"""Call a function that may fail."""


def call(function, attempts=3, wait=lambda seconds: None):
    """Call the function up to `attempts` times and raise its last error."""
    if attempts < 1:
        raise ValueError("attempts starts at 1")
    error = None
    for attempt in range(1, attempts):
        if attempt > 1:
            wait(2**attempt)
        try:
            return function()
        except OSError as problem:
            error = problem
    raise error
