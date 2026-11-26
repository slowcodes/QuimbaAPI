import os
from unittest.mock import MagicMock
from types import SimpleNamespace

os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/testdb")

from models.product import Product
from repos.pharmacy.drug_repository import DrugRepository
from dtos.pharmacy.drug import PharmDrugPackageDTO


def test_get_all_drugs_filters_by_product_branch_id():
    mock_session = MagicMock()
    query = MagicMock()
    query.join.return_value = query
    query.filter.return_value = query
    query.count.return_value = 0
    query.offset.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    repo = DrugRepository(mock_session)
    result = repo.get_all(branch_id=2)

    assert any(
        clause.compare(Product.branch_id == 2)
        for call in query.filter.call_args_list
        for clause in call.args
    )
    assert result == []


def test_form_package_dto_accepts_product_package_reference():
    package = PharmDrugPackageDTO(
        form_id=4,
        product_package_id=12,
        parent_package_id=0,
    )

    assert package.product_package_id == 12
    assert package.parent_package_id == 0


def test_form_package_dto_reads_barcodes_from_orm_objects():
    package = PharmDrugPackageDTO.model_validate(
        SimpleNamespace(product_barcode=[SimpleNamespace(barcode="123")])
    )

    assert package.product_barcode == ["123"]


def test_get_drug_forms_reads_package_fields_from_product_package():
    mock_session = MagicMock()
    form = SimpleNamespace(id=3, drug_id=9, drug_form="Tablet")
    product_package = SimpleNamespace(
        id=12,
        product_id=2,
        package_container="Box",
        sales_price_code_id=7,
    )
    link = SimpleNamespace(id=20, form_id=3, product_package=product_package)
    mock_session.query.return_value.filter.return_value.all.side_effect = [[form], [link]]

    repo = DrugRepository(mock_session)
    repo.sales_repository.get_sales_code = MagicMock(return_value=None)
    repo.product_repository.get_product_barcode_by_package_id = MagicMock(return_value=["123"])
    result = repo.get_drug_forms(9)

    assert result[0].form_packages[0].product_package_id == 12
    assert result[0].form_packages[0].package_container == "Box"
    assert result[0].form_packages[0].product_barcode == ["123"]
