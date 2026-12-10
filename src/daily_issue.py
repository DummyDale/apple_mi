"""Render and publish one GitHub issue per Korean collection day."""

import argparse
import html
import json
import os
import re
import subprocess
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from string import Template
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))
SECTIONS = ("iPhone", "Mac", "iPad", "공급망·시장 및 기타")
COVERAGE = {"ok": "정상", "partial": "부분 수집", "failed": "수집 실패"}
VISIBLE_PER_SECTION = 3
BODY_BUDGET = 50_000


def read_jsonl(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def inline_text(text):
    escaped = html.escape(" ".join(text.split()), quote=False).replace("@", "&#64;")
    return re.sub(r"([\\`*_{}\[\]~])", r"\\\1", escaped)


def article_line(headline, article):
    url = article["url"]
    parsed = urlsplit(url)
    if (parsed.scheme not in ("https", "http") or not parsed.hostname
            or parsed.username or parsed.password or re.search(r"[\s<>]", url)):
        raise ValueError(f"Invalid article link for {headline['id']}")
    title = inline_text(headline["title"])
    source = inline_text(headline.get("source") or article.get("publisher") or "매체 미확인")
    published = headline.get("date") or article.get("feed_date")
    published = date.fromisoformat(published[:10]).isoformat() if published else "발행일 미상"
    return f"- [{title}](<{url}>) · {source} · {published}"


def issue_body(root, day, repo):
    folder = root / "exports" / day.isoformat()
    status = json.loads((folder / "status.json").read_text(encoding="utf-8"))
    if status["day"] != day.isoformat():
        raise ValueError("The output folder and collection date do not match")
    collected = datetime.fromisoformat(status["collected"]).astimezone(KST)
    if collected.date() != day:
        raise ValueError("Collection timestamp is outside the requested day")
    articles = {item["id"]: item for item in read_jsonl(folder / "news.jsonl")}
    headlines = read_jsonl(folder / "headlines.jsonl")
    groups = {section: [] for section in SECTIONS}
    seen = set()
    for headline in headlines:
        key = headline["id"]
        if key in seen:
            continue
        article = articles[key]
        tags = headline.get("tags", [])
        products = [product for product in SECTIONS[:3] if product in tags]
        section = products[0] if len(products) == 1 else SECTIONS[-1]
        groups[section].append(article_line(headline, article))
        seen.add(key)

    remaining = BODY_BUDGET
    omitted = 0
    visible = {section: [] for section in groups}
    extra = {section: [] for section in groups}
    for destination, start, stop in ((visible, 0, VISIBLE_PER_SECTION),
                                     (extra, VISIBLE_PER_SECTION, None)):
        for section, lines in groups.items():
            for line in lines[start:stop]:
                line_bytes = len(line.encode("utf-8")) + 1
                if line_bytes <= remaining:
                    destination[section].append(line)
                    remaining -= line_bytes
                else:
                    omitted += 1

    sections = []
    for section, lines in groups.items():
        if not lines:
            continue
        sections.extend([f"### {section} · {len(lines)}건", "", *visible[section], ""])
        if additional := extra[section]:
            sections.extend(["<details>", f"<summary>추가 기사 {len(additional)}건</summary>", "",
                             *additional, "", "</details>", ""])
    if not sections:
        sections.append("게시할 신규 기사 없음" if status["coverage"] == "ok" else "표시 가능한 기사 없음")

    base = f"https://github.com/{repo}/blob/main/exports/{day}"
    template = Template((root / ".github" / "daily-news-issue.md").read_text(encoding="utf-8"))
    return template.substitute(
        marker=f"<!-- apple-mi-daily-news:{day} -->",
        collected=collected.strftime("%Y-%m-%d %H:%M"), coverage=COVERAGE[status["coverage"]],
        records=status["day_records"], headlines=len(seen), sections="\n".join(sections).rstrip(),
        overflow=f"본문에 표시하지 못한 기사 {omitted}건은 전체 기록에서 확인할 수 있습니다.\n\n" if omitted else "",
        news_url=f"{base}/news.jsonl", status_url=f"{base}/status.json",
    )


def api(method, endpoint, *args, payload=None):
    result = subprocess.run(
        ["gh", "api", "--method", method, endpoint, *args],
        input=json.dumps(payload, ensure_ascii=False) if payload is not None else None,
        capture_output=True, encoding="utf-8", check=False,
    )
    if result.returncode:
        raise RuntimeError(f"GitHub {method} {endpoint} failed: {result.stderr.strip()}")
    return result.stdout


def publish(repo, day, title, body):
    endpoint = f"repos/{repo}/issues"
    since = datetime.combine(day, time.min, KST).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    query = '.[] | select(has("pull_request") | not) | {number, title, body, login: .user.login, html_url} | @json'
    issues = api("GET", endpoint, "--paginate", "--jq", query, "-f", "state=all",
                 "-f", f"since={since}", "-F", "per_page=100")
    marker = f"<!-- apple-mi-daily-news:{day} -->"
    matches = [issue for issue in map(json.loads, issues.splitlines())
               if issue["login"] == "github-actions[bot]" and (issue["body"] or "").startswith(marker)]
    if len(matches) > 1:
        raise ValueError(f"Multiple generated issues exist for {day}")
    if matches and matches[0]["body"] == body and matches[0]["title"] == title:
        return matches[0]["html_url"]
    if matches:
        path = f"{endpoint}/{matches[0]['number']}"
        return json.loads(api("PATCH", path, "--input", "-", payload={"title": title, "body": body}))["html_url"]
    return json.loads(api("POST", endpoint, "--input", "-", payload={"title": title, "body": body}))["html_url"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--day", type=date.fromisoformat, default=datetime.now(KST).date())
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    repo = os.environ["GITHUB_REPOSITORY"] if args.publish else "DummyDale/apple_mi"
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Invalid GitHub repository name")
    body = issue_body(ROOT, args.day, repo)
    if args.publish:
        title = f"Apple MI 수집 뉴스 | {args.day}"
        print(publish(repo, args.day, title, body))
    else:
        print(body, end="")


if __name__ == "__main__":
    main()
