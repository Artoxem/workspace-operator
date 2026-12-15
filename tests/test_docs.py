"""Documentation must stay in sync with the code.

These tests fail when a tool is added but not documented, when counts drift,
when a legacy name sneaks back, or when a relative link breaks.
"""

import json
import re
import unittest
from pathlib import Path

import yaml

from workspace_operator import __version__
from workspace_operator.server import _tools
from workspace_operator.toolset.catalog import build_catalog
from workspace_operator.toolset.surface import build_surface

ROOT = Path(__file__).resolve().parents[1]
TOOLS = build_catalog(_tools())
TOOL_NAMES = [tool.name for tool in TOOLS]
TOTAL = len(TOOLS)
EXTERNAL = len(build_surface(TOOLS, "external"))
READ_ONLY = len(build_surface(TOOLS, "read-only"))

# Release notes and specs describe past versions on purpose.
HISTORICAL = ("docs/RELEASE_", "docs/SPEC_")

# Top-level directories the project does not ship: runtime state, build output and
# local tooling. They hold whatever the live account or a local venv contains, and a
# bare "data/" must stay out of this list's scope for nested dirs like tests/data/.
RUNTIME = (
    "data/",
    "build/",
    "dist/",
    ".venv/",
    "venv/",
    ".mypy_cache/",
    ".pytest_cache/",
    ".ruff_cache/",
)


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def markdown_files():
    for path in ROOT.rglob("*.md"):
        if ".git" in path.parts or "__pycache__" in path.parts:
            continue
        if path.relative_to(ROOT).as_posix().startswith(RUNTIME):
            continue
        yield path


class ToolCatalogTests(unittest.TestCase):
    def test_readme_lists_every_tool(self):
        for rel in ("README.md",):
            text = read(rel)
            missing = [
                name
                for name in TOOL_NAMES
                if not re.search(rf"`{re.escape(name)}[`(]", text)
            ]
            with self.subTest(file=rel):
                self.assertEqual(missing, [], f"undocumented in {rel}: {missing}")

    def test_reference_lists_every_tool(self):
        for rel in ("docs/TOOLS_REFERENCE.md",):
            text = read(rel)
            missing = [
                name
                for name in TOOL_NAMES
                if not re.search(rf"`{re.escape(name)}[`(]", text)
            ]
            with self.subTest(file=rel):
                self.assertEqual(missing, [], f"missing in {rel}: {missing}")


    def test_readme_tool_table_is_exact(self):
        table = re.findall(
            r"^\| `([a-z_]+)` \| (?:read|write|destructive) \|",
            read("README.md"),
            re.M,
        )
        self.assertEqual(sorted(table), sorted(TOOL_NAMES))

    def test_reference_prompt_table_is_exact(self):
        from workspace_operator.server import _prompts

        expected = sorted(p.name for p in _prompts())
        for rel in ("docs/TOOLS_REFERENCE.md",):
            text = read(rel)
            start = text.index("## Prompts")
            end = text.find("\n## ", start + 1)
            section = text[start:] if end == -1 else text[start:end]
            rows = re.findall(r"^\| `([a-z_]+)` \|", section, re.M)
            with self.subTest(file=rel):
                self.assertEqual(sorted(rows), expected)

    def test_readme_tool_count(self):
        self.assertIn(f"**{TOTAL} tools", read("README.md"))
        self.assertIn(f"tools-{TOTAL}-informational", read("README.md"))

    def test_current_pitch_copy_uses_the_real_tool_count(self):
        # LEARN and DISTRIBUTION kept pitching the old 39-tool surface after the
        # 2.9.5 audit. Historical pages (VERSIONS, MIGRATION_2.0) may say 39.
        for rel in ("LEARN.md", "docs/DISTRIBUTION.md", "docs/LAUNCH_PACKAGE.md"):
            text = read(rel)
            stale = re.findall(r"\b39 (?:consolidated |MCP )?tools\b", text)
            with self.subTest(file=rel):
                self.assertEqual(stale, [], f"stale tool count in {rel}")


