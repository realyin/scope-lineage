"""The columns of a recorded grain: an identifier may be the table's own or another object's."""

import pytest

from scope_lineage.render.catalog_joins import grain_columns


def _rep(*bindings, identifiers=("id:customer_no",), extra=("quota_group",)):
    return {
        "table": "demo_dwd.customer_quota_df",
        "grain": {"identifiers": list(identifiers), "extra": list(extra)},
        "bindings": [{"column": column, "to": to, "ref": ref} for column, to, ref in bindings],
    }


def test_a_grain_on_another_objects_identifier_is_known():
    rep = _rep(("customer_no", "foreign_identifier", "id:customer_no"))

    assert grain_columns(rep) == ["customer_no", "quota_group"]


def test_the_tables_own_identifier_comes_before_a_reference_to_it():
    rep = _rep(
        ("referrer_no", "foreign_identifier", "id:customer_no"),
        ("customer_no", "identifier", "id:customer_no"),
    )

    assert grain_columns(rep) == ["customer_no", "quota_group"]


@pytest.mark.parametrize("bindings", [
    (("payer_no", "foreign_identifier", "id:customer_no"),
     ("borrower_no", "foreign_identifier", "id:customer_no")),
    (("order_no", "foreign_identifier", "id:order_no"),),
    (("customer_no", "attribute", "id:customer_no"),),
], ids=["two references", "no column", "not an identifier"])
def test_a_grain_whose_column_cannot_be_told_stays_unknown(bindings):
    assert grain_columns(_rep(*bindings)) is None
