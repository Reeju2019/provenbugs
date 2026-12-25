"""A drawing is a list of shapes."""


class Drawing:
    """Shapes in the order in which they were drawn."""

    def __init__(self):
        self.shapes = []
        self.history = []

    def draw(self, shape):
        """Add a shape."""
        self.history.append(self.shapes.copy())
        self.shapes.append(shape)

    def undo(self):
        """Go back one step, if there is one."""
        if self.history:
            self.shapes = self.history.pop()
