"""Summarise reviews. `reviews` maps a shop to its list of ratings."""


def by_shop(reviews):
    """Return the average rating of each shop that has reviews."""
    return {shop: sum(r) / len(r) for shop, r in reviews.items() if r}


def overall(reviews):
    """Return the average of all single ratings, or None without reviews."""
    ratings = [rating for r in reviews.values() for rating in r]
    return sum(ratings) / len(ratings) if ratings else None
