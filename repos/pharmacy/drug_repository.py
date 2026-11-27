from typing import List, Optional

from sqlalchemy.orm import Session

from dtos.pharmacy.drug import DrugDTO, DrugInfoDTO, DrugGroupDTO, DrugFormDTO, PharmDrugPackageDTO
from dtos.product import ProductDTO, ProductPackageDTO
from fastapi import HTTPException, status

from models.auth import BusinessUser
from models.business import BusinessBranch
from models.pharmacy import Drug, DrugGroupTag, DrugGroup, DrugForm, PharmDrugFormPackage
from models.product import Product, ProductPackage, Barcode, PackageHierarchy
from models.sales import SalesPriceCode
from repos.base_repository import BaseRepository
from repos.product_repository import ProductRepository
from repos.sale_repository import SaleRepository


class DrugRepository(BaseRepository):

    def __init__(self, session: Session):
        self.session = session
        super().__init__(session)
        self.base_repository = BaseRepository(session)
        self.sales_repository = SaleRepository(session)
        self.product_repository = ProductRepository(session)

    def get(self, drug_id: int, include_deleted: bool = False) -> Optional[Drug]:
        query = self.session.query(Drug).filter(Drug.id == drug_id)
        if not include_deleted:
            query = query.filter(Drug.is_deleted == False)
        drug = query.first()
        return self.get_complete_drug_dto(drug) if drug else None

    def assert_user_has_branch(self, user_id: int, branch_id: int) -> None:
        has_access = (
            self.session.query(BusinessUser.id)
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
                detail="You cannot access this branch",
            )

    def assert_user_can_access_drug(self, user_id: int, drug_id: int) -> None:
        branch_id = (
            self.session.query(Product.branch_id)
            .join(Drug, Drug.product_id == Product.id)
            .filter(Drug.id == drug_id)
            .scalar()
        )
        if branch_id is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Drug not found",
            )
        self.assert_user_has_branch(user_id, branch_id)

    def get_drug_forms(self, drug_id: int):
        forms = self.session.query(DrugForm).filter(DrugForm.drug_id == drug_id).all()
        response = []
        for form in forms:
            # get packages associated to this form
            form_packages = self.session.query(PharmDrugFormPackage).filter(
                PharmDrugFormPackage.form_id == form.id).all()
            packs = []
            for pack in form_packages:
                product_package = pack.product_package
                if product_package is None:
                    continue
                spc = self.sales_repository.get_sales_code(product_package.sales_price_code_id)

                packs.append(
                    PharmDrugPackageDTO(
                        id=pack.id,
                        form_id=pack.form_id,
                        product_package_id=product_package.id,
                        product_package=ProductPackageDTO.from_orm(product_package),
                        sales_price_code=spc,
                        package_container=product_package.package_container,
                        product_barcode=self.product_repository.get_product_barcode_by_package_id(pack.id),
                    )
                )

            response.append(
                DrugFormDTO(
                    id=form.id,
                    drug_id=form.drug_id,
                    drug_form=form.drug_form,
                    form_packages=packs
                )
            )
        return response

    def get_all(
        self,
        skip: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        branch_id: Optional[int] = None,
    ) -> List[Drug]:
        query = self.session.query(Drug).join(Product, Drug.product_id == Product.id)
        if not include_deleted:
            query = query.filter(
                Drug.is_deleted.is_(False) | Drug.is_deleted.is_(None),
                Product.is_deleted.is_(False) | Product.is_deleted.is_(None),
            )
        if branch_id is not None:
            query = query.filter(Product.branch_id == branch_id)
        count = query.count()
        drugs = query.offset(skip).limit(limit).all()

        res = []
        for drug in drugs:
            dg = self.get_complete_drug_dto(drug)

            res.append(
                dg
            )

        return res

    def get_complete_drug_dto(self, drug: Drug) -> DrugDTO:
        dg = DrugInfoDTO(**drug.__dict__)
        dg.drug_form = self.get_drug_forms(drug.id)
        product = ProductDTO.from_orm(self.product_repository.get(Product, drug.product_id))
        product.product_package = self.product_repository.get_product_package(drug.product_id)
        dg.drug_group = self.get_drug_groups(drug.id)

        return DrugDTO(
                    drug_info=dg,
                    product=product
                )

    def create(self, drug_data: DrugDTO) :
        try:
            product = drug_data.product.__dict__

            product.pop('product_package')
            product.pop('id')
            new_product = Product(**product)
            self.db.add(new_product)
            self.db.flush()

            # ProductPackage owns packaging, pricing, and barcode data. Keep a
            # client supplied package id mapped to its newly created row so
            # form-package links and hierarchy references can be resolved.
            package_ids = {}
            for package_data in drug_data.product.product_package or []:
                package = package_data.model_dump(exclude={"id", "sales_price_code", "product_barcode", "parent_package_id", "quantity_per_parent"})
                package["product_id"] = new_product.id
                price_code = package_data.sales_price_code
                if price_code:
                    price_code_data = price_code.model_dump(exclude={"id"})
                    sales_price_code = SalesPriceCode(**price_code_data)
                    self.db.add(sales_price_code)
                    self.db.flush()
                    package["sales_price_code_id"] = sales_price_code.id
                new_package = ProductPackage(**package)
                self.db.add(new_package)
                self.db.flush()
                package_ids[package_data.id] = new_package.id

            drug = drug_data.drug_info.__dict__
            drug['product_id'] = new_product.id

            groups = drug.pop('drug_group')

            drug_form = drug.pop('drug_form')
            new_drug = Drug(**drug)
            self.db.add(new_drug)
            self.db.flush()

            for dg_form in drug_form:
                child = []
                parent = []

                dg_fm = DrugForm(
                        drug_form=dg_form.drug_form,
                        drug_id=new_drug.id
                    )
                self.db.add(dg_fm)
                self.db.flush()

                for fm_pkg in dg_form.form_packages:
                    # if fm_pkg.parent_package_id = 0, then it's a parent package else child
                    linked_package_id = fm_pkg.product_package_id
                    if linked_package_id is None:
                        linked_package_id = package_ids.get(fm_pkg.product_package.id if fm_pkg.product_package else fm_pkg.id)
                    if linked_package_id is None:
                        # Support clients that still submit package details in
                        # the form payload by creating the product package.
                        package_data = fm_pkg.product_package
                        if package_data is None:
                            raise ValueError("Each drug form package must reference a product package")
                        package = package_data.model_dump(exclude={"id", "sales_price_code", "product_barcode", "parent_package_id", "quantity_per_parent"})
                        package["product_id"] = new_product.id
                        price_code = package_data.sales_price_code or fm_pkg.sales_price_code
                        if price_code:
                            sales_price_code = SalesPriceCode(**price_code.model_dump(exclude={"id"}))
                            self.db.add(sales_price_code)
                            self.db.flush()
                            package["sales_price_code_id"] = sales_price_code.id
                        new_package = ProductPackage(**package)
                        self.db.add(new_package)
                        self.db.flush()
                        linked_package_id = new_package.id
                    drug_package = PharmDrugFormPackage(
                            form_id=dg_fm.id,
                            product_package_id=linked_package_id,
                            # parent_package_id=form_package.parent_package_id
                        )
                    self.add(drug_package)
                    self.db.flush()
                    barcodes = fm_pkg.product_barcode or []
                    if not barcodes and fm_pkg.product_package:
                        barcodes = fm_pkg.product_package.product_barcode or []
                    for barcode in barcodes:
                        self.db.add(Barcode(barcode=barcode, product_packaging_id=drug_package.id))

                    # if pack is child
                    if fm_pkg.parent_package_id != 0:
                        child.append({
                            'parent_package_id': fm_pkg.parent_package_id,  # temp parent_package_id
                            'package_id': drug_package.id,
                            'child_quantity_per_parent': fm_pkg.quantity_per_parent
                        })
                    else:
                        # pack is likely a parent
                        parent.append({
                            'tmp_parent_package_id': fm_pkg.id,
                            'package_id': drug_package.id,
                        })


                for child_pack in child:
                    # find the parent package id
                    parent_pack = next(
                        (p for p in parent if p['tmp_parent_package_id'] == child_pack['parent_package_id']),
                        None)
                    if parent_pack:
                        child_pack['parent_package_id'] = parent_pack['package_id']
                        # del child_pack['tmp_parent_package_id']
                        self.db.add(PackageHierarchy(**child_pack))

                for group in groups:
                    group_tag = {
                        'group_id': group.id,
                        'drug_id': new_drug.id
                    }
                    grp = DrugGroupTag(**group_tag)
                    self.db.add(grp)

            self.db.commit()
            return self.base_repository.get(Drug, new_drug.id)
        except Exception as e:
            self.session.rollback()
            raise e

    def update(self, drug_id: int, drug_data: DrugDTO) -> Optional[Drug]:
        db_drug = self.session.query(Drug).filter(Drug.id == drug_id).first()
        if db_drug:
            drug_info = drug_data.drug_info
            if drug_info is not None:
                for key, value in drug_info.model_dump(
                    exclude_unset=True,
                    exclude={"id", "product_id", "drug_form", "drug_group"},
                ).items():
                    setattr(db_drug, key, value)
            if drug_data.product is not None:
                product = self.session.query(Product).filter(
                    Product.id == db_drug.product_id
                ).first()
                if product is not None:
                    for key, value in drug_data.product.model_dump(
                        exclude_unset=True,
                        exclude={
                            "id",
                            "product_package",
                        },
                    ).items():
                        setattr(product, key, value)
            for key, value in (drug_data.model_dump(exclude_unset=True)).items():
                if key not in {"drug_info", "product", "drug_forms", "group_tags"}:
                    setattr(db_drug, key, value)
            self.session.commit()
            return self.get(drug_id)
        return None

    # Soft delete specific operations

    def soft_delete(self, drug_id: int) -> Optional[Drug]:
        db_drug = self.get(drug_id)
        if db_drug:
            self.product_repository.soft_delete(db_drug.product_id)
            db_drug.delete()  # Using the mixin's delete method
            self.session.commit()
            self.session.refresh(db_drug)
        return db_drug

    def restore(self, drug_id: int) -> Optional[Drug]:
        db_drug = self.get(drug_id, include_deleted=True)
        if db_drug and db_drug.is_deleted:
            db_drug.restore()  # Using the mixin's restore method
            self.session.commit()
            self.session.refresh(db_drug)
        return db_drug

    # Additional useful queries

    def get_by_name(
        self,
        name: str,
        include_deleted: bool = False,
        branch_id: Optional[int] = None,
    ):
        products = self.product_repository.search_by_name(name)
        if branch_id is not None:
            products = [product for product in products if product.branch_id == branch_id]
        dg = []
        for product in products:
            query = self.session.query(Drug).filter(Drug.product_id == product.id)
            if not include_deleted:
                query = query.filter(
                    Drug.is_deleted.is_(False) | Drug.is_deleted.is_(None)
                )
            drug = query.first()
            if drug:
                dg.append(
                    self.get_complete_drug_dto(drug)
                )
        return {'data': dg, 'count': len(products)}

    def get_by_manufacturer(
        self,
        manufacturer: str,
        include_deleted: bool = False,
        branch_id: Optional[int] = None,
    ) -> List[Drug]:
        query = self.session.query(Drug).join(Product, Drug.product_id == Product.id)
        if not include_deleted:
            query = query.filter(
                Drug.is_deleted.is_(False) | Drug.is_deleted.is_(None),
                Product.is_deleted.is_(False) | Product.is_deleted.is_(None),
            )
        if branch_id is not None:
            query = query.filter(Product.branch_id == branch_id)
        query = query.filter(Product.manufacturer.ilike(f"%{manufacturer}%"))
        return query.all()

    def get_drug_groups(self, drug_id: int) -> List[DrugGroupDTO]:
        tags = self.session.query(DrugGroupTag).filter(DrugGroupTag.drug_id == drug_id).all()
        groups = []
        for tag in tags:
            group = self.session.query(DrugGroup).filter(DrugGroup.id == tag.group_id).first()
            if group:
                groups.append(DrugGroupDTO(**group.__dict__))
        return groups

    def get_deleted(self, branch_id: Optional[int] = None) -> List[Drug]:
        query = self.session.query(Drug).join(Product, Drug.product_id == Product.id)
        query = query.filter(Drug.is_deleted.is_(True))
        if branch_id is not None:
            query = query.filter(Product.branch_id == branch_id)
        return query.all()