class DocumentationCoverageTests(unittest.TestCase):
    def test_troubleshooting_exists_and_is_linked(self):
        for rel in ("docs/TROUBLESHOOTING.md",):
            self.assertIn("/healthz", read(rel), rel)
            self.assertIn("421", read(rel), rel)
        self.assertIn("docs/TROUBLESHOOTING.md", read("README.md"))

    def test_readme_states_limitations(self):
        self.assertIn("## Limitations", read("README.md"))

    def test_security_lists_every_env_override(self):
        names = [
            "MCP_CONFIG_FILE", "MCP_AUTH_TOKEN", "MCP_TOOL_PROFILE",
            "MCP_ALLOWED_TOOLS", "MCP_DENIED_TOOLS", "MCP_DRY_RUN",
            "MCP_AUDIT_LOG", "MCP_RETRY_ATTEMPTS", "MCP_SCOPE_ROUTING",
            "MCP_ALLOW_PUBLIC_SHARING", "MCP_APPROVAL_DIR", "MCP_APPROVAL_TTL", "MCP_APPROVAL_URL", "GOOGLE_CLIENT_SECRETS_FILE",
            "GOOGLE_TOKEN_FILE", "GOOGLE_BACKUP_DIR", "GOOGLE_LOG_FILE",
            "GOOGLE_LOG_LEVEL",
            "MCP_DOWNLOAD_ROOTS", "MCP_GOOGLE_BACKEND", "MCP_GOOGLE_APPROVAL_WAIT",
            "MCP_BULK_DIR", "MCP_BULK_MAX_ITEMS", "MCP_BULK_HARD_LIMIT",
            "MCP_BULK_CONCURRENCY", "MCP_BULK_PLAN_TTL", "MCP_BULK_PROTECTED_IDS",
            "MCP_BULK_PROTECTED_PATTERNS", "MCP_BULK_ALLOW_SHARED_DRIVES",
            "MCP_BACKUP_RETENTION_DAYS", "MCP_BULK_RETENTION_DAYS",
        ]
        for rel in ("docs/SECURITY.md",):
            text = read(rel)
            missing = [name for name in names if name not in text]
            with self.subTest(file=rel):
                self.assertEqual(missing, [])

    def test_doctor_offline_is_documented(self):
        self.assertIn("--offline", read("README.md"))


class DockerTests(unittest.TestCase):
    def test_docker_workflow_and_config(self):
        yaml.safe_load(read(".github/workflows/docker-publish.yml"))  # must parse
        text = read(".github/workflows/docker-publish.yml")
        self.assertIn("ghcr.io/${{ github.repository }}", text)
        self.assertIn("packages: write", text)

        config = yaml.safe_load(read("config.docker.yaml"))
        self.assertTrue(str(config["token_file"]).startswith("/home/app/"))
        self.assertTrue(str(config["log_file"]).startswith("/home/app/data"))
        scopes = " ".join(config["scopes"])
        self.assertNotIn("https://www.googleapis.com/auth/presentations", scopes)
        self.assertIn("https://www.googleapis.com/auth/tasks", scopes)
        self.assertEqual(len(config["scopes"]), 13)

    def test_dockerfile_is_safe(self):
        text = read("Dockerfile")
        self.assertIn("USER app", text)
        self.assertIn("HEALTHCHECK", text)
        self.assertIn("EXPOSE 8765", text)

    def test_dockerfile_installs_the_command(self):
        # Without the install step, `workspace-operator` is missing in the container
        # and `docker exec ... workspace-operator` cannot run.
        self.assertRegex(read("Dockerfile"), r"pip install[^\n]*--no-deps \.")

    def test_readme_documents_ghcr(self):
        for rel in ("README.md",):
            self.assertIn("ghcr.io/artoxem/workspace-operator", read(rel))


