from drawing import Drawing

drawing = Drawing()
drawing.undo()
drawing.draw("circle")
drawing.draw("line")
drawing.undo()
assert drawing.shapes == ["circle"]
drawing.undo()
assert drawing.shapes == []
