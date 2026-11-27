from fastapi import HTTPException, status
from sqlalchemy.orm import joinedload

from models.auth import BusinessUser
from models.business import BusinessBranch
from models.client import Organization
from models.pharmacy import (
    Drug,
    DrugForm,
    Pharmacy,
    PharmacyBranchDrug,
    PharmDrugFormPackage,
)
from models.product import ProductPackage
from repos.base_repository import BaseRepository
from repos.pharmacy.drug_repository import DrugRepository


class PharmacyRepository(BaseRepository):
    def __init__(self, db):
        super().__init__(db)

    def get_accessible_pharmacy(self, pharmacy_id: int, user_id: int) -> Pharmacy:
        pharmacy = (
            self.db.query(Pharmacy)
            .filter(
                Pharmacy.id == pharmacy_id,
                Pharmacy.is_deleted.is_(False) | Pharmacy.is_deleted.is_(None),
            )
            .first()
        )
        if pharmacy is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pharmacy not found",
            )

        has_branch_access = (
            self.db.query(BusinessUser.id)
            .join(
                BusinessBranch,
                BusinessBranch.id == BusinessUser.business_branch_id,
            )
            .filter(
                BusinessUser.user_id == user_id,
                BusinessBranch.id == pharmacy.branch_id,
                BusinessBranch.deleted_at.is_(None),
            )
            .first()
        )
        if has_branch_access is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot access this pharmacy",
            )
        return pharmacy

    def pharmacy_inventory(
        self, pharmacy_id: int, user_id: int, skip: int = 0, limit: int = 100
    ):
        pharmacy = self.get_accessible_pharmacy(pharmacy_id, user_id)
        drugs = DrugRepository(self.db).get_all(
            skip=skip,
            limit=limit,
            branch_id=pharmacy.branch_id,
        )

        inventory = []
        for drug in drugs:
            drug_id = drug.drug_info.id
            stock_rows = (
                self.db.query(PharmacyBranchDrug)
                .options(
                    joinedload(PharmacyBranchDrug.pharmacy_drug_form_package)
                    .joinedload(PharmDrugFormPackage.pharmacy_drug_form),
                    joinedload(PharmacyBranchDrug.pharmacy_drug_form_package)
                    .joinedload(PharmDrugFormPackage.product_package),
                )
                .filter(
                    PharmacyBranchDrug.pharmacy_id == pharmacy.id,
                    PharmacyBranchDrug.drug_id == drug_id,
                    PharmacyBranchDrug.is_deleted.is_(False)
                    | PharmacyBranchDrug.is_deleted.is_(None),
                )
                .all()
            )
            stock = []
            for row in stock_rows:
                form_package = row.pharmacy_drug_form_package
                if form_package is None:
                    continue
                stock.append(
                    {
                        "form": form_package.pharmacy_drug_form.drug_form
                        if form_package.pharmacy_drug_form
                        else None,
                        "quantity": row.quantity or 0,
                        "package": {
                            "id": form_package.id,
                            "form_id": form_package.form_id,
                            "product_package_id": form_package.product_package_id,
                            "product_package": form_package.product_package,
                        },
                    }
                )
            inventory.append({**drug.model_dump(), "stock": stock})
        return inventory

    def get_pharmacy_by_id(self, pharmacy_id: int):
        return (
            self.db.query(Organization).join(Pharmacy, Pharmacy.org_id == Organization.id)
            .filter(Pharmacy.id == pharmacy_id, Organization.deleted_at.is_(None))
            .first()
        )

    def resolve_drug_form_package(
        self,
        package_id: int,
        user_id: int,
        product_id: int | None = None,
    ):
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
            package_link = query.first()
            if package_link is None:
                return None
            branch_id = package_link.pharmacy_drug_form.drug.product.branch_id
            self._assert_branch_access(user_id, branch_id)
            return package_link

        if product_id is not None and product_id != product_package.product_id:
            return None

        self._assert_branch_access(
            user_id, product_package.product.branch_id
        )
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

    def _assert_branch_access(self, user_id: int, branch_id: int) -> None:
        has_access = (
            self.db.query(BusinessUser.id)
            .join(
                BusinessBranch,
                BusinessBranch.id == BusinessUser.business_branch_id,
            )
            .filter(
                BusinessUser.user_id == user_id,
                BusinessBranch.id == branch_id,
                BusinessBranch.deleted_at.is_(None),
            )
            .first()
        )
        if has_access is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot access this product",
            )
