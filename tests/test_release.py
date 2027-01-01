"""The version is written in several places; a release needs them to agree."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_part_has_the_same_version():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    gradle = (ROOT / "android/app/build.gradle.kts").read_text(encoding="utf-8")
    assert re.search(r'versionName = "(.+?)"', gradle)[1] == version
    assert re.search(r"^## (.+)$", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.MULTILINE)[1] == version
    assert f"Satchel {version}" in (ROOT / ".github/ISSUE_TEMPLATE/bug.yml").read_text(encoding="utf-8")


def test_the_page_offers_the_files_of_a_release():
    page = (ROOT / "site/index.html").read_text(encoding="utf-8")
    offered = set(re.findall(r"/releases/latest/download/([\w.-]+)", page))
    assert offered == {"satchel.apk", "satchel.rpm", "satchel.deb", "satchel-setup.exe"}
    command = re.search(r'id="flatpak">(.+?)</code>', page)[1].replace("<wbr>", "")
    assert command == "flatpak install --from https://satchelapp.github.io/satchel/satchel.flatpakref"


def test_links_within_the_site_and_the_documents_lead_somewhere():
    made = {"images", "fonts"}                  # packaging/site.sh fills these
    for page in (ROOT / "site").glob("*.html"):
        for link in re.findall(r'(?:href|src)="(?!https?:|#)([^"#?]+)', page.read_text(encoding="utf-8")):
            assert link.split("/")[0] in made or (page.parent / link).exists(), f"{page.name}: {link}"
    for text in [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]:
        for link in re.findall(r'(?:\]\(|src=")(?!https?:|#)([^)"#\s]+)', text.read_text(encoding="utf-8")):
            assert (text.parent / link).exists(), f"{text.name}: {link}"
