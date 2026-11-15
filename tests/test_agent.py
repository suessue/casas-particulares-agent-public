from decimal import Decimal

from src.agent import Agent, AgentSession
from src.llm.base import ChatTurn, ToolCall, WebSearchOutcome
from src.llm.fake_provider import FakeProvider

from .helpers import OFFICIAL


def provider_with(chat_script, facts=None):
    return FakeProvider(
        search=WebSearchOutcome(True, "informe: mínimo $ 4.400 por hora", [OFFICIAL]),
        extraction={"facts": facts or []},
        chat_script=chat_script,
    )


def test_ca14_refuses_to_generate_receipt_without_calling_llm():
    p = provider_with([])
    reply = Agent(p, AgentSession()).handle("Generá el recibo por mí")
    assert "No puedo entrar a ARCA" in reply.text
    assert p.chat_calls == []


def test_economic_data_requires_consent():
    p = provider_with([])
    reply = Agent(p, AgentSession()).handle("80 horas a $ 5.000")
    assert "consentimiento" in reply.text and p.chat_calls == []


def test_personal_data_redacted_before_llm():
    p = provider_with([ChatTurn("ok")])
    s = AgentSession(economic_consent=True)
    reply = Agent(p, s).handle("Mi CUIL es 27-12345678-4, ¿qué hago?")
    assert "12345678" not in p.chat_calls[0][0]["content"]
    assert any("Oculté" in w for w in reply.warnings)


def test_ca05_missing_data_returns_question_signal():
    p = provider_with([
        ChatTurn("", [ToolCall("c1", "calculate_payroll", {"context": {"period": "2026-10"},
                                                            "inputs": {"actual_monthly_hours": 80}})]),
        ChatTurn("Necesito la categoría, si es con o sin retiro y las horas semanales."),
    ])
    s = AgentSession(economic_consent=True)
    reply = Agent(p, s).handle("Liquidá octubre con 80 horas")
    result = reply.tool_log[0]["result"]
    assert result["status"] == "missing_data" and "task_category" in result["missing"]
    assert p.search_prompts == []  # no se busca ni calcula sin datos mínimos


def test_calculation_forces_research_and_invalidates_approval():
    facts = [{"concept": "min_hourly_rate", "value": "4400", "unit": "ARS/h", "effective_from": "2026-11",
              "effective_to": "2026-11", "source_title": "x", "source_url": OFFICIAL}]
    args = {"context": {"period": "2026-11", "task_category": "tareas generales", "with_retirement": True,
                        "payment_mode": "hourly", "weekly_hours": 20, "jurisdiction": "CABA"},
            "inputs": {"hourly_rate": "5000", "planned_monthly_hours": 80, "travel_amount": 12000}}
    p = provider_with([ChatTurn("", [ToolCall("c1", "estimate_monthly_cost", args)]),
                       ChatTurn("La base orientativa es $ 400.000,00 y los viáticos van aparte.")], facts)
    s = AgentSession(economic_consent=True, approved_summary="aprobado antes")
    reply = Agent(p, s).handle("¿Cuánto me cuesta noviembre? 80 h a $ 5.000 y $ 12.000 de viáticos")
    assert len(p.search_prompts) == 1  # búsqueda real obligatoria antes de calcular
    assert s.last_result.gross_remuneration == Decimal("400000.00")
    assert s.approved_summary is None
    assert reply.warnings == []  # importe proviene de la herramienta


def test_numeric_guard_flags_invented_amounts():
    w = Agent.numeric_guard("El mínimo es $ 4.987,33 por hora", ['{"amount": "4400.00"}'])
    assert w and "4.987,33" in w[0]
    assert Agent.numeric_guard("Total $ 400.000,00", ['{"amount": "400000.00"}']) == []


def test_unknown_tool_rejected():
    out = Agent(provider_with([]), AgentSession()).execute_tool("run_shell", {})
    assert "no permitida" in out["error"]


def test_compare_uses_backend_amount_not_llm():
    s = AgentSession(economic_consent=True)
    a = Agent(provider_with([]), s)
    a.execute_tool("calculate_payroll", {"context": {"period": "2026-11", "task_category": "tareas generales", "with_retirement": True,
                                                     "payment_mode": "hourly", "weekly_hours": 20, "jurisdiction": "CABA"},
                                         "inputs": {"hourly_rate": 1000, "actual_monthly_hours": 10, "include_sac": True,
                                                    "sac_best_semester_salary": 600000, "sac_days_worked_in_semester": 180}})
    out = a.execute_tool("compare_arca_suggestion", {"concept": "SAC", "arca_amount": "300.000"})
    assert out["status"] == "match"


CASE = {"period": "2026-11", "task_category": "Personal para tareas generales", "with_retirement": True,
        "payment_mode": "hourly", "weekly_hours": 20, "jurisdiction": "Ciudad Autónoma de Buenos Aires"}


def test_invalid_tool_arguments_do_not_touch_the_session():
    s = AgentSession(economic_consent=True, case={"period": "2026-11"}, inputs={"travel_amount": Decimal("100")})
    a = Agent(provider_with([]), s)
    out = a.execute_tool("calculate_payroll", {"context": {**CASE, "period": "noviembre 2026"},
                                               "inputs": {"hourly_rate": "cinco mil", "travel_amount": -5}})
    assert out["status"] == "invalid_data"
    assert s.case == {"period": "2026-11"} and s.inputs == {"travel_amount": Decimal("100")}


