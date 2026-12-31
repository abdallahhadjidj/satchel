"""The platforms Satchel can read. Their names, links and limits are in config.PLATFORMS.

To add one: describe it there, and write a module with a class like the ones used here.
"""

from .instagram import Instagram
from .tiktok import TikTok

_READERS = {"tiktok": TikTok(), "instagram": Instagram()}


def of(platform):
    return _READERS[platform]
