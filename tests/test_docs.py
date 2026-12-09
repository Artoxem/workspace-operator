"""Documentation must stay in sync with the code.

These tests fail when a tool is added but not documented, when counts drift,
when a legacy name sneaks back, or when a relative link breaks.
"""

import json
import re
import unittest
from pathlib import Path

import yaml

from workspace_operator.server import _tools
from workspace_operator.toolset.catalog import build_catalog
from workspace_operator.toolset.surface import build_surface

ROOT = Path(__file__).resolve().parents[1]
TOOLS = build_catalog(_tools())
TOOL_NAMES = [tool.name for tool in TOOLS]
TOTAL = len(TOOLS)
CORE = len(build_surface(TOOLS, "core"))
READ_WRITE = len(build_surface(TOOLS, "read-write"))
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
        for rel in ("README.md", "README.ru.md"):
            text = read(rel)
            missing = [
                name
                for name in TOOL_NAMES
                if not re.search(rf"`{re.escape(name)}[`(]", text)
            ]
            with self.subTest(file=rel):
                self.assertEqual(missing, [], f"undocumented in {rel}: {missing}")

    def test_reference_lists_every_tool(self):
        for rel in ("docs/TOOLS_REFERENCE.md", "docs/ru/TOOLS_REFERENCE.md"):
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

    def test_readme_prompt_table_is_exact(self):
        from workspace_operator.server import _prompts

        text = read("README.md")
        start = text.index("### Prompts")
        end = text.index("\n## ", start)
        section = text[start:end]
        rows = re.findall(r"^\| `([a-z_]+)` \|", section, re.M)
        self.assertEqual(sorted(rows), sorted(p.name for p in _prompts()))


    def test_russian_readme_prompt_table_is_exact(self):
        from workspace_operator.server import _prompts

        text = read("README.ru.md")
        start = text.index("### Промпты")
        end = text.index("\n## ", start)
        section = text[start:end]
        rows = re.findall(r"^\| `([a-z_]+)` \|", section, re.M)
        self.assertEqual(sorted(rows), sorted(p.name for p in _prompts()))

    def test_readme_tool_count(self):
        self.assertIn(f"**{TOTAL} tools", read("README.md"))
        self.assertIn(f"**{TOTAL} инструментов", read("README.ru.md"))
        self.assertIn(f"tools-{TOTAL}-informational", read("README.md"))


class DocumentationCoverageTests(unittest.TestCase):
    def test_troubleshooting_exists_and_is_linked(self):
        for rel in ("docs/TROUBLESHOOTING.md", "docs/ru/TROUBLESHOOTING.md"):
            self.assertIn("/healthz", read(rel), rel)
            self.assertIn("421", read(rel), rel)
        self.assertIn("docs/TROUBLESHOOTING.md", read("README.md"))
        self.assertIn("docs/ru/TROUBLESHOOTING.md", read("README.ru.md"))

    def test_readme_states_limitations(self):
        self.assertIn("## Limitations", read("README.md"))
        self.assertIn("## Ограничения", read("README.ru.md"))

    def test_security_lists_every_env_override(self):
        names = [
            "MCP_CONFIG_FILE", "MCP_AUTH_TOKEN", "MCP_TOOL_PROFILE",
            "MCP_ALLOWED_TOOLS", "MCP_DENIED_TOOLS", "MCP_DRY_RUN",
            "MCP_AUDIT_LOG", "MCP_RETRY_ATTEMPTS", "MCP_SCOPE_ROUTING",
            "MCP_ALLOW_PUBLIC_SHARING", "MCP_APPROVAL_DIR", "MCP_APPROVAL_TTL", "MCP_APPROVAL_URL", "GOOGLE_CLIENT_SECRETS_FILE",
            "GOOGLE_TOKEN_FILE", "GOOGLE_BACKUP_DIR", "GOOGLE_LOG_FILE",
            "GOOGLE_LOG_LEVEL",
        ]
        for rel in ("docs/SECURITY.md", "docs/ru/SECURITY.md"):
            text = read(rel)
            missing = [name for name in names if name not in text]
            with self.subTest(file=rel):
                self.assertEqual(missing, [])

    def test_doctor_offline_is_documented(self):
        self.assertIn("--offline", read("README.md"))
        self.assertIn("--offline", read("README.ru.md"))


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
        self.assertIn("https://www.googleapis.com/auth/presentations", scopes)
        self.assertIn("https://www.googleapis.com/auth/tasks", scopes)
        self.assertEqual(len(config["scopes"]), 14)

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
        for rel in ("README.md", "README.ru.md"):
            self.assertIn("ghcr.io/artoxem/workspace-operator", read(rel))


class PromptCatalogTests(unittest.TestCase):
    def test_readme_lists_every_prompt(self):
        from workspace_operator.server import _prompts

        names = [prompt.name for prompt in _prompts()]
        for rel in ("README.md", "README.ru.md", "docs/TOOLS_REFERENCE.md", "docs/ru/TOOLS_REFERENCE.md"):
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
        for label, value in (("core", CORE), ("full", TOTAL), ("read-write", READ_WRITE), ("read-only", READ_ONLY)):
            self.assertIn(f"| `{label}` | {value} |", text)

    def test_russian_readme_profile_table(self):
        text = read("README.ru.md")
        for label, value in (("core", CORE), ("full", TOTAL), ("read-write", READ_WRITE), ("read-only", READ_ONLY)):
            self.assertIn(f"| `{label}` | {value} |", text)

    def test_security_docs(self):
        for rel in ("docs/SECURITY.md", "docs/ru/SECURITY.md"):
            text = read(rel)
            for label, value in (("core", CORE), ("full", TOTAL), ("read-write", READ_WRITE), ("read-only", READ_ONLY)):
                with self.subTest(file=rel, profile=label):
                    self.assertIn(f"| `{label}` | {value} |", text)

    def test_tools_reference_docs(self):
        for rel in ("docs/TOOLS_REFERENCE.md", "docs/ru/TOOLS_REFERENCE.md"):
            text = read(rel)
            with self.subTest(file=rel):
                self.assertIn(f"| `read-write` | {READ_WRITE} |", text)
                self.assertIn(f"| `read-only` | {READ_ONLY} |", text)

    def test_antigravity_guide(self):
        text = read("antigravity/README.md")
        self.assertIn(f"| `read-only` | {READ_ONLY} read tools", text)
        self.assertIn(f"| `read-write` | {READ_WRITE} tools", text)
        self.assertIn(f"| `full` | all {TOTAL} tools", text)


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
        self.assertTrue(server["args"][0].endswith("server.py"))
        self.assertIn("MCP_AUTH_TOKEN", server["env"])

    def test_config_example_runtime_keys(self):
        data = yaml.safe_load(read("config.example.yaml"))
        for key in ("tool_profile", "dry_run", "audit_log", "retry_attempts"):
            with self.subTest(key=key):
                self.assertIn(key, data)

    def test_readme_documents_operations(self):
        for rel in ("README.md", "README.ru.md"):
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
        for rel in ("README.md", "README.ru.md"):
            text = read(rel)
            with self.subTest(file=rel):
                self.assertIn("--http", text)
                self.assertIn("--allow-network", text)

    def test_config_example_scopes(self):
        data = yaml.safe_load(read("config.example.yaml"))
        self.assertIn("tool_profile", data)
        self.assertIn(
            "https://www.googleapis.com/auth/presentations", data["scopes"]
        )
        self.assertEqual(len(data["scopes"]), 14)


if __name__ == "__main__":
    unittest.main()
