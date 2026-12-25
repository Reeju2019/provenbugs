"""Summarise reviews. `reviews` maps a shop to its list of ratings."""


def by_shop(reviews):
    """Return the average rating of each shop that has reviews."""
    return {shop: sum(r) / len(r) for shop, r in reviews.items() if r}
