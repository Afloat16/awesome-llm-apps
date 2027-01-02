import json

import pytest
from always_on_agents.release_radar_agent import radar


@pytest.mark.parametrize(
    "current, released, expected",
    [
        ("1.2.3.5", "v1.2.3.6", "patch"),
        ("1.2.3.5", "v1.2.3.4", "older"),
        ("1.2.3", "v1.2.3.0", "same"),
        ("1.2", "v1.2.0.0", "same"),
        ("1.2.3.99", "v1.2.4", "patch"),
        ("1.2.3.99", "v1.3.0", "minor"),
        ("1.2.3.99", "v2.0.0", "major"),
    ],
)
def test_version_delta(current, released, expected):
    assert radar.version_delta(current, released) == expected


def brief(tmp_path, monkeypatch, filename, content, releases):
    manifest = tmp_path / filename
    manifest.write_text(content, encoding="utf-8")
    monkeypatch.setattr(radar, "fetch_github_releases", lambda repo: releases)
    return radar.run_release_radar(manifest_path=manifest, live=True)["releases"]


def test_python_security_fix_survives_filtering(tmp_path, monkeypatch):
    releases = brief(
        tmp_path,
        monkeypatch,
        "requirements.txt",
        "requests==1.2.3.5",
        [{"tag_name": f"v1.2.3.{n}", "name": "Security fix"} for n in (4, 5, 6)],
    )
    assert [(r["release_version"], r["version_delta"]) for r in releases] == [
        ("1.2.3.6", "patch")
    ]


@pytest.mark.parametrize("suffix", ["-rc.1", "rc1", ".dev1", "b2"])
def test_unflagged_python_prerelease_is_not_a_patch(tmp_path, monkeypatch, suffix):
    assert not brief(
        tmp_path,
        monkeypatch,
        "requirements.txt",
        "requests==2.31.0",
        [
            {
                "tag_name": f"v2.31.0.1{suffix}",
                "name": "Security fix",
                "prerelease": False,
            }
        ],
    )


@pytest.mark.parametrize(
    "warning",
    [{"name": "v1.2.3.1 (withdrawn)"}, {"body": "This release has been withdrawn."}],
)
def test_fourth_component_withdrawal_remains_visible(tmp_path, monkeypatch, warning):
    releases = brief(
        tmp_path,
        monkeypatch,
        "requirements.txt",
        "requests==1.2.3",
        [{"tag_name": "v1.2.3.1", **warning}],
    )
    assert len(releases) == 1
    assert "yanked release" in releases[0]["reasons"]


def test_npm_ignores_four_part_release_tags(tmp_path, monkeypatch):
    releases = brief(
        tmp_path,
        monkeypatch,
        "package.json",
        '{"dependencies": {"react": "1.2.3"}}',
        [
            {"tag_name": tag, "name": "Security fix"}
            for tag in ("v1.2.3.4", "v1.2.3.4-rc.1", "v1.2.4")
        ],
    )
    assert [r["release_version"] for r in releases] == ["1.2.4"]


def test_npm_git_ref_still_filters_older_and_reports_major(tmp_path, monkeypatch):
    package = {"dependencies": {"react": "github:facebook/react#v18.2.0.1"}}
    releases = brief(
        tmp_path,
        monkeypatch,
        "package.json",
        json.dumps(package),
        [{"tag_name": "v18.1.0", "name": "Security fix"}, {"tag_name": "v19.0.0"}],
    )
    assert [(r["current_version"], r["version_delta"]) for r in releases] == [
        ("18.2.0.1", "major")
    ]
