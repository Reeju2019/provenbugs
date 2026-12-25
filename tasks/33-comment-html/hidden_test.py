from comments import show

assert show("Ada", "1 < 2") == "<p><b>Ada</b> 1 &lt; 2</p>"
assert show(" ", "Hi") == "<p><b>Guest</b> Hi</p>"
assert "<script>" not in show("<script>", "Hi")
