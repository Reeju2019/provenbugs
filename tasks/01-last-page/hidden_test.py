from paging import last_page

assert last_page(0, 10) == 1
assert last_page(9, 10) == 1
assert last_page(10, 10) == 1
assert last_page(11, 10) == 2
