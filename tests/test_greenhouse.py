"""greenhouse source normalize() — URL should deep-link to the renewed
careers.daangn.com job page, not the old about.daangn.com?gh_jid link
(which no longer deep-links on the SPA)."""
from intern_hunter.sources import greenhouse


def _raw(job_id=5458903003):
    return {
        "id": job_id,
        "title": "Software Engineer, Data - 데이터 가치화",
        "absolute_url": f"https://about.daangn.com?gh_jid={job_id}",
        "content": "<p>Kafka, Flink 데이터 파이프라인</p>",
        "updated_at": "2026-07-03T08:43:41-04:00",
    }


def test_daangn_site_has_careers_url_template():
    """SITES 의 daangn 엔트리는 careers.daangn.com 딥링크 템플릿을 포함해야."""
    slug, company, tmpl = greenhouse.SITES[0]
    assert slug == "daangn"
    assert "careers.daangn.com/jobs/role/" in tmpl


def test_daangn_url_points_to_careers_deeplink():
    slug, company, tmpl = greenhouse.SITES[0]
    meta = {"slug": slug, "company": company, "job_url_template": tmpl}
    job = greenhouse.normalize(_raw(), meta)
    assert job["url"] == "https://careers.daangn.com/jobs/role/5458903003/"
    assert "about.daangn.com" not in job["url"]


def test_normalize_falls_back_to_absolute_url_without_template():
    meta = {"slug": "acme", "company": "Acme"}  # 템플릿 없으면 absolute_url 사용
    job = greenhouse.normalize(_raw(999), meta)
    assert job["url"] == "https://about.daangn.com?gh_jid=999"
