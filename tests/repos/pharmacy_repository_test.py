from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from repos.pharmacy.pharmacy_repository import PharmacyRepository


def test_pharmacy_inventory_serializes_package_without_orm_state():
    db = MagicMock()
    query = db.query.return_value
    query.options.return_value.filter.return_value.all.return_value = [
        SimpleNamespace(
            quantity=4,
            pharmacy_drug_form_package=SimpleNamespace(
                id=8,
                form_id=3,
                product_package_id=17,
                pharmacy_drug_form=SimpleNamespace(drug_form="Tablet"),
                product_package=SimpleNamespace(id=17),
                _sa_instance_state=object(),
            ),
        )
    ]
    repo = PharmacyRepository(db)
    repo.get_accessible_pharmacy = MagicMock(
        return_value=SimpleNamespace(id=2, branch_id=5)
    )
    drug = SimpleNamespace(
        drug_info=SimpleNamespace(id=6),
        model_dump=lambda: {"drug_info": {"id": 6}},
    )

    with patch(
        "repos.pharmacy.pharmacy_repository.DrugRepository"
    ) as drug_repository:
        drug_repository.return_value.get_all.return_value = [drug]
        result = repo.pharmacy_inventory(pharmacy_id=2, user_id=10)

    package = result[0]["stock"][0]["package"]
    assert package == {
        "id": 8,
        "form_id": 3,
        "product_package_id": 17,
        "product_package": query.options.return_value.filter.return_value.all.return_value[
            0
        ].pharmacy_drug_form_package.product_package,
    }
    assert "_sa_instance_state" not in package
