import pytest

from carat_algorithms.core import CheckStatus, ProductCard, get_checks
from carat_algorithms.text.ai_leakage import AiLeakageCheck


def test_registered() -> None:
    assert "ai_leakage" in [check.check_id for check in get_checks()]


def test_no_text() -> None:
    result = AiLeakageCheck().run(ProductCard())

    assert result.status == CheckStatus.NOT_CHECKED
    assert result.reason_code == "AI_LEAKAGE_NO_TEXT"


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("Chanel Coco Mademoiselle парфюмерная вода 50 мл", id="plain_name"),
        pytest.param("Lacoste L.12.12 Rose Eau De Parfum духи 15мл", id="dotted_model_name"),
        pytest.param("Montale Intense Cafe [Limited Edition] 100 мл", id="edition_in_brackets"),
        pytest.param("Tom Ford Lost Cherry 50 мл (новая формула)", id="note_in_parentheses"),
        pytest.param("Chanel N°5 Eau de Parfum 100ml", id="number_sign"),
        pytest.param("Dior Homme Intense 100 мл \u2122 \u00ae", id="trademark_signs"),
        pytest.param("Montale Starry Night \u2606 100 мл", id="white_star_is_not_emoji"),
        pytest.param("Конечно Love парфюм 50 мл", id="opener_word_without_punctuation"),
        pytest.param("Kenzo Flower by Kenzo EDP 50 мл - новинка", id="dash_inside"),
        pytest.param("", id="empty"),
    ],
)
def test_clean_name(name: str) -> None:
    result = AiLeakageCheck().run(ProductCard(full_name=name))

    assert result.status == CheckStatus.PASS
    assert result.reason_code == "AI_LEAKAGE_OK"


@pytest.mark.parametrize(
    ("name", "reason_code"),
    [
        pytest.param("Как языковая модель, я не могу оценить аромат", "AI_LEAKAGE_ASSISTANT_PHRASE", id="ru_identity"),
        pytest.param("Я не могу помочь с этим запросом", "AI_LEAKAGE_ASSISTANT_PHRASE", id="ru_refusal"),
        pytest.param(
            "На момент моего последнего обновления духи Dior", "AI_LEAKAGE_ASSISTANT_PHRASE", id="ru_knowledge_cutoff"
        ),
        pytest.param("As an AI language model, I cannot help", "AI_LEAKAGE_ASSISTANT_PHRASE", id="en_identity"),
        pytest.param("Dior Sauvage, as of my last update", "AI_LEAKAGE_ASSISTANT_PHRASE", id="en_knowledge_cutoff"),
        pytest.param("как языковая\u200b модель", "AI_LEAKAGE_ASSISTANT_PHRASE", id="phrase_split_by_invisible"),
        pytest.param("Конечно! Вот наименование: Chanel Chance 50 мл", "AI_LEAKAGE_SCAFFOLD", id="ru_opener"),
        pytest.param("Вот несколько вариантов названия: Chanel Chance", "AI_LEAKAGE_SCAFFOLD", id="ru_options"),
        pytest.param("Chanel Chance 50 мл. Надеюсь, это поможет!", "AI_LEAKAGE_SCAFFOLD", id="ru_closer"),
        pytest.param(
            "Lattafa Khamrah 100мл, если хотите, могу предложить другие варианты", "AI_LEAKAGE_SCAFFOLD", id="ru_offer"
        ),
        pytest.param("Sure! Here is the improved name: Dior Sauvage", "AI_LEAKAGE_SCAFFOLD", id="en_opener"),
        pytest.param("Духи [Название бренда] 50 мл", "AI_LEAKAGE_PLACEHOLDER", id="ru_bracket_placeholder"),
        pytest.param("Духи <укажите объём> Dior", "AI_LEAKAGE_PLACEHOLDER", id="ru_angle_placeholder"),
        pytest.param("Eau de Parfum [Brand Name] 100 ml", "AI_LEAKAGE_PLACEHOLDER", id="en_bracket_placeholder"),
        pytest.param("Туалетная вода {brand} 50 мл", "AI_LEAKAGE_PLACEHOLDER", id="template_variable"),
        pytest.param("Chanel Chance XX мл", "AI_LEAKAGE_PLACEHOLDER", id="volume_placeholder"),
        pytest.param("Lorem ipsum 50 мл", "AI_LEAKAGE_PLACEHOLDER", id="lorem_ipsum"),
    ],
)
def test_leakage_warning(name: str, reason_code: str) -> None:
    result = AiLeakageCheck().run(ProductCard(full_name=name))

    assert result.status == CheckStatus.WARNING
    assert result.reason_code == reason_code
    assert result.field_refs == ("fullName",)


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("**Chanel Chance** 50 мл", id="bold"),
        pytest.param("# Chanel Chance", id="heading"),
        pytest.param("- Chanel Chance 50 мл", id="list_marker"),
        pytest.param("Chanel Chance 50 мл \u2728", id="emoji"),
    ],
)
def test_formatting_needs_review(name: str) -> None:
    result = AiLeakageCheck().run(ProductCard(full_name=name))

    assert result.status == CheckStatus.REVIEW
    assert result.reason_code == "AI_LEAKAGE_FORMATTING"


def test_explanation_quotes_the_fragment() -> None:
    result = AiLeakageCheck().run(ProductCard(full_name="Духи [Название бренда] 50 мл"))

    assert result.explanation == 'В наименовании незаполненный шаблон: "[название бренда]"'


def test_brand_is_checked() -> None:
    result = AiLeakageCheck().run(ProductCard(full_name="Chanel Chance 50 мл", brand="[Your Brand]"))

    assert result.status == CheckStatus.WARNING
    assert result.field_refs == ("brand",)
    assert result.explanation.startswith("В бренде")


def test_most_severe_finding_wins() -> None:
    result = AiLeakageCheck().run(ProductCard(full_name="**Как языковая модель** [Brand Name] \u2728"))

    assert result.status == CheckStatus.WARNING
    assert result.reason_code == "AI_LEAKAGE_ASSISTANT_PHRASE"
    assert result.explanation.endswith("(всего находок: 3)")
