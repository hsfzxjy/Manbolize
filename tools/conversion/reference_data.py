"""Fetch the original pinned weights and dictionaries used by the CPU oracle."""

from concurrent.futures import ThreadPoolExecutor

from tools.conversion.fetch_models import fetch
from tools.conversion.inputs import MAMBO


def fetch_reference():
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, MAMBO["reference_inputs"]))


if __name__ == "__main__":
    fetch_reference()
