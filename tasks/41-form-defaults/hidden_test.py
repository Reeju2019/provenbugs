from forms import read

assert read({"language": "de", "other": 1}) == {"language": "de", "copy": False}
assert read({}) == {"language": "en", "copy": False}
