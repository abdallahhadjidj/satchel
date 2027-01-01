import sys
import threading
from pathlib import Path

import pytest
from werkzeug.serving import make_server
from werkzeug.wrappers import Response

sys.path.insert(0, str(Path(__file__).parents[1] / "desktop"))
from saver import Refused, Saver, free_path


@pytest.fixture
def saver(tmp_path):
    def app(environ, start_response):
        path = environ["PATH_INFO"]
        assert environ["HTTP_COOKIE"] == "satchel=key"
        if path.startswith("/download/status/"):
            state = path.rsplit("/", 1)[1]
            response = Response(f'{{"state": "{state}", "error": "No space"}}')
        elif path == "/gone":
            response = Response('{"error": "Couldn\'t stream media"}', 502)
        else:
            response = Response(b"file", headers={"Content-Disposition": 'attachment; filename="from server.zip"'})
        return response(environ, start_response)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Saver(f"http://127.0.0.1:{server.port}", "satchel=key; Path=/", tmp_path / "Satchel")
    server.shutdown()


def test_files_are_saved_without_replacing_older_ones(saver):
    assert saver.save("/a", "x.mp4").read_bytes() == b"file"
    assert saver.save("/a", "x.mp4").name == "x (1).mp4"
    assert saver.save("/a").name == "from server.zip"
    assert sorted(p.name for p in saver.folder.iterdir()) == ["from server.zip", "x (1).mp4", "x.mp4"]


def test_problems_leave_nothing_behind(saver):
    with pytest.raises(Refused, match="Couldn't stream media"):
        saver.save("/gone", "x.mp4")
    with pytest.raises(ValueError):
        saver.save("https://evil.test/x", "x.mp4")
    assert not saver.folder.exists()


def test_zip_jobs(saver):
    assert saver.save_zip("done").name == "from server.zip"
    assert saver.save_zip("cancelled") is None
    with pytest.raises(Refused, match="No space"):
        saver.save_zip("error")


@pytest.mark.parametrize("name", ["../../evil.sh", "/etc/passwd", ".bashrc", "a\nb.txt", ""])
def test_names_never_leave_the_folder(tmp_path, name):
    path = free_path(tmp_path, name)
    assert path.parent == tmp_path and not path.name.startswith(".")


def test_names_that_windows_does_not_allow(tmp_path):
    names = ["con.mp4", "LPT1", "what?.jpg", "a. . ", "...", "console.mp4"]
    assert [free_path(tmp_path, name).name for name in names] == ["_con.mp4", "_LPT1", "what_.jpg", "a", "file", "console.mp4"]
