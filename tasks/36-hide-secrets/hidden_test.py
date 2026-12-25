from logs import line

settings = {"user": "ada", "password": "abc", "mail": {"token": "xyz", "port": 25}}
text = line(settings)
assert "abc" not in text and "xyz" not in text
assert "ada" in text and "25" in text
assert settings["password"] == "abc"
