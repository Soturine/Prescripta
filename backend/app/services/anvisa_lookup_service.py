from __future__ import annotations

from urllib.parse import quote_plus

from sqlalchemy.orm import Session

from app.repositories.catalog_repository import MedicationCatalogRepository
from app.services.medication_catalog import MedicationCatalogService


class AnvisaMedicationLookupService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.catalog_repository = MedicationCatalogRepository(db)
        self.catalog_service = MedicationCatalogService(self.catalog_repository)

    def search_local_first(self, query: str) -> dict:
        local_results = self.catalog_service.search_by_active_ingredient_or_brand(query)
        source_url = self.build_anvisa_bulario_search_url(query)
        if local_results:
            first = local_results[0]
            ingredient = first["active_ingredient"]
            return {
                "query": query,
                "source": "anvisa_bulario",
                "jurisdiction": "BR",
                "status": "local_match",
                "active_ingredient": ingredient.dcb_name,
                "commercial_matches": first["matched_brands"] or ingredient.common_brands,
                "source_url": source_url,
                "validation_status": ingredient.validation_status,
                "guidance": (
                    "Registro encontrado no catálogo local. A consulta externa fica assistida "
                    "por link oficial e deve permanecer pendente de revisão quando criada."
                ),
            }
        return {
            "query": query,
            "source": "anvisa_bulario",
            "jurisdiction": "BR",
            "status": "assisted_lookup",
            "active_ingredient": None,
            "commercial_matches": [],
            "source_url": source_url,
            "validation_status": "pending_review",
            "guidance": (
                "Nenhuma API pública oficial foi assumida nesta versão. Use o link assistido "
                "para consulta no Bulário/Anvisa e revise manualmente antes de validar."
            ),
        }

    def build_anvisa_bulario_search_url(self, query: str) -> str:
        return f"https://consultas.anvisa.gov.br/#/bulario/q/?nomeProduto={quote_plus(query)}"
