"""Checks across the repository: translations, the blueprint, the minimum Home Assistant everywhere it's named,
that the README links every docs page, and the quality scale."""

import json
from pathlib import Path
import re
import struct
import tomllib

from homeassistant.util.yaml import load_yaml_dict
import pytest

from custom_components.cwfis import const

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components" / "cwfis"
TRANSLATIONS = json.loads((INTEGRATION / "translations" / "en.json").read_text(encoding="utf-8"))
FRENCH = json.loads((INTEGRATION / "translations" / "fr.json").read_text(encoding="utf-8"))
BLUEPRINTS = sorted((ROOT / "blueprints" / "automation" / "cwfis").glob("*.yaml"))


def strings(value, path=""):
    """Every (path, string) in the translations."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from strings(inner, f"{path}.{key}" if path else key)
    elif isinstance(value, str):
        yield path, value


@pytest.mark.parametrize(
    ("path", "text"), list(strings(TRANSLATIONS)) + list(strings(FRENCH)), ids=lambda value: value[:40]
)
def test_no_translation_string_holds_a_url(path, text):
    """hassfest rejects URLs in translations: pass them in through description_placeholders instead."""
    assert not re.search(r"https?://|www\.", text), path


@pytest.mark.parametrize("translations", [TRANSLATIONS, FRENCH], ids=["en", "fr"])
def test_every_configure_section_and_field_has_a_label_and_a_description(translations):
    from custom_components.cwfis.config_flow import OPTIONS_SCHEMA, SECTIONS

    step = translations["options"]["step"]["init"]
    assert set(step["sections"]) == set(SECTIONS)
    for name, fields in SECTIONS.items():
        section = step["sections"][name]
        assert section["name"] and section["description"]
        assert set(section["data"]) == set(section["data_description"]) == {str(field) for field in fields}
    rest = {str(key) for key in OPTIONS_SCHEMA.schema} - set(SECTIONS)
    assert set(step["data"]) == set(step["data_description"]) == rest


def keys(value, path=""):
    """Every key path in the translations, with the {placeholders} of each string."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from keys(inner, f"{path}.{key}")
    else:
        yield path, tuple(sorted(re.findall(r"{(\w+)}", value)))


def test_french_has_exactly_the_english_strings_and_placeholders():
    assert dict(keys(FRENCH)) == dict(keys(TRANSLATIONS))


def test_french_says_it_is_ai_generated_where_people_see_it_first():
    """Soul's rule for the French translation: say plainly that it's AI-generated and may contain errors."""
    assert "générée par IA" in FRENCH["config"]["step"]["user"]["description"]
    assert "générée par IA" in FRENCH["options"]["step"]["init"]["description"]
    assert "AI-generated" in TRANSLATIONS["selector"]["language"]["options"]["fr"]
    assert "IA" in FRENCH["selector"]["language"]["options"]["fr"]


@pytest.mark.parametrize(
    ("selector", "options"),
    [
        ("map_fires", const.MAP_FIRES_MODES),
        ("map_images", list(const.MAPS)),
        ("air_quality_scale", const.AQ_SCALES),
        ("language", const.LANGUAGES),
    ],
)
def test_every_choice_in_the_configure_lists_has_a_label(selector, options):
    assert sorted(TRANSLATIONS["selector"][selector]["options"]) == sorted(options)
    assert sorted(FRENCH["selector"][selector]["options"]) == sorted(options)


@pytest.mark.parametrize("blueprint", BLUEPRINTS, ids=lambda path: path.stem)
def test_each_blueprint_uses_only_its_inputs_and_values_the_entities_can_have(blueprint):
    config = load_yaml_dict(str(blueprint))
    declared = set()
    for key, item in config["blueprint"]["input"].items():
        declared |= set(item["input"]) if "input" in item else {key}  # a section of the form, or one field
    used = set(re.findall(r"!input (\w+)", blueprint.read_text(encoding="utf-8")))
    assert declared == used
    values = {level[0] for level in const.US_AQI + const.CA_AQHI} | set(const.FIRE_THREAT)
    values |= {"new_fire_nearby", "stage_changed", "fire_grew", "fire_out"}  # the Fire alert's event types
    values |= {"true"}  # a section shown only when a switch is on
    assert set(re.findall(r"value: (\w+)", blueprint.read_text(encoding="utf-8"))) <= values


@pytest.mark.parametrize(("name", "size"), [("icon.png", 256), ("icon@2x.png", 512)])
def test_the_blueprints_have_an_icon_next_to_them(name, size):
    assert (ROOT / "docs" / "images" / "blueprints" / "cwfis.svg").is_file()  # what the PNGs are drawn from
    data = (ROOT / "blueprints" / "automation" / "cwfis" / name).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", data[16:24]) == (size, size)  # width and height, from the PNG's header