class PromptCatalogTests(unittest.TestCase):
    def test_readme_lists_every_prompt(self):
        from workspace_operator.server import _prompts

        names = [prompt.name for prompt in _prompts()]
        for rel in ("README.md", "docs/TOOLS_REFERENCE.md"):
            text = read(rel)
            missing = [name for name in names if f"`{name}`" not in text]
            with self.subTest(file=rel):
                self.assertEqual(missing, [], f"undocumented prompts in {rel}: {missing}")


class CiWorkflowTests(unittest.TestCase):
    def test_security_job_runs_the_scanner(self):
        # An empty security job passes silently, as it did until 2.5.1.
        text = read(".github/workflows/ci.yml")
        start = text.index("  security:")
        job = text[start:]
        self.assertIn("bandit -c pyproject.toml", job)
        self.assertIn("pip install", job)


class AgentFacingApprovalDocsTests(unittest.TestCase):
    """Text the agent reads must never tell it how to release its own call."""

    def test_skill_never_mentions_the_approval_commands(self):
        text = read("skills/google-workspace/SKILL.md")
        for forbidden in ("approvals approve", "approvals deny", "approvals link"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, text)

    def test_server_instructions_never_mention_the_approval_commands(self):
        text = read("workspace_operator/server.py")
        for forbidden in ("approvals approve", "approvals link", "approvals deny"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, text)


class ProfileCountTests(unittest.TestCase):
    def test_readme_profile_table(self):
        text = read("README.md")
        for label, value in (("read-only", READ_ONLY), ("external", EXTERNAL), ("internal", TOTAL)):
            self.assertIn(f"| `{label}` | {value} |", text)

    def test_security_docs(self):
        for rel in ("docs/SECURITY.md",):
            text = read(rel)
            for label, value in (("read-only", READ_ONLY), ("external", EXTERNAL), ("internal", TOTAL)):
                with self.subTest(file=rel, profile=label):
                    self.assertIn(f"| `{label}` | {value} |", text)

    def test_tools_reference_docs(self):
        for rel in ("docs/TOOLS_REFERENCE.md",):
            text = read(rel)
            with self.subTest(file=rel):
                self.assertIn(f"| `external` | {EXTERNAL} |", text)
                self.assertIn(f"| `read-only` | {READ_ONLY} |", text)

    def test_antigravity_guide(self):
        text = read("antigravity/README.md")
        self.assertIn(f"| `read-only` | {READ_ONLY} read tools", text)
        self.assertIn(f"| `external` | {EXTERNAL} tools", text)
        self.assertIn(f"| `internal` | all {TOTAL} tools", text)


class LegacyNameTests(unittest.TestCase):
    def test_no_legacy_package_or_server_name(self):
        offenders = []
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
                continue
            if path.suffix not in {".py", ".md", ".json", ".toml", ".yaml"}:
                continue
            rel = path.relative_to(ROOT).as_posix()
            if (
                rel.startswith(HISTORICAL)
                or rel.startswith(RUNTIME)
                or rel == "tests/test_docs.py"
            ):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for needle in ("mcp_google", "My Google Tools"):
                if needle in text:
                    offenders.append(f"{rel}: {needle}")
        self.assertEqual(offenders, [])


class UniversalityTests(unittest.TestCase):
    """Nothing in the project may assume one account's data."""

    CONTEXT_TERMS = ("Domani", "globaldomani", "дилер", "dealer", "Grande", "Lusso", "Sono")

    def test_no_context_specific_terms(self):
        offenders = []
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
                continue
            rel = path.relative_to(ROOT).as_posix()
            if (
                rel.startswith(HISTORICAL)
                or rel.startswith(RUNTIME)
                or rel == "tests/test_docs.py"
            ):
                continue
            if path.suffix not in {".py", ".md", ".json", ".yaml", ".toml"}:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            lowered = text.lower()
            for term in self.CONTEXT_TERMS:
                needle = term.lower()
                if needle in lowered:
                    offenders.append(f"{rel}: {term}")
        self.assertEqual(offenders, [], f"context-specific references: {offenders}")


