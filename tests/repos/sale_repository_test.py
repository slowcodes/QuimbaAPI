from unittest.mock import MagicMock

from repos.sale_repository import SaleRepository


def test_create_uses_resolved_pharmacy_form_package_id():
    session = MagicMock()
    repo = SaleRepository(session)
    sale = repo.create({"package_id": 27, "product_id": 2, "quantity": 1})

    assert sale.package_id == 27
    session.add.assert_called_once_with(sale)
    session.commit.assert_called_once()
    session.query.assert_not_called()