def test_the_minimum_home_assistant_agrees_everywhere():
    """hacs.json, the README and Installation "Needs" lines, the blueprint and CONTRIBUTING.md name one version."""
    minimum = json.loads((ROOT / "hacs.json").read_text())["homeassistant"]
    short = minimum.removesuffix(".0")
    assert re.fullmatch(r"\d{4}\.\d{1,2}\.0", minimum)
    assert f"**Needs:** Home Assistant {short} or newer." in (ROOT / "README.md").read_text()
    assert f"**Needs:** Home Assistant **{short} or newer**." in (ROOT / "docs" / "Installation.md").read_text()
    for blueprint in BLUEPRINTS:
        assert f'min_version: "{minimum}"' in blueprint.read_text(), blueprint.name
    marketplace = (ROOT / "CONTRIBUTING.md").read_text().split("### The Marketplace", 1)[1].split("###", 1)[0]
    assert f"`{minimum}`" in marketplace


def test_the_readme_links_every_docs_page():
    readme = (ROOT / "README.md").read_text()
    for page in sorted((ROOT / "docs").glob("*.md")):
        assert f"](docs/{page.name})" in readme, f"README.md doesn't link docs/{page.name}"


def test_public_links_point_at_github_and_no_relative_link_is_broken():
    for page in [ROOT / "README.md", ROOT / "CONTRIBUTING.md", ROOT / "SECURITY.md", *ROOT.glob("docs/*.md")]:
        text = page.read_text()
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            assert (page.parent / target.split("#")[0]).exists(), f"{page.name} links to missing {target}"


def test_the_manifest_keys_are_in_hassfests_order():
    """hassfest runs only on GitHub, and rejects a manifest that isn't domain, name, then the rest alphabetically."""
    keys = list(json.loads((INTEGRATION / "manifest.json").read_text()))
    assert keys == ["domain", "name", *sorted(set(keys) - {"domain", "name"})]


def test_the_manifest_has_what_the_marketplace_needs():
    manifest = json.loads((INTEGRATION / "manifest.json").read_text())
    assert manifest["codeowners"] == ["@soullink9"]
    assert manifest["documentation"] == "https://github.com/soullink9/HA-Marketplace-CWFIS"
    assert manifest["issue_tracker"] == "https://github.com/soullink9/HA-Marketplace-CWFIS/issues"
    assert manifest["requirements"] == []
    hacs = json.loads((ROOT / "hacs.json").read_text())
    assert "zip_release" not in hacs  # the Marketplace installs custom_components/cwfis/ from the tagged source


# Home Assistant's quality scale rules by tier, from its developer docs (integration-quality-scale/_includes/
# tiers.json, checked 2026-12-13). hassfest only checks quality_scale.yaml for core integrations, so this does it here.
QUALITY_SCALE_TIERS = {
    "bronze": [
        "action-setup", "appropriate-polling", "brands", "common-modules", "config-flow-test-coverage", "config-flow",
        "dependency-transparency", "docs-actions", "docs-triggers", "docs-conditions", "docs-high-level-description",
        "docs-installation-instructions", "docs-removal-instructions", "entity-event-setup", "entity-unique-id",
        "has-entity-name", "runtime-data", "test-before-configure", "test-before-setup", "unique-config-entry",
    ],
    "silver": [
        "action-exceptions", "config-entry-unloading", "docs-configuration-parameters", "docs-installation-parameters",
        "entity-unavailable", "integration-owner", "log-when-unavailable", "parallel-updates",
        "reauthentication-flow", "test-coverage",
    ],
    "gold": [
        "devices", "diagnostics", "discovery-update-info", "discovery", "docs-data-update", "docs-examples",
        "docs-known-limitations", "docs-supported-devices", "docs-supported-functions", "docs-troubleshooting",
        "docs-use-cases", "dynamic-devices", "entity-category", "entity-device-class", "entity-disabled-by-default",
        "entity-translations", "exception-translations", "icon-translations", "reconfiguration-flow",
        "repair-issues", "stale-devices",
    ],
    "platinum": ["async-dependency", "inject-websession", "strict-typing"],
}  # fmt: skip


def test_the_quality_scale_meets_every_rule_of_the_declared_tier():
    manifest = json.loads((INTEGRATION / "manifest.json").read_text())
    assert manifest["quality_scale"] == "platinum"
    rules = load_yaml_dict(str(INTEGRATION / "quality_scale.yaml"))["rules"]
    every_rule = [rule for tier in QUALITY_SCALE_TIERS.values() for rule in tier]
    assert sorted(rules) == sorted(every_rule), "quality_scale.yaml must list exactly the quality scale's rules"
    for rule, value in rules.items():
        status = value["status"] if isinstance(value, dict) else value
        assert status in {"done", "exempt"}, f"{rule} is {status}"
        if status == "exempt":
            assert isinstance(value, dict) and len(value.get("comment", "")) > 10, f"{rule} is exempt without a reason"


def test_strict_typing_is_switched_on():
    """The Platinum strict-typing rule: scripts/check.sh runs mypy with these settings on the integration."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert pyproject["tool"]["mypy"]["strict"] is True
    assert pyproject["tool"]["mypy"]["files"] == ["custom_components/cwfis"]
    assert "mypy" in (ROOT / "scripts" / "check.sh").read_text()
