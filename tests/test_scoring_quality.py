from src.scoring.score import (
    _domain_score,
    _extract_requirements_section,
    _hard_skills_score,
    _role_score,
)


def test_domain_score_does_not_confuse_transferable_skills_with_industry():
    assert _domain_score("marketplace e-commerce seller operations") == 40.0
    assert _domain_score("LTE 5G telecom network") == 25.0
    assert _domain_score("HR analyst people analytics") == 30.0
    assert _domain_score("beauty cosmetics product manager") == 35.0
    assert _domain_score("B2B SaaS enterprise software") == 75.0
    assert _domain_score("AI product analytics") == 65.0


def test_role_score_downgrades_unrelated_specialist_roles():
    assert _role_score("Ведущий HR-аналитик", "SQL и Power BI") == 30.0
    assert _role_score("Аналитик LTE/5G", "SQL и отчётность") == 25.0
    assert _role_score("Категорийный менеджер-аналитик маркетплейсов", "аналитика") == 45.0
    assert _role_score("CRM-менеджер", "CRM") == 45.0
    assert _role_score("Менеджер продукта (beauty)", "product analytics and metrics") == 65.0


def test_requirements_extraction_and_skill_gap_penalties():
    description = "Обязанности: запуск проектов. Требования: SQL, Python, Spark, Airflow, ClickHouse, UML, Kafka. Условия: удалённо."
    section = _extract_requirements_section(description)
    assert "sql" in section
    score, matched, gaps, required = _hard_skills_score(section)
    assert "sql" in matched
    assert "python_automation" in matched
    assert "big_data" in gaps
    assert "airflow" in gaps
    assert "clickhouse" in gaps
    assert "uml_erd" in gaps
    assert "infrastructure" in gaps
    assert score < 50.0


def test_sales_management_is_not_mistaken_for_candidate_skill():
    section = _extract_requirements_section(
        "Требования: опыт управления продажами, CRM и коммерческими командами. Условия: удалённо."
    )
    score, matched, gaps, required = _hard_skills_score(section)
    assert "crm_customer" in matched
    assert "sales_management" in gaps
    assert score < 100.0


def test_missing_requirements_section_uses_neutral_baseline():
    assert _hard_skills_score("Описание компании и задач без требований")[0] == 55.0