class LinkTests(unittest.TestCase):
    def test_relative_links_resolve(self):
        broken = []
        for path in markdown_files():
            text = path.read_text(encoding="utf-8", errors="ignore")
            for target in re.findall(r"\]\(([^)#][^)]*)\)", text):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                if not (path.parent / target.split("#")[0]).resolve().exists():
                    broken.append(f"{path.relative_to(ROOT)} -> {target}")
        self.assertEqual(broken, [])


class ConfigExampleTests(unittest.TestCase):
    def test_antigravity_example(self):
        data = json.loads(read("antigravity/mcp_config.example.json"))
        server = data["mcpServers"]["workspace-operator"]
        self.assertEqual(server["command"], "workspace-operator")
        self.assertEqual(server["args"], ["serve"])
        self.assertIn("MCP_AUTH_TOKEN", server["env"])
        self.assertIn(server["env"]["MCP_TOOL_PROFILE"], ("read-only", "external", "internal"))
        eager = server.get("tools", {})
        self.assertTrue(set(eager) <= {"drive_search", "sheets_read", "gmail_read"})

    def test_config_example_runtime_keys(self):
        data = yaml.safe_load(read("config.example.yaml"))
        for key in ("tool_profile", "dry_run", "audit_log", "retry_attempts"):
            with self.subTest(key=key):
                self.assertIn(key, data)

    def test_readme_documents_operations(self):
        for rel in ("README.md",):
            text = read(rel)
            with self.subTest(file=rel):
                self.assertIn("python -m workspace_operator doctor", text)
                self.assertIn("MCP_DRY_RUN", text)
                self.assertIn("MCP_AUDIT_LOG", text)

    def test_packaging_files_exist(self):
        for rel in ("Dockerfile", "docker-compose.yml", ".dockerignore"):
            with self.subTest(file=rel):
                self.assertTrue((ROOT / rel).exists(), rel)
        requirements = read("requirements.txt")
        self.assertIn("uvicorn", requirements)
        self.assertIn("starlette", requirements)

    def test_readme_documents_http(self):
        for rel in ("README.md",):
            text = read(rel)
            with self.subTest(file=rel):
                self.assertIn("--http", text)
                self.assertIn("--allow-network", text)

    def test_config_example_scopes(self):
        data = yaml.safe_load(read("config.example.yaml"))
        self.assertIn("tool_profile", data)
        self.assertNotIn(
            "https://www.googleapis.com/auth/presentations", data["scopes"]
        )
        self.assertEqual(len(data["scopes"]), 13)



