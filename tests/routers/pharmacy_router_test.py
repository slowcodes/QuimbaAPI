from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException, status

from dtos.pharmacy.drug import DrugDTO
from dtos.product import ProductDTO
from repos.pharmacy.drug_repository import DrugRepository
from repos.pharmacy.pharmacy_repository import PharmacyRepository
from routers.pharmacy.drug_router import create_drug, update_drug
from routers.pharmacy.pharmacy_router import (
    get_pharmacy_inventory,
    resolve_drug_form_package,
)


def test_create_drug_requires_branch_id():
    repo = MagicMock(spec=DrugRepository, unsafe=True)
    drug = DrugDTO(product=ProductDTO(product_name="Product"))

    with pytest.raises(HTTPException) as exc_info:
        create_drug(
            drug=drug,
            repo=repo,
            current_user=SimpleNamespace(id=10),
        )

    assert exc_info.value.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    repo.create.assert_not_called()
    repo.assert_user_has_branch.assert_not_called()


def test_create_drug_checks_branch_access():
    repo = MagicMock(spec=DrugRepository, unsafe=True)
    drug = DrugDTO(
        product=ProductDTO(product_name="Product", branch_id=3)
    )

    create_drug(
        drug=drug,
        repo=repo,
        current_user=SimpleNamespace(id=10),
    )

    repo.assert_user_has_branch.assert_called_once_with(10, 3)
    repo.create.assert_called_once_with(drug)


def test_update_drug_checks_access_to_existing_and_new_branches():
    repo = MagicMock(spec=DrugRepository, unsafe=True)
    drug = DrugDTO(
        product=ProductDTO(product_name="Product", branch_id=3)
    )

    update_drug(
        drug_id=12,
        drug=drug,
        repo=repo,
        current_user=SimpleNamespace(id=10),
    )

    repo.assert_user_can_access_drug.assert_called_once_with(10, 12)
    repo.assert_user_has_branch.assert_called_once_with(10, 3)
    repo.update.assert_called_once_with(12, drug)


def test_pharmacy_inventory_passes_pharmacy_and_user_scope():
    repo = MagicMock(spec=PharmacyRepository)

    get_pharmacy_inventory(
        pharmacy_id=4,
        skip=5,
        limit=20,
        repo=repo,
        current_user=SimpleNamespace(id=10),
    )

    repo.pharmacy_inventory.assert_called_once_with(
        pharmacy_id=4,
        user_id=10,
        skip=5,
        limit=20,
    )


def test_package_resolution_passes_authenticated_user_and_commits():
    repo = MagicMock(spec=PharmacyRepository)
    repo.db = MagicMock()
    package_link = SimpleNamespace(id=7, form_id=2, product_package_id=5)
    repo.resolve_drug_form_package.return_value = package_link

    result = resolve_drug_form_package(
        package_id=5,
        product_id=3,
        repo=repo,
        current_user=SimpleNamespace(id=10),
    )

    repo.resolve_drug_form_package.assert_called_once_with(
        5,
        user_id=10,
        product_id=3,
    )
    repo.db.commit.assert_called_once()
    assert result == {"id": 7, "form_id": 2, "product_package_id": 5}
