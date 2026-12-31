"""What Satchel asks of a platform. Each platform's own module fills in what differs."""

from datetime import UTC

LATEST = " latest"          # after hashtags that are looked up: the newest posts, not the popular ones


def read_tags(user):
    """The hashtags in what is looked up like a user, without their #, and whether the newest posts come first."""
    return [word[1:] for word in user.split() if word.startswith("#")], user.endswith(LATEST)


class Platform:
    """The parts that have a body here may be left as they are."""

    def profile(self, user):
        """Who `user` is, for the top of the page."""
        raise NotImplementedError

    def listing(self, user, kind, lister):
        """Hand each post of a section to lister.emit(), pausing with lister.wait_turn()."""
        raise NotImplementedError

    def comments(self, user, kind, pid, cursor, count):
        raise LookupError("no comments here")

    # ---- reading one post with gallery-dl, in resolve.py
    def go_on(self, extractor, user):
        """Reuse what was read before, so that fewer requests are needed."""

    def messages(self, extractor):
        """What gallery-dl finds; raises PostGone or PrivateProfile where it only logs, or answers with an HTTP error."""
        yield from extractor

    def facts(self, pid, meta):
        """Who posted it, when, and what it says, from gallery-dl's data."""
        raise NotImplementedError

    def story_id(self, meta):
        """The id of the story a file belongs to, as all stories of someone come at once."""

    def avatar(self, user):
        """Find a profile's picture again, after a restart: (session, addresses), or None."""
        return

    def is_cover(self, meta):
        """Whether a file is only the still picture of a video."""
        return False

    def cover(self, url, meta):
        """The address of a small picture of a post, from one of its files."""
        return meta.get("display_url")

    def is_sound(self, meta):
        """Whether a file is the sound of the post instead of one of its pictures."""
        return False

    def sound(self, pid, meta):
        """((address, extension, file name), what is playing) of the sound behind the pictures, or (None, None)."""
        return None, None

    def finish(self, item, meta):
        """Add what only this platform has to a file of a post."""


def iso(date):
    """gallery-dl's dates are in UTC but don't say so; an unknown one is the year 1."""
    return date.replace(tzinfo=UTC).isoformat() if date and date.year > 1970 else None
