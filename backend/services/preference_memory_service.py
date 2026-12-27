"""User-specific preference memory derived from placed orders."""
from uuid import uuid4

from sqlalchemy.orm import Session

from ..database.models import PreferenceMemory


class PreferenceMemoryService:
    @staticmethod
    def remember_usual_order(
        db: Session,
        user_id: str,
        order_id: str,
        restaurant_id: str,
        restaurant_name: str,
        dish_ids: list[str],
        dish_names: list[str],
    ) -> None:
        memory = db.query(PreferenceMemory).filter(
            PreferenceMemory.user_id == user_id,
            PreferenceMemory.key == "usual_order",
        ).first()
        value = {
            "restaurant_id": restaurant_id,
            "restaurant_name": restaurant_name,
            "dish_ids": dish_ids,
            "dish_names": dish_names,
        }
        if memory:
            memory.value = value
            memory.source_order_id = order_id
        else:
            db.add(PreferenceMemory(
                id=str(uuid4()),
                user_id=user_id,
                key="usual_order",
                value=value,
                source_order_id=order_id,
            ))
        db.commit()

    @staticmethod
    def get_usual_order(db: Session, user_id: str) -> dict | None:
        memory = db.query(PreferenceMemory).filter(
            PreferenceMemory.user_id == user_id,
            PreferenceMemory.key == "usual_order",
        ).first()
        return memory.value if memory else None
