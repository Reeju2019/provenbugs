"""What a review found, and the forms of it that a program reads: JSON, SARIF and GitHub.

Models write much of the text here, and can copy it from the code that they review. JSON and
SARIF escape it, and `annotations` cleans it before a log shows it.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from urllib.parse import quote

from .sandbox import FAILED

SAID = {
    "assert": "fails",
    "crash": "makes the code raise an error",
    "timeout": "never ends",
    "pass": "passes, so it shows nothing",
    "invalid": "is broken",
    "inconsistent": "is inconsistent",
}
# The kinds of findings, by what the test did. GitHub groups results with them.
RULES = {
    "assert": ("check-fails", "A test of the changed code fails"),
    "crash": ("code-raises-error", "The changed code raises an error"),
    "timeout": ("never-ends", "The changed code never ends"),
    "import": ("breaks-import", "The change breaks the import of a file"),
    "pass": ("not-proven", "A finding whose test shows nothing"),
    "inconsistent": ("inconsistent-test", "A test gives different outcomes"),
}


@dataclass
class Report:
    """Everything that a review has to say."""

    # Each with file, line, problem, proof, outcome, detail, failed_before, sandbox_limit,
    # sandbox_hint. The line is None if the file does not have the one that the model named.
    # With more than one model, "models" names those that found it.
    findings: list[dict] = field(default_factory=list)
    reviewed: int = 0
    hidden: int = 0
    hidden_for_sandbox: int = 0
    # Files that no model was asked about, because there is nothing to find.
    unchanged: list[str] = field(default_factory=list)
    only_moved: list[str] = field(default_factory=list)
    # Each with file and reason.
    not_reviewed: list[dict] = field(default_factory=list)

    def leave_out(self, file: str, reason: str) -> None:
        self.not_reviewed.append({"file": file, "reason": reason})

    @property
    def status(self) -> int:
        return 2 if self.not_reviewed else 1 if self.findings else 0


def as_json(report: Report) -> str:
    # Only ASCII, so that no character in it can do anything to a terminal. And "##[" is a
    # command in the log of GitHub Actions, so one "#" is written as its number: it reads the same.
    return json.dumps(asdict(report), indent=2).replace("##[", "#\\u0023[") + "\n"


def proves(finding: dict) -> bool:
    """Return True if the finding has a failing test that is not explained otherwise."""
    failed = finding["outcome"] in FAILED or finding["outcome"] == "import"
    return failed and not finding["sandbox_limit"] and not finding["failed_before"]


def _message(finding: dict) -> str:
    lines = [finding["problem"]]
    if finding["outcome"] != "import":
        reason = finding["detail"].partition("\n")[0]
        said = SAID[finding["outcome"]]
        lines.append(f"Its test {said}{f' ({reason})' if reason else ''}:")
        lines.append(finding["proof"].expandtabs(4).rstrip())
    if "models" in finding:
        lines.append(f"Found by {' and '.join(finding['models'])}.")
    if finding["failed_before"]:
        lines.append("This test also fails without your change.")
    if finding["sandbox_limit"]:
        lines.append(f"This does not count: {finding['sandbox_limit']}.")
    if finding["sandbox_hint"]:
        lines.append(f"The sandbox may be the reason: {finding['sandbox_hint']}.")
    return "\n".join(lines)


def _rule(finding: dict) -> tuple[str, str]:
    return RULES.get(finding["outcome"], RULES["pass"])


def sarif(report: Report, version: str) -> str:
    """Return the findings in the format SARIF 2.1.0, which GitHub and editors can show."""
    results = []
    for finding in report.findings:
        # In a SARIF message, square brackets make a link.
        text = _message(finding).replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
        same = json.dumps([finding["file"], finding["proof"]]).encode()
        results.append(
            {
                "ruleId": _rule(finding)[0],
                "level": "warning" if proves(finding) else "note",
                "message": {"text": text},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {
                                "uri": quote(finding["file"]),
                                "uriBaseId": "%SRCROOT%",
                            },
                            # A place is needed, so a finding without a line goes to the top.
                            "region": {"startLine": finding["line"] or 1},
                        }
                    }
                ],
                "partialFingerprints": {"provenbugsTest/v1": hashlib.sha256(same).hexdigest()[:32]},
            }
        )
    driver = {
        "name": "provenbugs",
        "version": version,
        "informationUri": "https://github.com/Reeju2019/provenbugs",
        "rules": [
            {"id": name, "shortDescription": {"text": text}}
            for name, text in dict(RULES.values()).items()
        ],
    }
    document = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{"tool": {"driver": driver}, "results": results}],
    }
    return json.dumps(document, indent=2) + "\n"


def _command(kind: str, message: str, file: str, line: int | None, clean) -> str:
    def escape(text: str) -> str:
        return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

    where = "file=" + escape(clean(file)).replace(":", "%3A").replace(",", "%2C")
    if line is not None:
        where += f",line={line}"
    lines = "\n".join(map(clean, message.split("\n")))
    return f"::{kind} {where},title=provenbugs::{escape(lines)}"


def annotation(finding: dict, clean: Callable[[str], str]) -> str:
    """Return the workflow command that shows a finding at its line of a pull request."""
    kind = "warning" if proves(finding) else "notice"
    return _command(kind, _message(finding), finding["file"], finding["line"], clean)


def closing(report: Report, clean: Callable[[str], str]) -> list[str]:
    """Return the commands for what was not reviewed, and a summary line."""
    left = [
        _command("notice", f"Not reviewed: {entry['reason']}", entry["file"], None, clean)
        for entry in report.not_reviewed
    ]
    return [*left, f"Files reviewed: {report.reviewed}. Findings: {len(report.findings)}."]
