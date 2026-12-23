import pytest

from carat_algorithms.core import CheckStatus, ProductCard, get_checks
from carat_algorithms.text.hidden_characters import HiddenCharactersCheck

TAGGED_HELLO = "".join(chr(0xE0000 + ord(char)) for char in "hello")


def test_registered() -> None:
    assert "hidden_characters" in [check.check_id for check in get_checks()]


def test_no_text() -> None:
    result = HiddenCharactersCheck().run(ProductCard())

    assert result.status == CheckStatus.NOT_CHECKED
    assert result.reason_code == "HIDDEN_CHARACTERS_NO_TEXT"


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("Chanel Coco Mademoiselle парфюмерная вода 50 мл", id="latin_and_cyrillic_words"),
        pytest.param("L'Eau d'Issey Pour Homme Eau de Toilette 125 мл", id="apostrophes"),
        pytest.param("Dior Sauvage 100\u00a0мл", id="non_breaking_space"),
        pytest.param("Love \u2764\ufe0f духи", id="emoji_with_variation_selector"),
        pytest.param("Набор \U0001f468\u200d\U0001f469\u200d\U0001f467", id="emoji_joined_sequence"),
        pytest.param("Духи Kenzo 100 мл\tEDT", id="tab"),
        pytest.param("", id="empty"),
    ],
)
def test_clean_name(name: str) -> None:
    result = HiddenCharactersCheck().run(ProductCard(full_name=name))

    assert result.status == CheckStatus.PASS
    assert result.reason_code == "HIDDEN_CHARACTERS_OK"


@pytest.mark.parametrize(
    ("name", "reason_code"),
    [
        pytest.param("Chanel\u200b No 5", "HIDDEN_CHARACTERS_INVISIBLE", id="zero_width_space"),
        pytest.param("Пар\u00adфюм Dior", "HIDDEN_CHARACTERS_INVISIBLE", id="soft_hyphen"),
        pytest.param("Dior \u202eSauvage", "HIDDEN_CHARACTERS_INVISIBLE", id="bidi_override"),
        pytest.param("Dior\u200e Sauvage", "HIDDEN_CHARACTERS_INVISIBLE", id="left_to_right_mark"),
        pytest.param("Dior\u200f Sauvage", "HIDDEN_CHARACTERS_INVISIBLE", id="right_to_left_mark"),
        pytest.param("Dior\u061c Sauvage", "HIDDEN_CHARACTERS_INVISIBLE", id="arabic_letter_mark"),
        pytest.param("\ufeffDior Sauvage", "HIDDEN_CHARACTERS_INVISIBLE", id="byte_order_mark"),
        pytest.param("Dior\x07 Sauvage", "HIDDEN_CHARACTERS_INVISIBLE", id="control_character"),
        pytest.param(f"Dior{TAGGED_HELLO} Sauvage", "HIDDEN_CHARACTERS_PAYLOAD", id="tag_characters"),
        pytest.param("Dior\ufe01\ufe02\ufe03 Sauvage", "HIDDEN_CHARACTERS_PAYLOAD", id="variation_selector_run"),
        pytest.param("Dior\u200b\u200c\u200b\u200c Sauvage", "HIDDEN_CHARACTERS_PAYLOAD", id="zero_width_run"),
        pytest.param("Ch\u0430nel Chance 50 мл", "HIDDEN_CHARACTERS_HOMOGLYPH", id="cyrillic_a_in_latin_word"),
        pytest.param("Дyхи Chanel", "HIDDEN_CHARACTERS_HOMOGLYPH", id="latin_y_in_cyrillic_word"),
        pytest.param("Di\u03bfr Sauvage", "HIDDEN_CHARACTERS_HOMOGLYPH", id="greek_omicron_in_latin_word"),
    ],
)
def test_hidden_characters_warning(name: str, reason_code: str) -> None:
    result = HiddenCharactersCheck().run(ProductCard(full_name=name))

    assert result.status == CheckStatus.WARNING
    assert result.reason_code == reason_code
    assert result.field_refs == ("fullName",)


def test_mixed_script_without_lookalikes_needs_review() -> None:
    result = HiddenCharactersCheck().run(ProductCard(full_name="EDPдухи 50 мл"))

    assert result.status == CheckStatus.REVIEW
    assert result.reason_code == "HIDDEN_CHARACTERS_MIXED_SCRIPT"
    assert '"EDPдухи"' in result.explanation


def test_homoglyph_explanation_names_the_letters() -> None:
    result = HiddenCharactersCheck().run(ProductCard(full_name="Ch\u0430nel Chance"))

    assert result.explanation == (
        'В наименовании слово "Ch\u0430nel" написано латиницей, но содержит буквы кириллицы: "\u0430"'
    )


def test_payload_is_decoded() -> None:
    result = HiddenCharactersCheck().run(ProductCard(full_name=f"Dior{TAGGED_HELLO}"))

    assert result.explanation == 'В наименовании скрытая вставка из невидимых символов (5 шт.): "hello"'


def test_brand_is_checked() -> None:
    result = HiddenCharactersCheck().run(ProductCard(full_name="Dior Sauvage 100 мл", brand="Di\u043er"))

    assert result.status == CheckStatus.WARNING
    assert result.reason_code == "HIDDEN_CHARACTERS_HOMOGLYPH"
    assert result.field_refs == ("brand",)
    assert result.explanation.startswith("В бренде")


def test_most_severe_finding_wins() -> None:
    result = HiddenCharactersCheck().run(ProductCard(full_name=f"EDPдухи Ch\u0430nel\u200b{TAGGED_HELLO}"))

    assert result.status == CheckStatus.WARNING
    assert result.reason_code == "HIDDEN_CHARACTERS_PAYLOAD"
    assert result.explanation.endswith("(всего находок: 4)")
