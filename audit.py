#!/usr/bin/env python3
"""로컬 Git 저장소의 활동 통계를 HTML로 생성하고 브라우저로 연다."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import webbrowser
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path


class RepositoryNotFoundError(RuntimeError):
    """분석 대상 Git 저장소를 찾지 못한 경우."""


def run_git(repo: Path, *args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip() or "Git 명령 실행에 실패했습니다.")
    return result.stdout.strip()


def find_repository(requested: str | None) -> Path:
    # 경로를 직접 지정하지 않았다면 audit.py가 놓인 폴더만 검사한다.
    # 이렇게 해야 다른 터미널의 현재 위치에 우연히 존재하는 저장소를 잘못
    # 분석하지 않고, 학생이 프로젝트 루트에 파일을 두었는지 확인할 수 있다.
    candidates = []
    if requested:
        candidates.append(Path(requested).expanduser().resolve())
    else:
        candidates.append(Path(__file__).resolve().parent)
    for candidate in candidates:
        try:
            root = run_git(candidate, "rev-parse", "--show-toplevel")
            if root:
                return Path(root).resolve()
        except (OSError, RuntimeError):
            pass
    checked = candidates[0]
    raise RepositoryNotFoundError(
        "Git 저장소를 발견하지 못했습니다.\n\n"
        f"확인한 폴더: {checked}\n\n"
        "audit.py 파일을 .git 폴더가 있는 Git 저장소의 루트 폴더로 옮긴 뒤, "
        "그 폴더에서 다시 실행해 주세요.\n"
        "예: python audit.py"
    )


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def collect(repo: Path) -> dict:
    # 구분 문자는 커밋 메시지에 거의 등장하지 않는 ASCII unit/record separator를 사용한다.
    fmt = "%H%x1f%aI%x1f%cI%x1f%an%x1f%ae%x1f%s%x1e"
    # 현재 체크아웃된 브랜치의 도달 가능한 이력을 집계한다. 병합되지 않은 다른
    # 브랜치까지 더해 동일 커밋 흐름을 중복 평가하는 일을 피한다.
    raw = run_git(repo, "log", "--date=iso-strict", f"--pretty=format:{fmt}")
    commits = []
    for record in raw.split("\x1e"):
        fields = record.strip().split("\x1f")
        if len(fields) != 6:
            continue
        commit_hash, author_time, commit_time, author, email, subject = fields
        authored = parse_iso(author_time)
        committed = parse_iso(commit_time)
        commits.append(
            {
                "hash": commit_hash,
                "author_time": authored.isoformat(),
                "commit_time": committed.isoformat(),
                "date": authored.date().isoformat(),
                "author": author,
                "email": email,
                "subject": subject,
                "date_gap_hours": round(abs((committed - authored).total_seconds()) / 3600, 1),
            }
        )
    if not commits:
        raise RuntimeError("분석할 커밋이 없습니다.")

    commits.sort(key=lambda item: item["author_time"])
    today = date.today()
    first = date.fromisoformat(commits[0]["date"])
    # 과거 이력부터 실행일까지 보여 주되 미래 날짜 커밋 때문에 기간이 무한히 늘지 않게 제한한다.
    last_commit = date.fromisoformat(commits[-1]["date"])
    display_end = max(today, last_commit) if last_commit <= today + timedelta(days=366) else today
    counts = Counter(item["date"] for item in commits)
    daily = []
    cursor = first
    while cursor <= display_end:
        daily.append({"date": cursor.isoformat(), "count": counts.get(cursor.isoformat(), 0)})
        cursor += timedelta(days=1)

    contributors = Counter(item["author"] for item in commits)
    suspicious = [
        item for item in commits
        if date.fromisoformat(item["date"]) > today + timedelta(days=1)
        or item["date_gap_hours"] >= 24
    ]
    branch = run_git(repo, "branch", "--show-current", check=False) or "(detached HEAD)"
    head = run_git(repo, "rev-parse", "--short", "HEAD")
    remote = run_git(repo, "remote", "get-url", "origin", check=False) or "없음"
    status = run_git(repo, "status", "--porcelain", check=False)
    active_days = len(counts)
    peak_date, peak_count = max(counts.items(), key=lambda item: item[1])
    period = len(daily)
    return {
        "repository": repo.name,
        "path": str(repo),
        "branch": branch,
        "head": head,
        "remote": remote,
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "today": today.isoformat(),
        "first": first.isoformat(),
        "last_commit": last_commit.isoformat(),
        "period": period,
        "total": len(commits),
        "active_days": active_days,
        "activity_rate": round(active_days / period * 100, 1),
        "daily_average": round(len(commits) / period, 2),
        "active_average": round(len(commits) / active_days, 2),
        "peak_date": peak_date,
        "peak_count": peak_count,
        "dirty_files": len(status.splitlines()) if status else 0,
        "contributors": [{"name": name, "count": count} for name, count in contributors.most_common()],
        "suspicious": suspicious,
        "daily": daily,
        "commits": commits,
    }


HTML = r'''<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Git 감사 보고서 — __TITLE__</title><style>
:root{--bg:#f4f7fb;--card:#fff;--ink:#172033;--muted:#6b7689;--line:#e3e8f1;--blue:#315bd5;--cyan:#25a5be;--red:#d94962;--green:#14835a}*{box-sizing:border-box}body{margin:0;color:var(--ink);background:linear-gradient(145deg,#edf2ff,#f8f9fc 42%,#f4f7fb);font-family:Inter,"Pretendard","Noto Sans KR",system-ui,sans-serif}.wrap{width:min(1200px,calc(100% - 30px));margin:38px auto 60px}header{display:flex;align-items:flex-end;justify-content:space-between;gap:18px;margin-bottom:22px}.eyebrow{color:var(--blue);font-size:12px;font-weight:850;letter-spacing:.14em}h1{margin:6px 0;font-size:clamp(29px,4vw,45px);letter-spacing:-.04em}.sub,.muted{color:var(--muted);font-size:12px;line-height:1.55}.badge{padding:9px 13px;background:#edf2ff;color:#3153ad;border-radius:999px;font-size:12px}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:14px}.card,.panel{background:rgba(255,255,255,.94);border:1px solid var(--line);border-radius:17px;box-shadow:0 10px 30px rgba(25,43,75,.07)}.card{padding:20px}.label{color:var(--muted);font-size:12px;font-weight:700}.value{margin-top:8px;font-size:26px;font-weight:850;letter-spacing:-.035em}.unit{margin-left:3px;color:var(--muted);font-size:13px}.grid{display:grid;grid-template-columns:2fr 1fr;gap:14px}.panel{padding:21px}.panel-head{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:15px}h2{margin:0;font-size:17px}#chart{width:100%;height:320px;display:block}.gridline{stroke:#edf0f5}.axis{fill:#8590a2;font-size:10px}.bar{fill:url(#grad)}.insights{display:grid;gap:10px}.insight{padding:13px;border:1px solid var(--line);border-radius:11px;background:#fafbfe}.insight strong{display:block;margin-top:5px;font-size:18px}.insight small{display:block;margin-top:4px;color:var(--muted);line-height:1.45}.wide{margin-top:14px}.scroll{max-height:460px;overflow:auto;border:1px solid var(--line);border-radius:11px}table{width:100%;border-collapse:collapse;font-size:12px}th{position:sticky;top:0;z-index:1;padding:11px 12px;background:#f5f7fb;color:#59667a;text-align:left}td{padding:10px 12px;border-top:1px solid #edf0f5}td.num,th.num{text-align:right}.zero{color:#9fa8b6}.warn{color:var(--red)}.ok{color:var(--green)}.meta{display:grid;grid-template-columns:120px 1fr;gap:8px 14px;font-size:12px}.meta b{color:#536075}.meta span{overflow-wrap:anywhere}.actions{display:flex;gap:8px}.actions button{padding:9px 12px;border:0;border-radius:9px;background:#edf2ff;color:#294ba8;font-weight:750;cursor:pointer}footer{text-align:center;margin-top:18px;color:#8b95a5;font-size:11px}@media(max-width:820px){.cards{grid-template-columns:1fr 1fr}.grid{grid-template-columns:1fr}header{align-items:flex-start;flex-direction:column}}@media print{body{background:#fff}.wrap{width:100%;margin:0}.card,.panel{box-shadow:none}.actions{display:none}.scroll{max-height:none}}
</style></head><body><main class="wrap">
<header><div><div class="eyebrow">GIT REPOSITORY AUDIT</div><h1>Git 개발 활동 보고서</h1><div class="sub" id="repoTitle"></div></div><div class="actions"><button onclick="print()">PDF / 인쇄</button></div></header>
<section class="cards"><article class="card"><div class="label">첫 커밋</div><div class="value" id="first"></div></article><article class="card"><div class="label">보고서 기준일</div><div class="value" id="today"></div></article><article class="card"><div class="label">관찰 기간</div><div class="value"><span id="period"></span><span class="unit">일</span></div></article><article class="card"><div class="label">전체 커밋</div><div class="value"><span id="total"></span><span class="unit">회</span></div></article></section>
<section class="grid"><article class="panel"><div class="panel-head"><h2>일별 커밋 추이</h2><span class="muted">0회 날짜 포함</span></div><svg id="chart"></svg></article><aside class="panel"><div class="panel-head"><h2>활동 요약</h2></div><div class="insights" id="insights"></div></aside></section>
<section class="panel wide"><div class="panel-head"><h2>저장소 정보</h2><span class="badge" id="headBadge"></span></div><div class="meta" id="meta"></div></section>
<section class="panel wide"><div class="panel-head"><h2>일별 상세</h2><span class="muted" id="dayCount"></span></div><div class="scroll"><table><thead><tr><th>날짜</th><th>요일</th><th class="num">커밋</th></tr></thead><tbody id="dailyRows"></tbody></table></div></section>
<section class="panel wide"><div class="panel-head"><h2>커밋 상세</h2><span class="muted">작성 시각과 반영 시각 차이 포함</span></div><div class="scroll"><table><thead><tr><th>작성 시각</th><th>작성자</th><th>내용</th><th>해시</th><th class="num">시각 차이</th></tr></thead><tbody id="commitRows"></tbody></table></div></section>
<footer>로컬 Git 이력을 기반으로 생성된 참고 보고서입니다. 커밋 작성 날짜와 로컬 저장소는 사용자가 변경할 수 있으므로 단독 평가 근거로 사용하지 마세요.</footer>
</main><script>const DATA=__DATA__;const $=s=>document.querySelector(s),fmt=s=>new Date(s+'T00:00:00').toLocaleDateString('ko-KR'),wd=s=>['일','월','화','수','목','금','토'][new Date(s+'T00:00:00').getDay()];
$('#repoTitle').textContent=`${DATA.repository} · ${DATA.branch} 브랜치`;$('#first').textContent=fmt(DATA.first);$('#today').textContent=fmt(DATA.today);$('#period').textContent=DATA.period.toLocaleString();$('#total').textContent=DATA.total.toLocaleString();$('#headBadge').textContent='HEAD · '+DATA.head;
$('#insights').innerHTML=`<div class="insight"><span class="label">가장 활발한 날</span><strong>${DATA.peak_date} · ${DATA.peak_count}회</strong></div><div class="insight"><span class="label">활동일</span><strong>${DATA.active_days}일 (${DATA.activity_rate}%)</strong><small>전체 관찰 기간 대비</small></div><div class="insight"><span class="label">하루 / 활동일 평균</span><strong>${DATA.daily_average} / ${DATA.active_average}회</strong></div><div class="insight"><span class="label">시각 이상 신호</span><strong class="${DATA.suspicious.length?'warn':'ok'}">${DATA.suspicious.length}건</strong><small>미래 작성 또는 작성·반영 시각 24시간 이상 차이. 이상 신호가 곧 조작을 의미하지는 않습니다.</small></div>`;
$('#meta').innerHTML=`<b>로컬 경로</b><span>${esc(DATA.path)}</span><b>원격 저장소</b><span>${esc(DATA.remote)}</span><b>현재 브랜치</b><span>${esc(DATA.branch)}</span><b>마지막 커밋일</b><span>${DATA.last_commit}</span><b>작성자</b><span>${DATA.contributors.map(x=>esc(x.name)+' ('+x.count+'회)').join(', ')}</span><b>미커밋 변경</b><span class="${DATA.dirty_files?'warn':'ok'}">${DATA.dirty_files}개 항목</span><b>생성 시각</b><span>${new Date(DATA.generated).toLocaleString('ko-KR')}</span>`;
$('#dayCount').textContent=`총 ${DATA.daily.length}일`;$('#dailyRows').innerHTML=[...DATA.daily].reverse().map(d=>`<tr class="${d.count?'':'zero'}"><td>${d.date}</td><td>${wd(d.date)}요일</td><td class="num">${d.count}회</td></tr>`).join('');$('#commitRows').innerHTML=[...DATA.commits].reverse().map(c=>`<tr><td>${new Date(c.author_time).toLocaleString('ko-KR')}</td><td>${esc(c.author)}</td><td>${esc(c.subject)}</td><td>${c.hash.slice(0,8)}</td><td class="num ${c.date_gap_hours>=24?'warn':''}">${c.date_gap_hours}시간</td></tr>`).join('');
function esc(s){const d=document.createElement('div');d.textContent=s;return d.innerHTML}function draw(){const days=DATA.daily,svg=$('#chart'),w=svg.clientWidth||700,h=320,m={t:10,r:7,b:35,l:34},iw=w-m.l-m.r,ih=h-m.t-m.b,max=Math.max(5,...days.map(d=>d.count)),step=iw/days.length,bw=Math.max(1,step*.68);svg.setAttribute('viewBox',`0 0 ${w} ${h}`);svg.innerHTML='<defs><linearGradient id="grad" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#315bd5"/><stop offset="1" stop-color="#25a5be"/></linearGradient></defs>';[0,.25,.5,.75,1].forEach(q=>{const y=m.t+ih*(1-q),v=Math.round(max*q);svg.insertAdjacentHTML('beforeend',`<line class="gridline" x1="${m.l}" y1="${y}" x2="${w-m.r}" y2="${y}"/><text class="axis" x="${m.l-7}" y="${y+4}" text-anchor="end">${v}</text>`)});days.forEach((d,i)=>{const bh=d.count/max*ih,x=m.l+i*step+(step-bw)/2,y=m.t+ih-bh;svg.insertAdjacentHTML('beforeend',`<rect class="bar" x="${x}" y="${y}" width="${bw}" height="${bh}" rx="1"><title>${d.date}: ${d.count}회</title></rect>`)});[0,Math.floor((days.length-1)/2),days.length-1].forEach(i=>{const x=m.l+(i+.5)*step;svg.insertAdjacentHTML('beforeend',`<text class="axis" x="${x}" y="${h-9}" text-anchor="middle">${days[i].date.slice(5)}</text>`)});}draw();let t;addEventListener('resize',()=>{clearTimeout(t);t=setTimeout(draw,120)});</script></body></html>'''


def make_html(data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return HTML.replace("__TITLE__", escape(data["repository"])).replace("__DATA__", payload)


def make_repository_guide(checked_path: str) -> str:
    safe_path = escape(checked_path)
    return f'''<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Git 저장소를 찾을 수 없습니다</title><style>
*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:linear-gradient(145deg,#edf2ff,#f7f9fc 48%,#f2f5fa);color:#172033;font-family:Inter,"Pretendard","Noto Sans KR",system-ui,sans-serif}}main{{width:min(760px,100%);background:#fff;border:1px solid #e2e7f0;border-radius:22px;box-shadow:0 20px 60px rgba(25,43,75,.12);overflow:hidden}}.top{{padding:30px 32px 24px;background:linear-gradient(135deg,#fff6f7,#fff)}}.icon{{display:grid;place-items:center;width:48px;height:48px;border-radius:14px;background:#ffe8ec;color:#d8405a;font-size:25px;font-weight:900}}h1{{margin:17px 0 8px;font-size:clamp(25px,4vw,36px);letter-spacing:-.04em}}p{{margin:0;color:#687488;line-height:1.65}}.body{{padding:26px 32px 32px}}.label{{margin-bottom:7px;color:#6b7689;font-size:12px;font-weight:800}}.path{{padding:13px 15px;border:1px solid #e1e6ef;border-radius:10px;background:#f7f9fc;font:13px ui-monospace,Consolas,monospace;overflow-wrap:anywhere}}h2{{margin:25px 0 13px;font-size:17px}}.steps{{display:grid;gap:10px}}.step{{display:grid;grid-template-columns:30px 1fr;gap:10px;align-items:start;padding:13px;border:1px solid #e5e9f1;border-radius:11px}}.num{{display:grid;place-items:center;width:26px;height:26px;border-radius:50%;background:#315bd5;color:#fff;font-size:12px;font-weight:850}}.step b{{display:block;margin:2px 0 4px}}.step span{{color:#6b7689;font-size:13px;line-height:1.5}}pre{{margin:14px 0 0;padding:15px;border-radius:11px;background:#172033;color:#e9efff;font:13px ui-monospace,Consolas,monospace;overflow:auto}}.tree{{color:#536075;background:#f7f9fc;border:1px solid #e3e8f1}}.note{{margin-top:18px;padding:12px 14px;border-radius:10px;background:#fff8e5;color:#755c1c;font-size:12px;line-height:1.55}}@media(max-width:520px){{.top,.body{{padding-left:20px;padding-right:20px}}}}
</style></head><body><main><section class="top"><div class="icon">!</div><h1>Git 저장소를 찾을 수 없습니다</h1><p><code>audit.py</code>가 Git 저장소의 루트 폴더에 있는지 확인해 주세요.</p></section><section class="body"><div class="label">확인한 폴더</div><div class="path">{safe_path}</div><h2>다음 순서로 다시 실행하세요</h2><div class="steps"><div class="step"><div class="num">1</div><div><b>저장소 루트 폴더를 찾습니다.</b><span>숨김 폴더인 <code>.git</code>과 학생의 소스 코드가 함께 들어 있는 최상위 폴더입니다.</span></div></div><div class="step"><div class="num">2</div><div><b>audit.py를 그 폴더로 옮깁니다.</b><span>아래 구조처럼 <code>.git</code>과 <code>audit.py</code>가 같은 단계에 있어야 합니다.</span></div></div><div class="step"><div class="num">3</div><div><b>audit.py를 다시 실행합니다.</b><span>더블클릭하거나 해당 폴더에서 PowerShell 명령을 실행하세요.</span></div></div></div><pre class="tree">학생프로젝트/
├─ .git/
├─ 소스코드/
└─ audit.py</pre><pre>python audit.py</pre><div class="note">저장소가 없는 상태에서는 통계 보고서를 만들 수 없습니다. Git으로 초기화되지 않은 프로젝트라면 먼저 <code>git init</code>으로 저장소를 만들거나, 올바른 저장소 폴더를 확인하세요.</div></section></main></body></html>'''


def main() -> int:
    parser = argparse.ArgumentParser(description="Git 저장소 활동 보고서를 생성합니다.")
    parser.add_argument("repository", nargs="?", help="분석할 Git 저장소 경로(기본: 현재 폴더)")
    parser.add_argument("-o", "--output", default="git-audit-report.html", help="출력 HTML 파일명")
    parser.add_argument("--no-open", action="store_true", help="보고서 생성 후 브라우저를 열지 않음")
    args = parser.parse_args()
    try:
        repo = find_repository(args.repository)
        print(f"[1/3] 저장소 분석: {repo}")
        data = collect(repo)
        output = Path(args.output)
        if not output.is_absolute():
            output = repo / output
        output.write_text(make_html(data), encoding="utf-8")
        print(f"[2/3] 보고서 생성: {output}")
        if not args.no_open:
            webbrowser.open(output.resolve().as_uri())
            print("[3/3] 기본 브라우저에서 보고서를 열었습니다.")
        else:
            print("[3/3] 브라우저 자동 실행을 생략했습니다.")
        print(f"완료: 커밋 {data['total']}회, 활동일 {data['active_days']}일, 관찰 기간 {data['period']}일")
        return 0
    except RepositoryNotFoundError as exc:
        checked_path = str(Path(args.repository).expanduser().resolve()) if args.repository else str(Path(__file__).resolve().parent)
        guide = Path(__file__).resolve().parent / "git-audit-guide.html"
        guide.write_text(make_repository_guide(checked_path), encoding="utf-8")
        print(f"Git 저장소를 찾지 못해 안내 페이지를 생성했습니다: {guide}", file=sys.stderr)
        if not args.no_open:
            webbrowser.open(guide.as_uri())
    except FileNotFoundError:
        print("오류: Git을 찾을 수 없습니다. Git 설치 여부와 PATH 설정을 확인하세요.", file=sys.stderr)
    except Exception as exc:
        print(f"오류: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
