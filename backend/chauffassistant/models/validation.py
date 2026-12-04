"""Domain predicates usable by both services and device drivers."""

import math


def finite(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)
