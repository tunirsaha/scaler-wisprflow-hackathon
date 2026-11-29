"""Unit codes with their dimension and factor to the dimension's base unit."""

# code -> (dimension, factor to the dimension's base unit)
UNITS = {"BAG": ("count-bag", 1), "NOS": ("count", 1), "KG": ("mass", 1), "TON": ("mass", 1000), "LITRE": ("volume", 1)}

# code -> (singular, plural) for human-facing messages
NAMES = {"BAG": ("bag", "bags"), "NOS": ("piece", "pieces"), "KG": ("kg", "kg"), "TON": ("ton", "tons"), "LITRE": ("litre", "litres")}


def fu(unit: str, qty=None) -> str:
    """Friendly unit name; singular when qty is exactly 1."""
    one, many = NAMES.get(unit, (unit, unit))
    return one if qty == 1 else many
