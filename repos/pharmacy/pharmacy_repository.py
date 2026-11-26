from models.client import Organization
from models.pharmacy import Pharmacy, PharmDrugFormPackage, DrugForm, Drug
from models.product import ProductPackage
from repos.base_repository import BaseRepository


class PharmacyRepository(BaseRepository):
    def __init__(self, db):
        super().__init__(db)

    def get_pharmacy_by_id(self, pharmacy_id: int):
        return (
            self.db.query(Organization).join(Pharmacy, Pharmacy.org_id == Organization.id)
            .filter(Pharmacy.id == pharmacy_id, Organization.deleted_at.is_(None))
            .first()
        )

    def resolve_drug_form_package(self, package_id: int, product_id: int | None = None):
        """Resolve a pharmacy form-package link, creating it for a product package if needed."""
        product_package = (
            self.db.query(ProductPackage)
            .filter(ProductPackage.id == package_id)
            .first()
        )
        if product_package is None:
            query = (
                self.db.query(PharmDrugFormPackage)
                .join(DrugForm, PharmDrugFormPackage.form_id == DrugForm.id)
                .join(Drug, DrugForm.drug_id == Drug.id)
                .filter(PharmDrugFormPackage.id == package_id)
            )
            if product_id is not None:
                query = query.filter(Drug.product_id == product_id)
            return query.first()

        if product_id is not None and product_id != product_package.product_id:
            return None

        package_query = self.db.query(PharmDrugFormPackage).filter(
            PharmDrugFormPackage.product_package_id == product_package.id
        )
        package_link = package_query.first()
        if package_link is not None:
            return package_link

        drug_form = (
            self.db.query(DrugForm)
            .join(Drug, DrugForm.drug_id == Drug.id)
            .filter(Drug.product_id == product_package.product_id)
            .first()
        )
        if drug_form is None:
            return None

        package_link = PharmDrugFormPackage(
            form_id=drug_form.id,
            product_package_id=product_package.id,
        )
        self.db.add(package_link)
        self.db.flush()
        return package_link
