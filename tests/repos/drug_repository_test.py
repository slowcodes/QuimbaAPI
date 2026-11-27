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


def test_update_updates_drug_and_product_fields():
    mock_session = MagicMock()
    drug = SimpleNamespace(product_id=4, active_ingredients="old")
    product = SimpleNamespace(branch_id=2, product_name="Old name")
    drug_query = MagicMock()
    drug_query.filter.return_value.first.return_value = drug
    product_query = MagicMock()
    product_query.filter.return_value.first.return_value = product
    mock_session.query.side_effect = [drug_query, product_query]

    drug_info = MagicMock()
    drug_info.model_dump.return_value = {"active_ingredients": "updated"}
    product_data = MagicMock()
    product_data.model_dump.return_value = {
        "branch_id": 8,
        "product_name": "Updated name",
    }
    drug_data = SimpleNamespace(
        drug_info=drug_info,
        product=product_data,
        model_dump=MagicMock(return_value={}),
    )

    repo = DrugRepository(mock_session)
    repo.get = MagicMock(return_value=drug)
    result = repo.update(12, drug_data)

    assert drug.active_ingredients == "updated"
    assert product.branch_id == 8
    assert product.product_name == "Updated name"
    mock_session.commit.assert_called_once()
    assert result is drug


def test_get_by_manufacturer_filters_by_product_branch():
    mock_session = MagicMock()
    query = MagicMock()
    query.join.return_value = query
    query.filter.return_value = query
    query.all.return_value = []
    mock_session.query.return_value = query

    result = DrugRepository(mock_session).get_by_manufacturer(
        "Acme", branch_id=5
    )

    assert any(
        clause.compare(Product.branch_id == 5)
        for call in query.filter.call_args_list
        for clause in call.args
    )
    assert result == []
