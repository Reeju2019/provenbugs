"""A drawing is a list of shapes."""


class Drawing:
    """Shapes in the order in which they were drawn."""

    def __init__(self):
        self.shapes = []

    def draw(self, shape):
        """Add a shape."""
        self.shapes.append(shape)
