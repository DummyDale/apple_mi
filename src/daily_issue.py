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
from urllib.parse import urljoin, urlsplit


ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))
AXES = {'strategy': '① Apple 전략·동향', 'market': '② 시장 반응·판매량',
        'vendor': '③ 벤더 동향', 'other': '미분류'}
PRODUCTS = {'iphone': 'iPhone', 'services': '서비스', 'mac': 'Mac', 'ipad': 'iPad',
            'wearables': '웨어러블', 'home': '홈', 'other': '기타'}
COVERAGE = {"ok": "정상", "partial": "부분 수집", "failed": "수집 실패"}
VISIBLE_PER_SECTION = 3
REPORT_BUDGET = 50_000
REVIEW_NOTES = re.compile(
    r"^#{2,6}[ \t]+(?:수집(?:\s*[·ㆍ/]\s*검토)?|추가 점검\s*[·ㆍ/]\s*검토)\s*(?:현황|범위)\b",
    re.MULTILINE,
)
REPORT_LINK = re.compile(r"\]\((?P<path>(?:\.{1,2}/|\d{4}-\d{2}-\d{2}).*?)\)")


def read_jsonl(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def inline_text(text):
    escaped = html.escape(" ".join(text.split()), quote=False).replace("@", "&#64;")
    return re.sub(r"([\\`*_{}\[\]~])", r"\\\1", escaped)


def article_line(headline, article):
    url = article.get("origin_url") or article["url"]
    parsed = urlsplit(url)
    if (parsed.scheme not in ("https", "http") or not parsed.hostname
            or parsed.username or parsed.password or re.search(r"[\s<>]", url)):
        raise ValueError(f"Invalid article link for {headline['id']}")
    title = inline_text(headline["title"])
    source = inline_text(headline.get("source") or article.get("publisher") or "매체 미확인")
    published = headline.get("date") or article.get("feed_date")
    published = date.fromisoformat(published[:10]).isoformat() if published else "발행일 미상"
    return f"- [{title}](<{url}>) · {source} · {published}"


def latest_report(root, day):
    folder = root / "reports" / "daily"
    versions = []
    for path in folder.glob(f"{day}*.md"):
        match = re.fullmatch(rf"{day}(?:-v([1-9]\d*))?\.md", path.name)
        if match and path.is_file():
            versions.append((int(match[1] or 0), path))
    return max(versions)[1] if versions else None


def report_content(path, url):
    content = REVIEW_NOTES.split(path.read_text(encoding="utf-8"), maxsplit=1)[0].strip()
    if not content:
        raise ValueError(f"Analysis report has no content: {path.name}")
    content = REPORT_LINK.sub(lambda match: f"]({urljoin(url, match['path'])})", content)
    content_bytes = content.encode("utf-8")
    if len(content_bytes) > REPORT_BUDGET:
        preview = content_bytes[:REPORT_BUDGET].decode("utf-8", errors="ignore")
        content = preview.rpartition("\n\n")[0]
    return f"{content}\n\n[분석 일보 전문]({url})".lstrip()


def unreviewed_headlines(folder, headlines):
    pending = "**기사 분석 전** · 원문 검토 후 주요 뉴스와 시사점 업데이트"
    if not headlines:
        return pending

    articles = {item["id"]: item for item in read_jsonl(folder / "news.jsonl")}
    groups = {}
    for headline in headlines:
        article = articles[headline["id"]]
        axis = article.get('axis', 'other')
        if axis not in AXES:
            axis = 'other'
        products = article.get('product') or [tag.lower() for tag in article.get('tags', [])]
        product = next((p for p in PRODUCTS if p in products), 'other')
        group = groups.setdefault((axis, product), [])
        if len(group) < VISIBLE_PER_SECTION:
            group.append(article_line(headline, article))

    sections = [pending, "", "<details>", "<summary>수집 기사 미리보기</summary>", ""]
    for axis, label in AXES.items():
        if any(key[0] == axis for key in groups):
            sections.extend([f"### {label}", ""])
        for product, name in PRODUCTS.items():
            if lines := groups.get((axis, product)):
                sections.extend([f"#### {name}", "", *lines, ""])
    return "\n".join([*sections, "</details>"])


def issue_body(root, day, repo):
    base = f"https://github.com/{repo}/blob/main"
    folder = root / "exports" / day.isoformat()
    status_path = folder / "status.json"
    report = latest_report(root, day)
    headlines = {}
    collection = "당일 수집 기록 없음"
    if status_path.is_file() or report is None:
        status = json.loads(status_path.read_text(encoding="utf-8"))
        if status["day"] != day.isoformat():
            raise ValueError("The output folder and collection date do not match")
        collected = datetime.fromisoformat(status["collected"]).astimezone(KST)
        if collected.date() != day:
            raise ValueError("Collection timestamp is outside the requested day")
        for headline in read_jsonl(folder / "headlines.jsonl"):
            headlines.setdefault(headline["id"], headline)
        export_url = f"{base}/exports/{day}"
        collection = (
            f"{collected:%H:%M} KST · {COVERAGE[status['coverage']]} · 기사 목록 {len(headlines)}건 · "
            f"[전체 수집 기록]({export_url}/news.jsonl) · [출처별 상태]({export_url}/status.json)"
        )

    news = (
        report_content(report, f"{base}/reports/daily/{report.name}")
        if report else unreviewed_headlines(folder, list(headlines.values()))
    )
    template = Template((root / ".github" / "daily-news-issue.md").read_text(encoding="utf-8"))
    return template.substitute(
        marker=f"<!-- apple-mi-daily-news:{day} -->", news=news, collection=collection,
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
        if __package__:
            from .check_report import warnings
        else:
            from check_report import warnings
        report = latest_report(ROOT, args.day)
        if report:
            for number, reason in warnings(report.read_text(encoding='utf-8')):
                print(f'::warning line={number}::{reason}')
        title = f"Apple MI 뉴스 | {args.day}"
        print(publish(repo, args.day, title, body))
    else:
        print(body, end="")


if __name__ == "__main__":
    main()
