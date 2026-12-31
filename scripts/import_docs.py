"""One-off: copy selected pages from a local clone of github.com/18F/handbook into data/docs.

Usage: python -m scripts.import_docs /path/to/handbook
The cleaned output is committed, so nobody needs to run this to use the app.
"""

import re
import sys
from pathlib import Path

PAGES = """
travel-and-leave/leave
travel-and-leave/overtime
travel-and-leave/fmla
travel-and-leave/advanced-sick-leave
travel-and-leave/going-out-of-office
general-information-and-resources/employee-resources-policies/work-schedules
general-information-and-resources/employee-resources-policies/transit-benefit
general-information-and-resources/employee-resources-policies/veterans-service-members
general-information-and-resources/tech-policies/password-requirements
general-information-and-resources/tech-policies/security-incidents
general-information-and-resources/sensitive-information
general-information-and-resources/software
general-information-and-resources/purchase-requests
general-information-and-resources/reasonable-accommodations
general-information-and-resources/distributed
getting-started/equipment
getting-started/how-to-log-in
getting-started/piv
getting-started/classes/travel-101
getting-started/classes/benefits
hiring-staying-or-changing-jobs/promotions
hiring-staying-or-changing-jobs/leaving-tts
hiring-staying-or-changing-jobs/term-extensions
performance-management/index
performance-management/mid-year
training-and-development/index
training-and-development/conferences-events-training
training-and-development/idp
tools/google-drive
tools/zoom
tools/virtual-desktop
tools/slack/guidelines
about-us/code-of-conduct
""".split()


STARTS_BLOCK = re.compile(r"\s*([-*+#>|]|\d+\.|```)")


def unwrap(body: str) -> str:
    """Join hard-wrapped lines so passages read as normal paragraphs."""
    lines: list[str] = []
    in_code = False
    for line in body.splitlines():
        fence = line.lstrip().startswith("```")
        previous = lines[-1] if lines else ""
        joinable = previous.strip() and not re.match(r"\s*([#|]|```)", previous)
        if line.strip() and joinable and not (in_code or fence or STARTS_BLOCK.match(line)):
            lines[-1] = f"{previous.rstrip()} {line.strip()}"
        else:
            lines.append(line.rstrip())
        in_code ^= fence
    return "\n".join(lines)


def clean(raw: str) -> tuple[str, str]:
    _, front, body = raw.split("---", 2)
    title = re.search(r"^title:\s*(.+)$", front, re.M).group(1).strip("\"' ")
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    body = re.sub(r'\{%\s*slack_channel\s+"([^"]+)"[^%]*%\}', r"#\1", body)
    body = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", body)
    # Links keep their text. Targets may hold a {% page %} tag, so handle those first.
    body = re.sub(r"\[([^\]]+)\]\(\s*\{%.*?%\}[^)]*\)", r"\1", body, flags=re.S)
    body = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", body)
    body = re.sub(r"\{%.*?%\}|\{\{.*?\}\}|\{#[^}]*\}", "", body, flags=re.S)
    body = re.sub(r"</?[a-zA-Z][^>]*>", "", body)
    body = body.replace("\\-", "-").replace("\\+", "+").replace("\\=", "=").replace("\\*", "*")
    body = body.replace("**", "")
    body = re.sub(r"-{4,}", "---", re.sub(r"(?<=\S)[ \t]{2,}", " ", body))  # table padding
    return title, re.sub(r"\n{3,}", "\n\n", unwrap(body)).strip()


def main() -> None:
    root = Path(sys.argv[1]) / "pages"
    out = Path("data/docs")
    out.mkdir(parents=True, exist_ok=True)
    for page in PAGES:
        title, body = clean((root / f"{page}.md").read_text(encoding="utf-8"))
        url = f"https://github.com/18F/handbook/blob/c220f93896b39e9e4ab0f486a1d5bf346ac06e3e/pages/{page}.md"
        name = page.removesuffix("/index").replace("/", "__") + ".md"
        (out / name).write_text(f"title: {title}\nsource: {url}\n\n{body}\n", encoding="utf-8")
    print(f"wrote {len(PAGES)} documents")


if __name__ == "__main__":
    main()
