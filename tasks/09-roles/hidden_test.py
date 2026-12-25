from access import may

assert may(["invoices"], "view_invoice")
assert may(["invoices", "delete"], "delete_invoice")
assert not may(["invoices"], "delete_invoice")
assert not may(["invoices"], "unknown")