def test_null_from_model_never_erases_what_the_person_loaded():
    s = AgentSession(economic_consent=True, inputs={"travel_amount": Decimal("12000")})
    a = Agent(provider_with([]), s)
    a.execute_tool("calculate_payroll", {"context": CASE, "inputs": {"hourly_rate": 5000, "actual_monthly_hours": 80,
                                                                     "travel_amount": None}})
    assert s.inputs["travel_amount"] == Decimal("12000")
    assert s.last_result.other_disbursements == Decimal("12000.00")


def test_category_and_jurisdiction_are_canonical_or_rejected():
    s = AgentSession(economic_consent=True)
    a = Agent(provider_with([]), s)
    a.execute_tool("research_rules", {**CASE, "task_category": "niñera", "jurisdiction": "CABA"})
    assert s.case["task_category"] == "Asistencia y cuidado de personas"
    assert s.case["jurisdiction"] == "Ciudad Autónoma de Buenos Aires"
    out = a.execute_tool("research_rules", {"task_category": "jardinero de piletas"})
    assert out["status"] == "invalid_data" and "Opciones" in out["errors"][0]
    assert s.case["task_category"] == "Asistencia y cuidado de personas"


def test_malformed_tool_call_is_reported_and_history_stays_usable():
    for bad in ({"context": "2026-11"}, {"inputs": [1, 2]}):
        out = Agent(provider_with([]), AgentSession(economic_consent=True)).execute_tool("calculate_payroll", bad)
        assert out["status"] == "invalid_data"
    p = provider_with([ChatTurn("", [ToolCall("c1", "calculate_payroll", {"context": "x"})]), ChatTurn("Me faltan datos.")])
    s = AgentSession(economic_consent=True)
    Agent(p, s).handle("liquidá")
    assert [m["role"] for m in s.history] == ["user", "assistant", "tool", "assistant"]  # toda llamada tiene su resultado


def test_failed_turn_rolls_history_back():
    from src.llm.base import LLMError

    def boom(_messages):
        raise LLMError("sin red")

    s = AgentSession(history=[{"role": "user", "content": "hola"}, {"role": "assistant", "content": "hola"}])
    try:
        Agent(FakeProvider(chat_script=boom), s).handle("¿qué es el SAC?")
    except LLMError:
        pass
    assert len(s.history) == 2


def test_without_consent_form_amounts_are_not_sent_and_tools_do_not_calculate():
    seen = {}

    class Spy(FakeProvider):
        def chat(self, system, messages, tools):
            seen["system"] = system
            return super().chat(system, messages, tools)

    s = AgentSession(case=dict(CASE), inputs={"monthly_salary": Decimal("777777"), "absence_notes": "faltó 2 días"})
    p = Spy(chat_script=[ChatTurn("", [ToolCall("c1", "calculate_payroll", {})]), ChatTurn("Marcá la casilla.")])
    reply = Agent(p, s).handle("hola, liquidá el mes")
    assert "777777" not in seen["system"] and "faltó" not in seen["system"]
    assert reply.tool_log[0]["result"]["status"] == "consent_required" and s.last_result is None
    s.economic_consent = True
    p._chat = [ChatTurn("ok")]
    Agent(p, s).handle("hola")
    assert "777777" in seen["system"]


def test_a_year_is_not_economic_data():
    p = provider_with([ChatTurn("ok")])
    Agent(p, AgentSession()).handle("Liquidá noviembre de 2026")
    assert len(p.chat_calls) == 1  # no lo frena el pedido de consentimiento


def test_numeric_guard_accepts_earlier_tool_amounts_and_rejects_years_as_amounts():
    facts = [{"concept": "min_hourly_rate", "value": "4400", "unit": "ARS/h", "effective_from": "2026-11",
              "effective_to": "2026-11", "source_title": "x", "source_url": OFFICIAL}]
    p = provider_with([ChatTurn("", [ToolCall("c1", "calculate_payroll", {"context": CASE, "inputs": {
        "hourly_rate": 5000, "actual_monthly_hours": 80}})]), ChatTurn("El básico es $ 400.000,00."),
        ChatTurn("Como te dije, el básico es $ 400.000,00.")], facts)
    a = Agent(p, AgentSession(economic_consent=True))
    a.handle("Liquidá noviembre de 2026")
    assert a.handle("¿Cuánto era el básico?").warnings == []
    assert Agent.numeric_guard("Te sale $ 2.026", ['{"period": "2026-11", "checked_at": "2026-11-10T10:00"}', "noviembre de 2026"])


def test_history_window_starts_on_a_user_message():
    from src.agent import MAX_HISTORY_MESSAGES

    s = AgentSession()
    for i in range(MAX_HISTORY_MESSAGES):
        s.history += [{"role": "user", "content": f"u{i}"}, {"role": "assistant", "content": f"a{i}"}]
    p = provider_with([ChatTurn("ok")])
    Agent(p, s).handle("última")
    sent = p.chat_calls[0]
    assert len(sent) <= MAX_HISTORY_MESSAGES and sent[0]["role"] == "user" and sent[-1]["content"] == "última"