class ReadmeStructureTests(unittest.TestCase):
    """The README is a landing page: short, current and consistent with its translation."""

    FENCE = chr(96) * 3
    TICK = chr(96)

    @classmethod
    def headings(cls, rel: str):
        levels, fence = [], False
        for line in read(rel).splitlines():
            if line.startswith(cls.FENCE):
                fence = not fence
                continue
            if fence:
                continue
            match = re.match(r"(#{1,3}) ", line)
            if match:
                levels.append(len(match.group(1)))
        return levels

    @staticmethod
    def _slug(heading: str) -> str:
        text = re.sub(r"[^\w\s-]", "", heading.strip().lower())
        return re.sub(r"\s", "-", text)

    def _anchors(self, markdown: str) -> set:
        anchors, fence = set(), False
        for line in markdown.splitlines():
            if line.startswith(self.FENCE):
                fence = not fence
                continue
            if fence:
                continue
            match = re.match(r"#{1,6}\s+(.*)", line)
            if match:
                anchors.add(self._slug(match.group(1)))
        return anchors

    def test_readmes_stay_short(self):
        for rel in ("README.md",):
            lines = len(read(rel).splitlines())
            with self.subTest(file=rel):
                self.assertLessEqual(lines, 380, f"{rel} grew to {lines} lines; move detail to docs/")

    def test_readme_states_current_version(self):
        for rel in ("README.md",):
            with self.subTest(file=rel):
                self.assertIn(__version__, read(rel))

    def test_readme_tool_table_has_no_duplicates(self):
        pattern = r"^\| " + self.TICK + r"([a-z_]+)" + self.TICK + r" \| (?:read|write|destructive) \|"
        for rel in ("README.md",):
            rows = re.findall(pattern, read(rel), re.M)
            with self.subTest(file=rel):
                self.assertEqual(len(rows), len(set(rows)), f"duplicate tool rows in {rel}")

    def test_what_you_get_adds_up(self):
        for rel in ("README.md",):
            text = read(rel)
            section_start = None
            for i in range(len(text)):
                if text.startswith("## ", i):
                    title = text[i + 3:].split("\n", 1)[0]
                    if title in ("What you get",):
                        section_start = i
                        break
            self.assertIsNotNone(section_start, f"no what-you-get section in {rel}")
            end = text.find("\n## ", section_start + 1)
            section = text[section_start:] if end == -1 else text[section_start:end]
            values = re.findall(r"^\|[^|\n]+\|\s*(\d+)\s*\|", section, re.M)
            with self.subTest(file=rel):
                self.assertEqual(sum(int(value) for value in values), TOTAL, f"group table in {rel} does not add up")

    def test_relative_doc_links_have_real_anchors(self):
        broken = []
        for rel in ("README.md",):
            base = ROOT / rel
            for target in re.findall(r"\]\(([^)\s]+#[^)\s]+)\)", base.read_text(encoding="utf-8")):
                path, _, anchor = target.partition("#")
                if not path:
                    continue
                dest = (base.parent / path).resolve()
                if not dest.exists():
                    continue  # LinkTests reports missing files
                if anchor not in self._anchors(dest.read_text(encoding="utf-8", errors="ignore")):
                    broken.append(f"{rel} -> {target}")
        self.assertEqual(broken, [], f"broken anchors: {broken}")

    def test_images_use_absolute_urls(self):
        for rel in ("README.md",):
            text = read(rel)
            relative = [
                image
                for image in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text)
                if not image.startswith(("https://", "http://"))
            ]
            with self.subTest(file=rel):
                self.assertEqual(relative, [], f"relative images break PyPI: {relative}")

    def test_no_stale_claims(self):
        for rel in ("README.md",):
            text = read(rel)
            for stale in ("556 unit", "104 handlers", "/mcp/full"):
                with self.subTest(file=rel, stale=stale):
                    self.assertNotIn(stale, text)

    def test_moved_docs_exist_and_are_linked(self):
        for rel in (
            "docs/DOCKER.md",
            "docs/COMPARISON.md",
            "docs/ARCHITECTURE.md",
            "CONTRIBUTING.md",
        ):
            with self.subTest(file=rel):
                self.assertTrue((ROOT / rel).exists(), rel)
        for rel, needles in (
            ("README.md", ("docs/DOCKER.md", "docs/COMPARISON.md", "docs/ARCHITECTURE.md", "CONTRIBUTING.md")),
        ):
            text = read(rel)
            for needle in needles:
                with self.subTest(file=rel, needle=needle):
                    self.assertIn(needle, text)


    def test_documentation_is_english_only(self):
        self.assertFalse((ROOT / "README.ru.md").exists(), "README.ru.md was retired")
        self.assertFalse((ROOT / "docs" / "ru").exists(), "docs/ru was retired")
        offenders = []
        for path in markdown_files():
            text = path.read_text(encoding="utf-8", errors="ignore")
            if "README.ru.md" in text or "docs/ru/" in text:
                offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [], f"Russian documentation links are retired: {offenders}")


if __name__ == "__main__":
    unittest.main()
