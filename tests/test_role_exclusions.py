from src.filters.eligibility import evaluate


def _criteria():
    return {"candidate": {"salary_floor_rub": 180000, "allow_salary_unspecified": True,
            "allowed_formats": ["remote", "hybrid"], "minimum_experience_years": 3,
            "maximum_experience_years": 6, "require_confirmed_active": False}}


def test_sales_manager_is_forbidden_even_when_ai_is_mentioned():
    vacancy = {"title": "Руководитель отдела продаж в AI-компанию",
               "description": "Продажи, план, воронка, выполнение KPI. Remote.",
               "active_status": "active"}
    eligible, reasons, _ = evaluate(vacancy, _criteria(), check_format=False)
    assert not eligible
    assert "sales_role_forbidden" in reasons


def test_customer_manager_without_analytics_is_forbidden():
    vacancy = {"title": "Менеджер по работе с клиентами",
               "description": "Ведение клиентской базы и сопровождение сделок. Remote.",
               "active_status": "active"}
    eligible, reasons, _ = evaluate(vacancy, _criteria(), check_format=False)
    assert not eligible
    assert "customer_manager_without_analytics" in reasons


def test_customer_role_with_real_analytics_duties_is_not_blocked_by_role_rule():
    vacancy = {"title": "Менеджер по работе с клиентами",
               "description": "Аналитика клиентского портфеля, SQL, BI-отчетность. Remote.",
               "active_status": "active"}
    _, reasons, _ = evaluate(vacancy, _criteria(), check_format=False)
    assert "customer_manager_without_analytics" not in reasons


def test_role_score_downgrades_generic_sales_and_marketing_titles():
    from src.scoring.score import _role_score
    assert _role_score("Коммерческий директор в AI-компанию", "рост выручки и продажи") == 35.0
    assert _role_score("Head of Traffic / EdTech AI", "маркетинг и трафик") == 20.0


def test_role_score_prioritizes_analytics_and_ai_project_roles():
    from src.scoring.score import _role_score
    assert _role_score("Лид продуктовой аналитики", "аналитика метрик") == 90.0
    assert _role_score("Project Manager AI-продукта", "управление AI/ML проектом и RAG") == 86.0
