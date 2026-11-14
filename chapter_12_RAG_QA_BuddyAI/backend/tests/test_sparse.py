"""Lexical arm: the tokenizer is what makes exact identifiers findable."""

from __future__ import annotations

from app.sparse import BM25, tokenize


def test_tokenizer_keeps_underscored_identifiers_whole():
    tokens = tokenize("Login failed in TestVWOLogin_03_Prop_Improved_POM")
    assert "testvwologin_03_prop_improved_pom" in tokens


def test_tokenizer_keeps_dotted_and_hyphenated_identifiers():
    tokens = tokenize("Build vwo-selenium-regression for app.vwo.com and QAB-102")
    assert "vwo-selenium-regression" in tokens
    assert "app.vwo.com" in tokens
    assert "qab-102" in tokens


def test_tokenizer_emits_camel_case_parts():
    tokens = tokenize("DashBoardPage")
    assert "dashboardpage" in tokens
    assert {"dash", "board", "page"} <= set(tokens)


def test_tokenizer_drops_stopwords():
    assert "the" not in tokenize("the login page")


def test_bm25_ranks_the_exact_identifier_first():
    corpus = [
        "Test Case TC-LOGIN-001 Login with valid credentials on the dashboard",
        "Test Case TC-CHK-002 Cart persists after a page refresh in checkout",
        "Test Case TC-HEAT-001 Heatmap renders for a running A/B test",
    ]
    index = BM25()
    index.index([f"id-{position}" for position in range(len(corpus))], corpus)
    assert index.size == 3
    ranked = index.search("TC-CHK-002", 3)
    assert ranked and ranked[0][0] == "id-1"


def test_bm25_is_empty_safe():
    index = BM25()
    assert index.search("anything", 5) == []
    assert index.size == 0
